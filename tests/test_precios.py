"""Precios de Scryfall con un MockTransport: céntimos, etched sin el precio foil, sin precio contado aparte, nunca EUR+USD,
24 h sin volver a pedir, valor sin red con lo guardado, deseos por nombre y la ruta de la API."""
import json
import httpx, pytest
from fastapi.testclient import TestClient
from fortuna import coleccion as col, db, precios as pr, scryfall as sf
from fortuna.main import crear_app

A, B, C_, D = (f"0a1b2c3d-0000-4000-8000-00000000000{i}" for i in range(1, 5))
CARTAS = {   # forma de Scryfall, hecha a mano
    A: dict(id=A, set="zzz", collector_number="1", name="Sol Ring", prices=dict(eur="1.5", eur_foil="12.30", usd="2.00", usd_foil=None, eur_etched=None)),
    B: dict(id=B, set="zzz", collector_number="2", name="Solo USD", prices=dict(usd="0.99", eur=None)),
    C_: dict(id=C_, set="zzz", collector_number="3", name="Sin Precio", prices=dict(eur=None, usd=None, tix="0.01")),
    D: dict(id=D, set="yyy", collector_number="9", name="Deseada", prices=dict(eur="7")),
}


class Mock:
    def __init__(self): self.pedidos, self.caido = [], False
    def __call__(self, req):
        if self.caido: raise httpx.ConnectError("sin red")
        ids = json.loads(req.content)["identifiers"]; self.pedidos.append(ids)
        def busca(i): return next((x for x in CARTAS.values() if i.get("id") == x["id"] or i.get("name") == x["name"]
                                   or (i.get("set"), i.get("collector_number")) == (x["set"], x["collector_number"])), None)
        return httpx.Response(200, json={"data": [x for i in ids if (x := busca(i))], "not_found": [i for i in ids if not busca(i)]})


@pytest.fixture
def c(tmp_path):
    c = db.conectar(tmp_path / "f.db")
    with c:
        for x in CARTAS.values():
            if x["id"] != D: c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (x["id"], x["set"], x["collector_number"], json.dumps({"name": x["name"]}), db.ahora()))
    k = col.crear(c, "C")["id"]; assert k == 1
    for sid, q, a in ((A, 2, "normal"), (A, 1, "foil"), (A, 1, "etched"), (B, 3, "normal"), (C_, 4, "normal")):
        col.poner(c, k, scryfall_id=sid, cantidad=q, acabado=a)
    return c


def cliente(m): return sf.Scryfall(transport=httpx.MockTransport(m), dormir=lambda s: None)


def test_centimos():
    assert [pr.centimos(v) for v in ("1.5", "12.30", "0.01", "7", "1234567.89", None, "", "1,5", "-1", "1.234", "abc")] == \
        [150, 1230, 1, 700, 123456789, None, None, None, None, None, None]


def test_actualizar_valor_y_sin_precio(c):
    m = Mock()
    with c: c.execute("INSERT INTO deseo(nombre,cantidad,creado) VALUES ('Deseada',1,'x')")
    r = pr.actualizar(c, cliente(m)); assert r["aviso"] is None and r["pedidas"] == 4
    assert {"name": "Deseada"} in m.pedidos[0]
    v = pr.valor(c, "EUR")[1]
    assert v == dict(valor=2 * 150 + 1230, sin_precio=1 + 3 + 4)   # etched sin eur_etched no toma el foil; B solo tiene USD; C nada
    assert pr.valor(c, "USD")[1] == dict(valor=2 * 200 + 3 * 99, sin_precio=1 + 1 + 4)   # nunca se mezclan monedas
    assert pr.precio_nombre(c, "EUR") == {"Sol Ring": 150, "Deseada": 700}            # el deseo por nombre ya tiene impresión y precio
    assert {tuple(r) for r in c.execute("SELECT moneda, valor, sin_precio FROM valor_diario")} == {("EUR", 1530, 8), ("USD", 697, 6)}
    # 24 h: no se vuelve a pedir; con forzar sí
    assert pr.actualizar(c, cliente(m))["al_dia"] and len(m.pedidos) == 1
    pr.actualizar(c, cliente(m), forzar=True); assert len(m.pedidos) == 2


def test_sin_red_se_queda_lo_guardado(c):
    m = Mock(); pr.actualizar(c, cliente(m)); antes = pr.valor(c)
    m.caido = True
    r = pr.actualizar(c, cliente(m), forzar=True)
    assert "Scryfall no disponible" in r["aviso"] and pr.valor(c) == antes and r["fecha"] == pr.ultima(c)


def test_moneda_por_entorno(monkeypatch):
    for v, esperada in (("", "EUR"), ("usd", "USD"), ("GBP", "EUR")):
        monkeypatch.setenv("FORTUNA_MONEDA", v); assert pr.moneda() == esperada


def test_api_colecciones_con_valor_y_ruta(tmp_path, c):
    m = Mock(); c.close()
    app = crear_app(tmp_path / "f.db", scryfall=cliente(m), dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as cl:
        r = cl.get("/api/colecciones").json()
        assert r["precios"]["fecha"] is None and r["colecciones"][0]["valor"] == 0 and r["colecciones"][0]["sin_precio"] == 11
        u = cl.post("/api/precios/actualizar", json={}); assert u.status_code == 200 and u.json()["pedidas"] == 3
        r = cl.get("/api/colecciones").json()
        assert (r["colecciones"][0]["valor"], r["colecciones"][0]["sin_precio"], r["precios"]["moneda"], r["precios"]["dias"]) == (1530, 8, "EUR", 0)
        assert r["total"] == dict(copias=11, valor=1530, sin_precio=8)
        assert cl.post("/api/precios/actualizar", json={}).json()["al_dia"] and len(m.pedidos) == 1
        assert cl.post("/api/precios/actualizar", json={"x": 1}).status_code == 422


def test_al_arrancar_en_segundo_plano(tmp_path, c, monkeypatch):
    import threading
    m = Mock(); c.close(); monkeypatch.setenv("FORTUNA_PRECIOS", "1")
    with TestClient(crear_app(tmp_path / "f.db", scryfall=cliente(m), dir_trabajos=tmp_path / "t"), base_url="http://testserver") as cl:
        for t in threading.enumerate():
            if t.name == "precios": t.join(10)
        assert len(m.pedidos) == 1 and cl.get("/api/colecciones").json()["total"]["valor"] == 1530


def test_copias_con_precio_y_orden(c):
    pr.actualizar(c, cliente(Mock()))
    r = col.copias(c, orden="precio")
    assert r["copias"] == 11 and [(f["nombre"], f["acabado"], f["precio"]) for f in r["filas"]] == [
        ("Sol Ring", "foil", 1230), ("Sol Ring", "normal", 150), ("Sin Precio", "normal", None), ("Sol Ring", "etched", None), ("Solo USD", "normal", None)]
    assert [f["cantidad"] for f in col.copias(c, orden="cantidad")["filas"]][:2] == [4, 3]
    assert col.copias(c, orden="precio", moneda="USD")["filas"][0]["precio"] == 200
