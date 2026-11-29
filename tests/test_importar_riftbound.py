"""Importar CSV de colección de Riftbound (Set,CollectorNumber,Quantity,FoilQuantity,Provider=RiftboundSQLite) en una colección propia,
con una muestra sintética de Riftbound (solo cartas: set, número y cantidades) contra un catálogo de juguete: vista previa sin tocar nada,
normal y foil por separado, lo que no está en el catálogo listado sin abortar, añadir/reemplazar y auditoría."""
import csv
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from fortuna import db
from fortuna.main import crear_app
from tests.test_api import post
from tests.test_huella import preparar
from tests.test_riftbound import carta
from tests.test_riftbound_mazos import meter

MUESTRA = (Path(__file__).parent / "fixtures" / "riftbound_demo.csv").read_text()
FILAS = list(csv.DictReader(MUESTRA.splitlines()))
FUERA = {"153", "178"}   # no están en el catálogo de juguete
CSV = {"content-type": "text/csv"}


@pytest.fixture
def cl(tmp_path, monkeypatch):
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,riftbound")
    preparar(tmp_path / "f.db")
    cat = [carta(f"v{f['CollectorNumber']}", f"ven-{int(f['CollectorNumber']):03d}-221", f"Carta {f['CollectorNumber']}", int(f["CollectorNumber"]),
                 7000 + int(f["CollectorNumber"])) for f in FILAS if f["CollectorNumber"] not in FUERA | {"61"}]
    cat.append(carta("v61", "ven-061-221", "Carta 61", 61, None, media={}))   # sin tcgplayer_id ni imagen (sin precio): entra igual
    c = db.conectar(tmp_path / "f.db"); meter(c, cat); c.close()
    with TestClient(crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t"), base_url="http://testserver") as t:
        t.db = tmp_path / "f.db"; yield t


def importar(cl, k, texto=MUESTRA, **q): return cl.post("/api/copias/importar", params=dict(destino=k, **q), content=texto.encode(), headers=CSV)


def test_riftbound_vista_previa_importar_y_reemplazar(cl):
    assert len(FILAS) == 66
    k = post(cl, "/api/colecciones", dict(nombre="Demo Riftbound", juego="riftbound")).json()["id"]
    v = importar(cl, k, simular="true")
    assert v.status_code == 200, v.text
    v = v.json(); fuera = [f for f in FILAS if f["CollectorNumber"] in FUERA]
    assert (v["simulado"], v["filas"], v["normal"], v["foil"], v["total"]) == (True, 66, 104, 11, 115)
    assert sorted(v["no_encontradas"]) == ["VEN 153", "VEN 178"] and v["copias"] == 115 - sum(int(f["Quantity"]) + int(f["FoilQuantity"]) for f in fuera)
    assert cl.get("/api/copias", params=dict(coleccion=k, juego="riftbound")).json()["copias"] == 0     # la vista previa no toca nada

    r = importar(cl, k).json()
    assert (r["simulado"], r["copias"], r["lotes"]) == (False, v["copias"], v["lotes"])
    c = db.conectar(cl.db)
    lote = {(i, a): q for i, a, q in c.execute("SELECT impresion_id, acabado, cantidad FROM copia WHERE coleccion_id=?", (k,))}
    assert lote[("rb:v126", "normal")] == 2 and lote[("rb:v126", "foil")] == 1 and lote[("rb:v61", "foil")] == 1 and ("rb:v61", "normal") not in lote
    assert c.execute("SELECT detalle FROM auditoria WHERE accion='copias_importadas' ORDER BY id DESC").fetchone()[0].startswith("riftbound anadir: ")

    assert importar(cl, k).json()["copias"] == v["copias"]                                              # añadir suma
    assert c.execute("SELECT cantidad FROM copia WHERE coleccion_id=? AND impresion_id='rb:v126' AND acabado='normal'", (k,)).fetchone()[0] == 4
    p = importar(cl, k, modo="reemplazar", simular="true").json()
    assert p["quitadas"] == 2 * v["copias"]
    importar(cl, k, modo="reemplazar")
    assert c.execute("SELECT SUM(cantidad) FROM copia WHERE coleccion_id=?", (k,)).fetchone()[0] == v["copias"]


def test_errores_sin_cambiar_nada(cl):
    k = post(cl, "/api/colecciones", dict(nombre="RB", juego="riftbound")).json()["id"]
    cab = "Set,CollectorNumber,Quantity,FoilQuantity,Provider\n"
    assert importar(cl, k, "coleccion,cantidad\n").status_code == 422                                         # otra cabecera
    assert importar(cl, k, cab + "VEN,2,x,0,RiftboundSQLite\n").json()["linea"] == 2
    r = importar(cl, k, cab + "VEN,999,1,0,RiftboundSQLite\n")                                                  # nada en el catálogo
    assert r.status_code == 422 and "ninguna fila" in r.json()["error"]
    assert importar(cl, k, cab + "VEN,2,9999,0,RiftboundSQLite\nVEN,2,9999,0,RiftboundSQLite\n").status_code == 422   # más de 10 000 por lote
    m = post(cl, "/api/colecciones", dict(nombre="Magic", juego="mtg")).json()["id"]
    r = importar(cl, m)
    assert r.status_code == 422 and "Riftbound" in r.json()["error"]                                          # a una de Magic, no
    assert importar(cl, m, simular="true").status_code == 422
    c = db.conectar(cl.db)
    assert c.execute("SELECT COUNT(*) FROM copia WHERE coleccion_id IN (?,?)", (k, m)).fetchone()[0] == 0
