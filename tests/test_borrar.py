import json, sys
import pytest
from fastapi.testclient import TestClient
from fortuna import db
from fortuna.gathers import Gathers
from fortuna.main import crear_app
from tests.gathers_falso import Falso, MAGIC
from tests.test_api import J, SfFalso, post, sincronizado
from tests.test_trabajos import FAKE

OK = {"confirmar": True}


def nueva_app(tmp_path):
    falso = Falso(); ruta = tmp_path / "f.db"
    app = crear_app(ruta, gathers=Gathers("http://gathers.test", transport=falso.transporte()), colecciones=MAGIC,
                    scryfall=SfFalso(), dir_trabajos=tmp_path / "t")
    return TestClient(app, base_url="http://testserver")


@pytest.fixture
def cl(tmp_path):
    with nueva_app(tmp_path) as c:
        c.tmp = tmp_path; yield c


def bd(cl): return db.conectar(cl.tmp / "f.db")
def hay(cl, id_): return cl.get(f"/api/mazos/{id_}").status_code == 200


def generar(cl, tmp_path):
    """Una propuesta generada (no guardada) con el motor falso."""
    sincronizado(cl)
    reg = json.loads(bd(cl).execute("SELECT registro FROM mazo WHERE id='demo-mod-01'").fetchone()[0]); reg["t"] = "Sugerido"
    (tmp_path / "mazo.json").write_text(json.dumps(reg))
    cl.app.state.gestor.cmd = lambda f, e, s: [sys.executable, "-B", FAKE, "--modo", "ok", "--mazo", str(tmp_path / "mazo.json"), "--formato", f, "--entrada", str(e), "--salida", str(s)]
    r = post(cl, "/api/trabajos", {"formato": "mod"}); assert r.status_code == 202
    cl.app.state.gestor.esperar(r.json()["trabajo"]["id"])
    return cl.get("/api/trabajos/ultimo", params={"formato": "mod"}).json()["mazos"][0]


def test_borrar_generado_sin_guardar_y_guardado(cl, tmp_path):
    mid = generar(cl, tmp_path)
    assert post(cl, f"/api/mazos/{mid}/borrar", OK).status_code == 200 and not hay(cl, mid)
    assert bd(cl).execute("SELECT COUNT(*) FROM mazo_borrado").fetchone()[0] == 0   # lápida solo para la semilla demo
    mid = generar(cl, tmp_path); post(cl, f"/api/mazos/{mid}/guardar")
    assert post(cl, f"/api/mazos/{mid}/borrar", OK).status_code == 200 and not hay(cl, mid)


def test_reglas_404_400_y_construido_409(cl):
    sincronizado(cl)
    assert post(cl, "/api/mazos/zzz/borrar", OK).status_code == 404
    assert post(cl, "/api/mazos/demo-mod-01/borrar", {}).status_code == 400
    assert post(cl, "/api/mazos/demo-mod-01/borrar", {"confirmar": True, "extra": 1}).status_code == 422
    post(cl, "/api/mazos/demo-mod-01/construido")
    r = post(cl, "/api/mazos/demo-mod-01/borrar", {"confirmar": True, "acepto_importado": True})
    assert r.status_code == 409 and "desmárcalo" in r.json()["error"] and hay(cl, "demo-mod-01")


def test_importado_pide_acepto_y_deja_lapida(cl):
    r = post(cl, "/api/mazos/demo-mod-03/borrar", OK)
    assert r.status_code == 409 and r.json()["aviso"] and hay(cl, "demo-mod-03")
    assert post(cl, "/api/mazos/demo-com-01/borrar", {"confirmar": True, "acepto_importado": True}).status_code == 200
    assert post(cl, "/api/mazos/demo-mod-03/borrar", {"confirmar": True, "acepto_importado": True}).status_code == 200
    assert {r[0] for r in bd(cl).execute("SELECT id FROM mazo_borrado")} == {"demo-com-01", "demo-mod-03"}
    assert cl.get("/api/mazos").json()["borrados_semilla"] == 2


def test_cascada_favorito_y_auditoria(cl):
    c = bd(cl); n = next(iter(cl.get("/api/mazos/demo-mod-04").json()["lineas"]))
    post(cl, "/api/mazos/demo-mod-04/tachada", {"nombre": n, "valor": True}); post(cl, "/api/mazos/demo-mod-04/favorito", {"valor": True})
    assert c.execute("SELECT COUNT(*) FROM tachada WHERE mazo_id='demo-mod-04'").fetchone()[0] == 1
    assert post(cl, "/api/mazos/demo-mod-04/borrar", {"confirmar": True, "acepto_importado": True}).status_code == 200
    for t, col in (("mazo_carta", "mazo_id"), ("tachada", "mazo_id"), ("mazo", "id")):
        assert c.execute(f"SELECT COUNT(*) FROM {t} WHERE {col}='demo-mod-04'").fetchone()[0] == 0, t
    a = c.execute("SELECT accion,detalle FROM auditoria").fetchall()
    assert len(a) == 1 and a[0]["accion"] == "mazo_borrado" and "demo-mod-04" in a[0]["detalle"] and "favorito=1" in a[0]["detalle"]
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []


def test_reiniciar_la_app_no_resucita_y_restaurar_semilla_lo_devuelve(tmp_path):
    with nueva_app(tmp_path) as cl:
        post(cl, "/api/mazos/demo-mod-05/favorito", {"valor": True})
        assert post(cl, "/api/mazos/demo-mod-05/borrar", {"confirmar": True, "acepto_importado": True}).status_code == 200
        post(cl, "/api/mazos/demo-mod-06/favorito", {"valor": True})
    with nueva_app(tmp_path) as cl:   # nuevo crear_app sobre la misma BD: la importación de la semilla corre otra vez
        assert not hay(cl, "demo-mod-05") and len(cl.get("/api/mazos").json()["mazos"]) == 19
        assert cl.get("/api/mazos/demo-mod-06").json()["fav"]   # lo no borrado conserva su favorito
        assert post(cl, "/api/mazos/restaurar-semilla", {}).status_code == 400
        assert post(cl, "/api/mazos/restaurar-semilla", OK).json() == {"vueltos": 1}
        f = cl.get("/api/mazos/demo-mod-05").json(); assert not f["fav"] and f["tachadas"] == []
        assert cl.get("/api/mazos").json()["borrados_semilla"] == 0 and len(cl.get("/api/mazos").json()["mazos"]) == 20


def test_trabajo_en_cache_con_sus_mazos_borrados_regenera(cl, tmp_path):
    mid = generar(cl, tmp_path)
    assert post(cl, "/api/trabajos", {"formato": "mod"}).json()["cache"] is True
    assert post(cl, f"/api/mazos/{mid}/borrar", OK).status_code == 200
    r = post(cl, "/api/trabajos", {"formato": "mod"})
    assert r.status_code == 202 and r.json()["cache"] is False   # sin 500: regenera
    cl.app.state.gestor.esperar(r.json()["trabajo"]["id"])


def test_construido_no_se_borra_aunque_sea_generado(cl, tmp_path):
    mid = generar(cl, tmp_path); post(cl, f"/api/mazos/{mid}/guardar"); post(cl, f"/api/mazos/{mid}/construido", OK)
    assert post(cl, f"/api/mazos/{mid}/borrar", OK).status_code == 409 and hay(cl, mid)
