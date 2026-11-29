import pytest
from fastapi.testclient import TestClient
from fortuna import db, mtgjson as mj
from fortuna.gathers import Gathers
from fortuna.main import crear_app
from tests.gathers_falso import Falso as GFalso, MAGIC
from tests.mtgjson_falso import Falso
from tests.sf_precons import SfPrecons
from tests.aux_coleccion import poner
from tests.test_api import post


@pytest.fixture
def cl(tmp_path):
    f = Falso(); sf = SfPrecons(f); g = GFalso()
    app = crear_app(tmp_path / "f.db", gathers=Gathers("http://gathers.test", transport=g.transporte()), colecciones=MAGIC, scryfall=sf,
                    dir_trabajos=tmp_path / "t", mtgjson=mj.Mtgjson(transport=f.transporte()))
    with TestClient(app, base_url="http://testserver") as c:
        c.f, c.sf, c.tmp = f, sf, tmp_path
        post(c, "/api/precons/lista/actualizar"); yield c


def bd(cl): return db.conectar(cl.tmp / "f.db")


def poseer(cl, lineas, cid="col-bro", exacta=True):
    """Mete en el inventario las copias de estas líneas de la ficha (impresión exacta o de otro set)."""
    c = bd(cl)
    with c:
        for i, x in enumerate(lineas):
            s, n = (x["set"], x["num"]) if exacta else ("zzz", str(i))
            c.execute("INSERT OR IGNORE INTO impresion(gathers_id,scryfall_id,set_code,collector,nombre) VALUES (?,?,?,?,?)", (f"g-{s}-{n}-{i}", None, s, n, x["nombre"]))
            poner(c, cid, f"g-{s}-{n}-{i}", x["n"])
    c.close()


def test_ficha_descarga_indexa_y_resume(cl):
    r = cl.get("/api/precons/BuckleUp_NEC"); assert r.status_code == 200
    f = r.json()
    assert (f["nombre"], f["tipo"], f["code"], f["comandantes"], f["total"]) == ("Buckle Up", "Commander Deck", "NEC", ["Kotori, Pilot Prodigy"], 100)
    assert {x["zona"] for x in f["lineas"]} == {"commander", "main"} and f["lineas"][0]["nombre"] == "Kotori, Pilot Prodigy"
    assert f["sin_verificar"] == 0 and f["aviso_scryfall"] is None and f["mazos_creados"] == []
    assert f["resumen"]["texto"] == "Ya tienes 0 de 65 cartas (0 con otras impresiones)" and not f["resumen"]["ya_lo_tienes"]
    assert bd(cl).execute("SELECT COUNT(*) FROM precon_detalle WHERE file_name='BuckleUp_NEC'").fetchone()[0] == 1
    n = len(cl.sf.llamadas); cl.get("/api/precons/BuckleUp_NEC"); assert len(cl.sf.llamadas) == n   # caché de 7 días: no vuelve a Scryfall


def test_legalidad_por_formato_y_tamano(cl):
    l = cl.get("/api/precons/BuckleUp_NEC").json()["legalidad"]
    assert "com" in l["legal_en"] and "bra" not in l["legal_en"] and "oat" not in l["legal_en"]   # 100 cartas: Brawl/Oathbreaker (60) no encajan
    l = cl.get("/api/precons/RedWhite_FIN").json()["legalidad"]
    assert l["legal_en"] == ["std", "mod", "pio", "pau", "bra", "oat"] and "com" not in l["bloqueantes"]   # 60 cartas: Commander no encaja
    cl.sf.ilegal = {"Espada Buster": {"mod": "banned", "pau": "not_legal"}}
    bd(cl).execute("DELETE FROM carta_scryfall WHERE json_extract(datos,'$.name')='Espada Buster'").connection.commit()   # fuerza a pedirla de nuevo
    l = cl.get("/api/precons/RedWhite_FIN").json()["legalidad"]
    assert l["legal_en"] == ["std", "pio", "bra", "oat"] and l["bloqueantes"]["mod"] == ["Espada Buster"] and l["bloqueantes"]["pau"] == ["Espada Buster"]


def test_basicas_no_cuentan_para_la_legalidad(cl):
    cl.sf.ilegal = {"Mountain": {"mod": "not_legal", "std": "not_legal"}}
    assert "mod" in cl.get("/api/precons/RedWhite_FIN").json()["legalidad"]["legal_en"]


def test_scryfall_caido_no_bloquea_la_ficha(cl):
    cl.sf.caido = True
    r = cl.get("/api/precons/RedWhite_FIN"); assert r.status_code == 200
    f = r.json(); assert f["legalidad"] is None and "reintenta" in f["aviso_scryfall"] and f["sin_verificar"] == len(f["lineas"])
    assert f["lineas"][0]["nombre"] == f["lineas"][0]["nombre_mtgjson"]
    cl.sf.caido = False; assert cl.get("/api/precons/RedWhite_FIN").json()["legalidad"]["legal_en"]


def test_tengo_colecciones_y_otras_impresiones(cl):
    f = cl.get("/api/precons/BuckleUp_NEC").json()
    sol = next(x for x in f["lineas"] if x["nombre"] == "Sol Ring"); dd = next(x for x in f["lineas"] if x["nombre"] == "Foil K1")
    poseer(cl, [sol], "col-bro", exacta=False); poseer(cl, [dd], "col-fin", exacta=True)
    f = cl.get("/api/precons/BuckleUp_NEC").json()
    sol = next(x for x in f["lineas"] if x["nombre"] == "Sol Ring"); dd = next(x for x in f["lineas"] if x["nombre"] == "Foil K1")
    assert (sol["tengo"], sol["exacta"], sol["colecciones"]) == (1, False, [dict(id="col-bro", nombre="Demo BRO", copias=1)])
    assert (dd["tengo"], dd["exacta"], dd["colecciones"][0]["nombre"]) == (1, True, "Demo FIN")
    assert f["resumen"]["tengo"] == 2 and f["resumen"]["con_otras_impresiones"] == 1 and f["resumen"]["texto"].startswith("Ya tienes 2 de")


def test_aviso_ya_lo_tienes_por_encima_del_80(cl):
    f = cl.get("/api/precons/RedWhite_FIN").json(); assert not f["resumen"]["ya_lo_tienes"] and f["resumen"]["aviso"] is None
    poseer(cl, [x for x in f["lineas"] if not x["basica"]])
    r = cl.get("/api/precons/RedWhite_FIN").json()["resumen"]
    assert r["ya_lo_tienes"] and "duplicaría copias" in r["aviso"] and r["tengo"] == r["no_basicas"]


def test_errores_de_entrada_y_de_red(cl):
    assert cl.get("/api/precons/NoEsta_XXX").status_code == 404
    assert cl.get("/api/precons/a%20b").status_code == 422 and cl.get("/api/precons/..%2Fx").status_code in (404, 422)
    cl.f.caido = True; assert cl.get("/api/precons/BuckleUp_NEC").status_code == 502
    assert bd(cl).execute("SELECT COUNT(*) FROM precon_detalle").fetchone()[0] == 0
    cl.f.caido = False
    assert cl.get("/api/precons/%C3%89tudeRouge_UNI").status_code == 200   # fileName no ASCII


def test_mazo_creado_se_lista_en_la_ficha(cl):
    cl.get("/api/precons/BuckleUp_NEC")
    c = bd(cl); c.execute("INSERT INTO mazo(id,formato,titulo,registro,origen,creado) VALUES ('precon-BuckleUp_NEC-2','com','x',?,'precon','x')", ('{"precon":{"file":"BuckleUp_NEC"}}',)); c.commit()
    assert cl.get("/api/precons/BuckleUp_NEC").json()["mazos_creados"] == ["precon-BuckleUp_NEC-2"]
