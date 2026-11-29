"""«Reportar un fallo»: guardar en reportes.jsonl (junto a la BD), validación, límite por IP, sin datos personales en el
diagnóstico, listar/resolver/borrar con auditoría, y destinos de correo/URL solo desde variables de entorno."""
import json
from fortuna import db, reportes as rp
from tests.test_api import cl, post  # noqa: F401  (fixture cl)

DIAG = dict(version="abc", pantalla="#/mtg/mazos", navegador="Mozilla/5.0", ventana="1280×900", juego="mtg", errores=["GET /api/estado → 500"])


def test_guardar_listar_resolver_borrar(cl):
    r = post(cl, "/api/reportes", {"que": "  El botón no hace nada ", "esperaba": "que guarde", "diagnostico": DIAG})
    assert r.status_code == 201, r.text; x = r.json()
    assert len(x["id"]) == 8 and x["que"] == "El botón no hace nada" and x["diagnostico"] == DIAG and not x["resuelto"]
    lineas = (cl.tmp / "reportes.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(l)["id"] for l in lineas] == [x["id"]]
    y = post(cl, "/api/reportes", {"que": "otro"}).json(); assert y["diagnostico"] is None and y["esperaba"] == ""
    assert [k["id"] for k in cl.get("/api/reportes").json()["reportes"]] == [y["id"], x["id"]]   # el último primero
    assert post(cl, f"/api/reportes/{x['id']}/resuelto", {"valor": True}).json()["resuelto"] is True
    assert post(cl, f"/api/reportes/{y['id']}/borrar").status_code == 200
    assert [(k["id"], k["resuelto"]) for k in cl.get("/api/reportes").json()["reportes"]] == [(x["id"], True)]
    assert post(cl, f"/api/reportes/{y['id']}/borrar").status_code == 404 and post(cl, "/api/reportes/XYZ/borrar").status_code == 422
    acc = [f["accion"] for f in db.conectar(cl.tmp / "f.db").execute("SELECT accion FROM auditoria WHERE accion LIKE 'reporte_%' ORDER BY id")]
    assert acc == ["reporte_guardado", "reporte_guardado", "reporte_resuelto", "reporte_borrado"]


def test_validacion_y_sin_datos_personales(cl):
    malos = [{}, {"que": ""}, {"que": "   "}, {"que": "x" * 2001}, {"que": "x", "esperaba": "y" * 1001}, {"que": "x", "otro": 1},
             {"que": "x", "diagnostico": dict(DIAG, pantalla="#/mtg/mazos/demo-mod-01")},     # una ruta con id de mazo no entra
             {"que": "x", "diagnostico": dict(DIAG, coleccion=[{"nombre": "Sol Ring"}])},     # ni campos que no son del diagnóstico
             {"que": "x", "diagnostico": dict(DIAG, errores=["e"] * 11)}, {"que": "x", "diagnostico": dict(DIAG, errores=["e" * 301])},
             {"que": "x", "diagnostico": dict(DIAG, navegador="n" * 301)}, {"que": "x", "diagnostico": dict(DIAG, ventana="grande")}]
    for m in malos: assert post(cl, "/api/reportes", m).status_code == 422, m
    assert cl.post("/api/reportes", content=json.dumps({"que": "x"}), headers={"Content-Type": "text/plain"}).status_code == 415
    assert not (cl.tmp / "reportes.jsonl").exists()


def test_limite_por_ip_y_tamano(cl, monkeypatch):
    for _ in range(rp.POR_IP): assert post(cl, "/api/reportes", {"que": "x"}).status_code == 201
    r = post(cl, "/api/reportes", {"que": "x"}); assert r.status_code == 429 and "espera" in r.json()["error"]
    v = {}; assert all(rp.permitir(v, "a", 0) for _ in range(rp.POR_IP)) and not rp.permitir(v, "a", 1)
    assert rp.permitir(v, "b", 1) and rp.permitir(v, "a", rp.VENTANA + 1)      # otra IP, o pasada la ventana, sí
    cl.app.state.reportes_ip.clear(); monkeypatch.setattr(rp, "MAX_INFORMES", rp.POR_IP)
    assert post(cl, "/api/reportes", {"que": "x"}).status_code == 409           # archivo lleno: hay que borrar los resueltos


def test_destinos_desde_el_entorno(cl, monkeypatch):
    monkeypatch.delenv("FORTUNA_REPORTAR_A", raising=False); monkeypatch.delenv("FORTUNA_REPORTAR_URL", raising=False)
    c = cl.get("/api/config").json(); assert c["reportar"] == dict(correo=None, url=None) and c["version"]
    monkeypatch.setenv("FORTUNA_REPORTAR_A", "fallos@ejemplo.test"); monkeypatch.setenv("FORTUNA_REPORTAR_URL", "https://ejemplo.test/issues/new")
    assert cl.get("/api/config").json()["reportar"] == dict(correo="fallos@ejemplo.test", url="https://ejemplo.test/issues/new")
    monkeypatch.setenv("FORTUNA_REPORTAR_A", "x@y.z?bcc=otro@w.v"); monkeypatch.setenv("FORTUNA_REPORTAR_URL", "javascript:alert(1)")
    assert cl.get("/api/config").json()["reportar"] == dict(correo=None, url=None)   # mal escritos: se ignoran
