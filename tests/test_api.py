import json, sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from fortuna import db, trabajos as tr
from fortuna.main import crear_app
from fortuna.gathers import Gathers
from tests.gathers_falso import Falso, MAGIC
from tests.test_inventario import junto
from tests.test_trabajos import FAKE

J = {"content-type": "application/json"}


class SfFalso:
    def coleccion(self, ids): return [], []


@pytest.fixture
def cl(tmp_path):
    falso = Falso()
    ruta = tmp_path / "f.db"
    g = Gathers("http://gathers.test", transport=falso.transporte())
    app = crear_app(ruta, gathers=g, colecciones=MAGIC, scryfall=SfFalso(), dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as c:
        c.falso, c.tmp = falso, tmp_path
        yield c


def post(c, ruta, cuerpo=None, **kw): return c.post(ruta, content=json.dumps(cuerpo or {}), headers=J, **kw)


def sincronizado(c):
    r = post(c, "/api/sincronizar"); assert r.status_code == 200, r.text; return r.json()


def test_sin_inventario_y_con_inventario(cl):
    m = cl.get("/api/mazos").json()
    assert len(m["mazos"]) == 20 and m["cuenta"]["construible"] == 0 and m["cuenta"]["bloqueado"] == 20  # sin inventario nada se puede montar
    r = sincronizado(cl)
    assert r["copias"] == 794
    m = cl.get("/api/mazos").json()
    demo = [x for x in m["mazos"] if x["o"] == "demo"]
    assert len(demo) == 20 and {x["estado"] for x in demo} == {"construible"}
    assert cl.get("/api/estado").json()["sincronizacion"]["copias"] == 794


def test_construido_409_confirmar_y_desmarcar(cl):
    sincronizado(cl)
    a = cl.get("/api/mazos/demo-mod-01").json(); assert a["estado"] == "construible"
    r = post(cl, "/api/mazos/demo-mod-01/construido"); assert r.status_code == 200 and r.json()["estado"] == "construido"
    libres = {n: v["libres"] for n, v in r.json()["lineas"].items()}
    # un mazo que comparte cartas con mod-01: 409 con disputadas y nada cambia
    oid = next(x["id"] for x in cl.get("/api/mazos").json()["mazos"] if x["o"] == "demo" and not x["built"] and x["estado"] != "construible")
    r = post(cl, f"/api/mazos/{oid}/construido")
    assert r.status_code == 409 and r.json()["disputadas"] and not cl.get(f"/api/mazos/{oid}").json()["built"]
    assert r.json()["disputadas"][0]["en_uso"][0][0] == "demo-mod-01"
    assert post(cl, f"/api/mazos/{oid}/construido", {"confirmar": True}).status_code == 200
    assert cl.get(f"/api/mazos/{oid}").json()["estado"] == "inconsistente"
    assert cl.get("/api/mazos/demo-mod-01").json()["estado"] == "inconsistente"
    post(cl, f"/api/mazos/{oid}/desmarcar")
    assert cl.get("/api/mazos/demo-mod-01").json()["estado"] == "construido"
    post(cl, "/api/mazos/demo-mod-01/desmarcar")
    assert {x["estado"] for x in cl.get("/api/mazos").json()["mazos"] if x["o"] == "demo"} == {"construible"}


def test_construir_baja_libres_exactamente(cl):
    sincronizado(cl)
    antes = cl.get("/api/inventario?limite=200").json()
    f = post(cl, "/api/mazos/demo-com-01/construido").json()
    despues = cl.get("/api/inventario?limite=200").json()
    assert despues["libres"] == antes["libres"] - sum(q for n, q in
        __import__("fortuna.mazos", fromlist=["x"]).cartas_de(db.conectar(cl.tmp / "f.db"), "demo-com-01").items() if n not in ("Plains", "Island", "Swamp", "Mountain", "Forest"))
    n = next(iter(f["lineas"]))
    ficha = cl.get("/api/carta", params={"nombre": n}).json()
    assert ficha["en_uso"] and ficha["en_uso"][0][0] == "demo-com-01"


def test_ficha_carta_desconocida_404_y_basica(cl):
    sincronizado(cl)
    assert cl.get("/api/carta", params={"nombre": "Carta Inventada"}).status_code == 404
    assert cl.get("/api/carta", params={"nombre": "Island"}).json()["basica"]


def test_csv_valido_e_invalido_422(cl):
    r = cl.post("/api/inventario/csv", content=junto().encode(), headers={"content-type": "text/csv"})
    assert r.status_code == 200 and r.json()["copias"] == 794
    r = cl.post("/api/inventario/csv", content=b"Set,Foo\nbro,1", headers={"content-type": "text/csv"})
    assert r.status_code == 422 and r.json()["linea"] == 1
    assert cl.get("/api/estado").json()["sincronizacion"]["copias"] == 794  # sin cambios
    r = cl.post("/api/inventario/csv", content=b"x" * 1_100_000, headers={"content-type": "text/csv"})
    assert r.status_code == 413


def test_csrf_415_y_origen(cl):
    assert cl.post("/api/sincronizar", content=b"{}", headers={"content-type": "text/plain"}).status_code == 415
    assert cl.post("/api/sincronizar", content=b"{}").status_code == 415
    assert cl.post("/api/mazos/demo-mod-01/favorito", content=b"valor=1", headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 415
    assert cl.post("/api/inventario/csv", content=b"x", headers={"content-type": "application/json"}).status_code in (404, 405, 422)  # JSON no entra en la ruta CSV
    r = cl.post("/api/mazos/demo-mod-01/favorito", content=b'{"valor":true}', headers={**J, "origin": "http://evil.example"})
    assert r.status_code == 403
    r = cl.post("/api/mazos/demo-mod-01/favorito", content=b'{"valor":true}', headers={**J, "origin": "http://testserver"})
    assert r.status_code == 200


def test_cabeceras_csp(cl):
    h = cl.get("/api/salud").headers
    assert "default-src 'self'" in h["content-security-policy"] and h["x-content-type-options"] == "nosniff"


def test_favorito_tachada_y_validacion(cl):
    assert post(cl, "/api/mazos/demo-mod-01/favorito", {"valor": True}).json() == {"fav": True}
    f = cl.get("/api/mazos/demo-mod-01").json(); assert f["fav"]
    n = next(iter(f["lineas"]))
    assert post(cl, "/api/mazos/demo-mod-01/tachada", {"nombre": n, "valor": True}).status_code == 200
    assert cl.get("/api/mazos/demo-mod-01").json()["tachadas"] == [n]
    assert post(cl, "/api/mazos/demo-mod-01/tachada", {"nombre": "no está", "valor": True}).status_code == 404
    assert post(cl, "/api/mazos/demo-mod-01/tachada", {"nombre": n, "valor": True, "extra": 1}).status_code == 422
    assert post(cl, "/api/mazos/zzz/favorito", {"valor": True}).status_code == 404
    post(cl, "/api/mazos/demo-mod-01/tachadas/limpiar")
    assert cl.get("/api/mazos/demo-mod-01").json()["tachadas"] == []


def test_gathers_caido_502_conserva(cl):
    sincronizado(cl); cl.falso.caido = True
    r = post(cl, "/api/sincronizar")
    assert r.status_code == 502 and r.json()["conservada"]["copias"] == 794
    e = cl.get("/api/estado").json(); assert e["fallo_actual"] and e["sincronizacion"]["copias"] == 794


def test_trabajo_generar_guardar_descartar(cl, tmp_path):
    sincronizado(cl)
    reg = json.loads(db.conectar(cl.tmp / "f.db").execute("SELECT registro FROM mazo WHERE id='demo-mod-01'").fetchone()[0]); reg["t"] = "Sugerido"
    (tmp_path / "mazo.json").write_text(json.dumps(reg))
    def cmd(formato, entrada, salida):
        return [sys.executable, "-B", FAKE, "--modo", "ok", "--mazo", str(tmp_path / "mazo.json"), "--formato", formato, "--entrada", str(entrada), "--salida", str(salida)]
    cl.app.state.gestor.cmd = cmd
    r = post(cl, "/api/trabajos", {"formato": "mod"}); assert r.status_code == 202
    id_ = r.json()["trabajo"]["id"]; cl.app.state.gestor.esperar(id_)
    u = cl.get("/api/trabajos/ultimo", params={"formato": "mod"}).json()
    assert u["trabajo"]["estado"] == "hecho" and len(u["mazos"]) == 1
    mid = u["mazos"][0]
    assert post(cl, f"/api/mazos/{mid}/construido").status_code == 409  # sin guardar
    assert post(cl, f"/api/mazos/{mid}/guardar").status_code == 200
    assert post(cl, f"/api/mazos/{mid}/descartar").status_code == 409  # ya guardado
    assert post(cl, "/api/trabajos", {"formato": "mod"}).json()["cache"] is True
    assert post(cl, "/api/trabajos", {"formato": "xx"}).status_code == 422


def test_enriquecer_y_verificar_respetan_el_cerrojo_y_comparten_cliente(cl):
    app = cl.app; app.state.scryfall = None
    assert post(cl, "/api/enriquecer").status_code == 200
    primero = app.state.scryfall; assert primero is not None
    assert post(cl, "/api/verificar").status_code in (200, 502) and app.state.scryfall is primero
    app.state.cerrojo.acquire()
    try:
        assert post(cl, "/api/enriquecer").status_code == 409 and post(cl, "/api/verificar").status_code == 409
    finally: app.state.cerrojo.release()


def test_host_no_permitido_se_rechaza(cl, monkeypatch):
    for h in ("evil.example.com", "evil.example.com:8120", ""):
        assert cl.get("/api/salud", headers={"host": h}).status_code == 400
    for h in ("192.168.1.5:8120", "localhost:8120", "miservidor:8120", "miservidor.tail0000.ts.net", "[::1]:8120", "nas.local"):
        assert cl.get("/api/salud", headers={"host": h}).status_code == 200, h
    monkeypatch.setenv("FORTUNA_HOSTS", "fortuna.casa.org")
    assert cl.get("/api/salud", headers={"host": "fortuna.casa.org"}).status_code == 200
