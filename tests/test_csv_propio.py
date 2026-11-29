"""CSV propio (/api/copias/exportar e /importar): ida y vuelta con own() idéntico, todo o nada, límites, separador ';', BOM,
fórmulas, saltos de línea, filas de más, CSV de GatheRs con destino y resolución por Scryfall."""
import json
import pytest
from fastapi.testclient import TestClient
from fortuna import coleccion as col, db, inventario as inv, scryfall as sf
from fortuna.coleccion import ColeccionError
from fortuna.main import crear_app
from tests.test_api import SfFalso as SfVacio
from tests.test_inventario import junto

CAB = ",".join(col.CSV_CAB)
SID = "0a1b2c3d-0000-4000-8000-000000000001"


class SfColeccion:
    """POST /cards/collection falso: conoce una carta por id y por set+número; caida=True simula Scryfall sin red."""
    def __init__(self, caida=False): self.pedidas, self.caida = [], caida
    def coleccion(self, ids):
        self.pedidas += ids
        if self.caida: raise sf.ScryfallNoDisponible("sin red")
        ok = [x for x in ids if x.get("id") == SID or (x.get("set"), x.get("collector_number")) == ("neo", "999")]
        return [dict(sf.convertir(dict(id=SID, name="Lim-Dûl's Vault", set="neo", collector_number="999")), _sid=SID) for _ in ok[:1]], []


@pytest.fixture
def c(tmp_path): return db.conectar(tmp_path / "f.db")


def err(fn, *a, **kw):
    with pytest.raises(ColeccionError) as e: fn(*a, **kw)
    assert e.value.codigo == 422, e.value.msg
    return e.value


def seed(c, n=0): return c.execute("SELECT set_code, collector, nombre FROM impresion WHERE gathers_id LIKE 'csv:%' ORDER BY 1,2 LIMIT 1 OFFSET ?", (n,)).fetchone()


def test_exportar_e_importar_en_bd_vacia_da_el_mismo_own(c, tmp_path):
    inv.aplicar_csv(c, inv.parse_csv(junto()))
    k = col.crear(c, "=Carpeta, «roja»")["id"]; s, n, _ = seed(c, 3)
    col.poner(c, k, f"csv:{s}:{n}", 2); col.poner(c, k, f"csv:{s}:{n}", 1, "etched", "LP", "ja")
    texto = col.exportar_csv(c)
    assert texto.startswith("﻿" + CAB + "\r\n") and "\r\n'=Carpeta" not in texto and "\"'=Carpeta, «roja»\"" in texto
    otra = db.conectar(tmp_path / "otra.db")
    r = col.importar_csv(otra, SfVacio(), texto)
    assert r["copias"] == 797 and "=Carpeta, «roja»" in r["aviso"]
    assert inv.own(otra) == inv.own(c)
    assert {x["nombre"] for x in col.listar(otra)["colecciones"]} == {"csv", "=Carpeta, «roja»"}
    lotes = lambda x: sorted(tuple(r) for r in x.execute("SELECT k.nombre, p.impresion_id, p.acabado, p.estado, p.idioma, p.cantidad FROM copia p JOIN coleccion k ON k.id=p.coleccion_id"))
    assert lotes(otra) == lotes(c) and col.exportar_csv(otra) == texto   # los lotes (acabado, estado, idioma) vuelven tal cual
    assert col.importar_csv(otra, SfVacio(), texto, modo="reemplazar")["copias"] == 797 and inv.own(otra) == inv.own(c)   # reemplazar: no duplica
    col.importar_csv(otra, SfVacio(), texto); assert sum(inv.own(otra).values()) == 2 * 797   # anadir suma


def test_exportar_neutraliza_formulas(c):
    s, n, _ = seed(c)
    for nombre in ("=1+1", "+cmd", "-2", "@SUM(A1)", "normal"):
        col.poner(c, col.crear(c, nombre)["id"], f"csv:{s}:{n}", 1)
    with c: c.execute("UPDATE impresion SET nombre='=HYPERLINK(\"x\")' WHERE gathers_id=?", (f"csv:{s}:{n}",))
    filas = col.exportar_csv(c).lstrip("﻿").split("\r\n")[1:-1]
    assert sorted(f.split(",")[0] for f in filas) == ["'+cmd", "'-2", "'=1+1", "'@SUM(A1)", "normal"]
    assert all(",\"'=HYPERLINK(\"\"x\"\")\"," in f for f in filas)
    with pytest.raises(ColeccionError) as e: col.exportar_csv(c, 999_999)
    assert e.value.codigo == 404


def test_importar_con_bom_punto_y_coma_y_quitando_el_apostrofo(c):
    s, n, nombre = seed(c)
    texto = "﻿" + ";".join(col.CSV_CAB) + "\r\n" + f"'=Mía;2;;;;{nombre.upper()};{s.upper()};{n};;1,50;eur\r\n" + f"'=Mía;1;foil;nm;ES;;{s.upper()};{n};;;\r\n"
    r = col.importar_csv(c, SfVacio(), texto); assert (r["copias"], r["compras"]) == (3, 1)
    assert [(x["acabado"], x["estado"], x["idioma"], x["cantidad"]) for x in col.copias(c)["filas"]] == [("foil", "NM", "es", 1), ("normal", "", "", 2)]
    assert tuple(c.execute("SELECT cantidad, precio_unidad, moneda, acabado FROM compra").fetchone()) == (2, 150, "EUR", "normal")
    assert [x["nombre"] for x in col.listar(c)["colecciones"]] == ["=Mía"]


@pytest.mark.parametrize("fila, linea, pista", [
    ("C,1,,,,X,zzz,1,,,,extra", 3, "11 columnas"),             # fila de más (columnas)
    ("C,1", 3, "11 columnas"),
    ("C,-1,,,,,lea,1,,,", 3, "cantidad"),
    ("C,2.0,,,,,lea,1,,,", 3, "cantidad"),
    ("C,10001,,,,,lea,1,,,", 3, "cantidad"),
    ("C,0,,,,,lea,1,,,", 3, "cantidad"),
    ("C,1,holo,,,,lea,1,,,", 3, "acabado"),                    # holo es de Pokémon, no de Magic
    ("C,1,,XX,,,lea,1,,,", 3, "estado"),
    ("C,1,,,español,,lea,1,,,", 3, "idioma"),
    ("C,1,,,,,lea,1,,1.234,EUR", 3, "precio_compra"),
    ("C,1,,,,,lea,1,,1.5,", 3, "moneda"),
    ("C,1,,,,,lea,1,,1.5,GBP", 3, "moneda"),
    ("C,1,,,,Sol Ring,,,,,", 3, "solo por nombre"),
    ("C,1,,,,,,,no-es-uuid,,", 3, "UUID"),
    ("C,1,,,,,l;a,1,,,", 3, "set o número"),
    ('"C\nD",1,,,,,lea,1,,,', 4, "caracteres de control"),    # salto de línea dentro del campo: se informa la línea física
    (",1,,,,,lea,1,,,", 3, "entre 1 y 60"),
    ("C,1,,,,,zzz,404,,,", 3, "no se encuentra"),
    ("C,1,,,,Otra carta,{s},{n},,,", 3, "no cuadra"),
])
def test_todo_o_nada_con_la_linea_que_falla(c, fila, linea, pista):
    s, n, nombre = seed(c)
    texto = f"{CAB}\n{col.crear(c, 'C')['nombre']},1,,,,,{s},{n},,1,EUR\n" + fila.format(s=s, n=n) + "\n"
    e = err(col.importar_csv, c, SfVacio(), texto)
    assert pista in e.msg and e.extra["linea"] == linea, e.msg
    assert c.execute("SELECT COUNT(*) FROM copia").fetchone()[0] == 0 == c.execute("SELECT COUNT(*) FROM compra").fetchone()[0] and [x["nombre"] for x in col.listar(c)["colecciones"]] == ["C"]


def test_cabecera_limites_y_gathers(c):
    s, n, _ = seed(c)
    assert "cabecera" in err(col.importar_csv, c, SfVacio(), "a,b,c\n1,2,3\n").msg
    assert "no tiene filas" in err(col.importar_csv, c, SfVacio(), CAB + "\r\n\r\n").msg
    muchas = CAB + "\n" + f"C,1,,,,,{s},{n},,,\n" * (col.CSV_MAX_FILAS + 1)
    e = err(col.importar_csv, c, SfVacio(), muchas); assert e.extra["linea"] == col.CSV_MAX_FILAS + 2
    assert "50000 filas" in e.msg and c.execute("SELECT COUNT(*) FROM coleccion").fetchone()[0] == 0
    gathers = ",".join(inv.CABECERA) + f"\n{s.upper()},{n},2,1,p\n"
    assert "destino" in err(col.importar_csv, c, SfVacio(), gathers).msg
    k = col.crear(c, "Destino")["id"]
    assert col.importar_csv(c, SfVacio(), gathers, destino=k)["copias"] == 3
    assert sorted((x["acabado"], x["cantidad"]) for x in col.copias(c)["filas"]) == [("foil", 1), ("normal", 2)]
    with c: c.execute("INSERT INTO coleccion(nombre,origen,creado) VALUES ('col-bro','gathers','x')")
    assert "GatheRs" in err(col.importar_csv, c, SfVacio(), f"{CAB}\ncol-bro,1,,,,,{s},{n},,,\n").msg


def test_reemplazar_solo_toca_las_colecciones_del_fichero(c):
    s, n, _ = seed(c); s2, n2, _ = seed(c, 1)
    a, b = col.crear(c, "A")["id"], col.crear(c, "B")["id"]
    col.poner(c, a, f"csv:{s}:{n}", 5); col.poner(c, b, f"csv:{s}:{n}", 7)
    col.importar_csv(c, SfVacio(), f"{CAB}\nA,1,,,,,{s2},{n2},,,\n", modo="reemplazar")
    assert {(r[0], r[1]): r[2] for r in c.execute("SELECT k.nombre, p.impresion_id, p.cantidad FROM copia p JOIN coleccion k ON k.id=p.coleccion_id")} == \
        {("A", f"csv:{s2}:{n2}"): 1, ("B", f"csv:{s}:{n}"): 7}
    col.importar_csv(c, SfVacio(), f"{CAB}\nOtra,3,,,,,{s},{n},,,\n", modo="reemplazar", destino=b)   # con destino, todo va a B
    assert col.copias(c, coleccion=b)["filas"][0]["cantidad"] == 3 and col.copias(c, coleccion=a)["total"] == 1
    col.poner(c, a, f"csv:{s2}:{n2}", 10_000)
    e = err(col.importar_csv, c, SfVacio(), f"{CAB}\nA,1,,,,,{s2},{n2},,,\n")   # anadir que rebasa 10 000
    assert "10000" in e.msg.replace(" ", "") and col.copias(c, coleccion=a)["filas"][0]["cantidad"] == 10_000


def test_resolucion_por_scryfall_en_lotes_y_sin_red(c):
    texto = f"{CAB}\nC,1,,,,lim-dul's vault,,,{SID.upper()},,\nC,1,,,,,NEO,999,,,\n"
    caida = SfColeccion(caida=True)
    assert "Scryfall no disponible" in err(col.importar_csv, c, caida, texto).msg and caida.pedidas
    sfc = SfColeccion()
    assert col.importar_csv(c, sfc, texto)["copias"] == 2 and len(sfc.pedidas) == 2
    assert col.copias(c)["filas"][0]["impresion_id"] == f"sf:{SID}" and col.copias(c)["filas"][0]["cantidad"] == 2
    sfc.pedidas.clear(); col.importar_csv(c, sfc, texto); assert sfc.pedidas == []   # ya está en la caché local
    assert "no de NEO 1" in err(col.importar_csv, c, sfc, f"{CAB}\nC,1,,,,,neo,1,{SID},,\n").msg


def test_rutas(tmp_path):
    app = crear_app(tmp_path / "f.db", scryfall=SfVacio(), dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as cl:
        c = db.conectar(tmp_path / "f.db"); s, n, _ = seed(c); c.close()
        csv_ = {"content-type": "text/csv"}
        r = cl.post("/api/copias/importar", content=f"{CAB}\nMía,2,,,,,{s},{n},,,\n".encode(), headers=csv_)
        assert r.status_code == 200 and r.json()["copias"] == 2
        r = cl.post("/api/copias/importar", content=f"{CAB}\nMía,x,,,,,{s},{n},,,\n".encode(), headers=csv_)
        assert r.status_code == 422 and r.json()["linea"] == 2
        assert cl.post("/api/copias/importar", content=b"\xff\xfe", headers=csv_).status_code == 422
        assert cl.post("/api/copias/importar", content=b"x" * (col.CSV_MAX_BYTES + 1), headers=csv_).status_code == 413
        assert cl.post("/api/copias/importar", params={"modo": "otro"}, content=b"", headers=csv_).status_code == 422
        assert cl.post("/api/copias/importar", params={"destino": 999}, content=f"{CAB}\nMía,2,,,,,{s},{n},,,\n".encode(), headers=csv_).status_code == 404
        assert cl.post("/api/copias/importar", content=b"{}", headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 415
        r = cl.get("/api/copias/exportar")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and r.content.startswith(b"\xef\xbb\xbf" + CAB.encode())
        assert "attachment" in r.headers["content-disposition"] and r.text.count("\r\n") == 2
        assert cl.get("/api/copias/exportar", params={"coleccion": 999}).status_code == 404
