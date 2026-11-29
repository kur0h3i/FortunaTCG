"""Filtros de /api/copias sobre los datos de Scryfall (color, tipo, rareza, coste, legalidad) y el precio; y una medida
con 20 000 copias sintéticas (marcada lento: < 300 ms por consulta)."""
import json, time
import pytest
from fastapi.testclient import TestClient
from fortuna import coleccion as col, db
from fortuna.main import crear_app

DATOS = {   # (set, número): nombre, colores, tipo, rareza, cmc, legal en modern, precio EUR (None = sin precio)
    ("aaa", "1"): ("Rayo", "R", "Instant", "common", 1, "legal", 50),
    ("aaa", "2"): ("Dragón Viejo", "R", "Legendary Creature — Dragon", "mythic", 6, "not_legal", 2500),
    ("aaa", "3"): ("Ángel Blanco", "W", "Creature — Angel", "rare", 4, "legal", None),
    ("aaa", "4"): ("Gólem", "", "Artifact Creature — Golem", "uncommon", 3, "banned", 10),
    ("aaa", "5"): ("Grifo Azor", "WU", "Creature — Griffin", "rare", 3, "legal", 300),
}


def poblar(c, n_extra=0):
    t = db.ahora()
    with c:
        for (s, n), (nom, colr, tl, r, cmc, mod, eur) in DATOS.items():
            datos = dict(name=nom, col=colr, tl=tl, r=r, cmc=cmc, lg=dict(mod=mod, com="legal"), img=None)
            c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (f"00000000-0000-4000-8000-{s}{n:0>9}", s, n, json.dumps(datos), t))
            c.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre) VALUES (?,?,?,?)", (f"u-{s}-{n}", s, n, nom))
            if eur is not None: c.execute("INSERT INTO precio VALUES (?,?,?,?,?,?)", (f"u-{s}-{n}", "normal", "EUR", eur, "scryfall", t))
        for i in range(n_extra):   # impresiones sintéticas con datos y precio
            s, n = "zzz", str(i)
            c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (f"10000000-0000-4000-8000-{i:012d}", s, n,
                      json.dumps(dict(name=f"Carta {i}", col="WUBRG"[i % 5], tl=("Creature", "Instant", "Sorcery")[i % 3], r="common", cmc=i % 8, lg=dict(mod="legal"))), t))
            c.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre) VALUES (?,?,?,?)", (f"u-z-{i}", s, n, f"Carta {i}"))
            c.execute("INSERT INTO precio VALUES (?,?,?,?,?,?)", (f"u-z-{i}", "normal", "EUR", i % 997, "scryfall", t))
    k = col.crear(c, "Caja")["id"]
    with c:
        c.executemany("INSERT INTO copia VALUES (?,?,'normal','','',?,?,?)", [(k, f"u-{s}-{n}", 1, t, t) for s, n in DATOS] +
                      [(k, f"u-z-{i}", 1 + i % 4, t, t) for i in range(n_extra)])
    return k


@pytest.fixture
def cl(tmp_path):
    c = db.conectar(tmp_path / "f.db"); poblar(c); c.close()
    with TestClient(crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t"), base_url="http://testserver") as cl: yield cl


def nombres(cl, **q): r = cl.get("/api/copias", params=q); assert r.status_code == 200, r.text; return sorted(x["nombre"] for x in r.json()["filas"])


def test_filtros(cl):
    assert nombres(cl, color="R") == ["Dragón Viejo", "Rayo"] and nombres(cl, color="WU") == ["Grifo Azor"] and nombres(cl, color="C") == ["Gólem"]
    assert nombres(cl, tipo="creature") == ["Dragón Viejo", "Grifo Azor", "Gólem", "Ángel Blanco"] and nombres(cl, tipo="angel") == ["Ángel Blanco"]
    assert nombres(cl, tipo="50%_") == [] and nombres(cl, rareza="rare") == ["Grifo Azor", "Ángel Blanco"]
    assert nombres(cl, cmc_min=3, cmc_max=4) == ["Grifo Azor", "Gólem", "Ángel Blanco"]
    assert nombres(cl, legal="mod") == ["Grifo Azor", "Rayo", "Ángel Blanco"] and len(nombres(cl, legal="com")) == 5
    assert nombres(cl, precio_min=50, precio_max=300) == ["Grifo Azor", "Rayo"] and nombres(cl, con_precio="false") == ["Ángel Blanco"]
    assert nombres(cl, con_precio="true", color="R", rareza="mythic") == ["Dragón Viejo"]
    for malo in (dict(color="X"), dict(color="CR"), dict(rareza="epic"), dict(cmc_min=-1), dict(legal="vintage"), dict(precio_max=-5), dict(tipo="x" * 61)):
        assert cl.get("/api/copias", params=malo).status_code == 422, malo


@pytest.mark.lento
def test_20000_copias_por_debajo_de_300_ms(tmp_path):
    c = db.conectar(tmp_path / "f.db"); k = poblar(c, 20_000)
    assert c.execute("SELECT COUNT(*), SUM(cantidad) FROM copia").fetchone()[0] == 20_005
    consultas = [{}, dict(coleccion=k, orden="precio"), dict(color="R", tipo="creature", cmc_min=2, legal="mod"), dict(q="carta 19", precio_min=100, con_precio=True),
                 dict(orden="cantidad", rareza="common")]
    for q in consultas:
        t = time.perf_counter(); r = col.copias(c, q.pop("coleccion", None), q.pop("q", ""), orden=q.pop("orden", "nombre"), filtros=q); ms = 1000 * (time.perf_counter() - t)
        assert ms < 300, (q, ms, r["total"])
