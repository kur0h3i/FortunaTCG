"""Deseados y lista de compra: «Añadir lo que falta» = Estado.falta (necesito − libres), own() y estados intactos,
repetir no suma, lo comprado (o liberado) sale de la lista, CRUD con validación y precio orientativo en céntimos."""
import pytest
from fortuna import db, inventario as inv
from tests.test_api import cl, post, sincronizado  # noqa: F401  (fixture cl)


@pytest.fixture
def casi(cl):
    sincronizado(cl); assert post(cl, "/api/mazos/demo-mod-01/construido").status_code == 200
    oid = next(x["id"] for x in cl.get("/api/mazos").json()["mazos"] if x["o"] == "demo" and not x["built"] and x["estado"] != "construible")
    return oid


def bd(cl): return db.conectar(cl.tmp / "f.db")


def test_lo_que_falta_a_deseados(cl, casi):
    antes_own, antes = inv.own(bd(cl)), cl.get("/api/mazos").json()["cuenta"]
    ficha = cl.get(f"/api/mazos/{casi}").json()
    esperado = {f["nombre"]: f["necesito"] - f["libres"] for f in ficha["falta"] if f["necesito"] > f["libres"]}
    r = post(cl, f"/api/mazos/{casi}/deseos"); assert r.status_code == 200 and r.json() == dict(cartas=len(esperado), copias=sum(esperado.values()))
    post(cl, f"/api/mazos/{casi}/deseos")                                                    # repetir no suma
    d = cl.get("/api/deseos").json()
    assert {x["nombre"]: x["cantidad"] for x in d["deseos"]} == esperado and all(x["mazo_id"] == casi and x["mazo"] for x in d["deseos"])
    assert {x["nombre"]: x["cantidad"] for x in d["compra"]["filas"]} == esperado
    assert d["compra"]["texto"].splitlines()[0] == f"{d['compra']['filas'][0]['cantidad']} {d['compra']['filas'][0]['nombre']}"
    assert inv.own(bd(cl)) == antes_own and cl.get("/api/mazos").json()["cuenta"] == antes     # un deseo no es una copia
    # al desmarcar el mazo que tenía las copias, ya no falta nada: el deseo sigue pero no hay que comprarlo
    assert post(cl, "/api/mazos/demo-mod-01/desmarcar").status_code == 200
    d = cl.get("/api/deseos").json(); assert d["compra"]["filas"] == [] and all(x["comprar"] == 0 for x in d["deseos"])
    assert post(cl, "/api/mazos/no-existe/deseos").status_code == 404


def test_crud_validacion_y_precio(cl):
    r = post(cl, "/api/deseos", {"nombre": "Sol Ring", "cantidad": 2}); assert r.status_code == 201; k = r.json()["id"]
    assert post(cl, "/api/deseos", {"nombre": "Sol Ring"}).json()["cantidad"] == 3                # el mismo deseo suma
    for malo in ({"nombre": ""}, {"nombre": "x", "cantidad": 0}, {"nombre": "x", "cantidad": "2"}, {"nombre": "x", "otro": 1},
                 {"nombre": "x", "acabado": "holo"}, {"nombre": "x", "nota": "n" * 201}):
        assert post(cl, "/api/deseos", malo).status_code == 422, malo
    assert post(cl, "/api/deseos", {"nombre": "x", "impresion_id": "nada"}).status_code == 404
    assert post(cl, f"/api/deseos/{k}", {"cantidad": 4, "nota": "para el cubo"}).json()["cantidad"] == 4
    c = bd(cl)
    with c:
        c.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre) VALUES ('u1','zzz','1','Sol Ring')")
        c.executemany("INSERT INTO precio VALUES (?,?,?,?,?,?)", [("u1", "normal", "EUR", 150, "scryfall", "x"), ("u1", "normal", "USD", 200, "scryfall", "x")])
    post(cl, "/api/deseos", {"nombre": "Nadie La Conoce"})
    d = cl.get("/api/deseos").json()
    assert d["moneda"] == "EUR" and d["compra"]["total"] == 4 * 150 and d["compra"]["sin_precio"] == 1                 # nunca suma USD
    assert next(x for x in d["deseos"] if x["id"] == k)["nota"] == "para el cubo"
    assert post(cl, f"/api/deseos/{k}/borrar").status_code == 200 and post(cl, f"/api/deseos/{k}/borrar").status_code == 404
    assert len(cl.get("/api/deseos").json()["deseos"]) == 1


def test_ficha_con_precio_de_lo_que_falta(cl, casi):
    f = cl.get(f"/api/mazos/{casi}").json()
    assert f["falta_precio"] == dict(moneda="EUR", total=0, sin_precio=sum(max(0, x["necesito"] - x["libres"]) for x in f["falta"]))
    assert "falta_precio" not in cl.get("/api/mazos/demo-mod-01").json()                                            # construido: no aplica


def test_borrar_mazo_con_el_mismo_deseo_global(cl, casi):
    """El deseo del mazo pasa a global (ON DELETE SET NULL); si ya hay uno global igual, se suma a él en vez de impedir el borrado."""
    n = next(f["nombre"] for f in cl.get(f"/api/mazos/{casi}").json()["falta"] if f["necesito"] > f["libres"])
    post(cl, "/api/deseos", {"nombre": n, "cantidad": 2}); post(cl, f"/api/mazos/{casi}/deseos")
    de_mazo = {x["nombre"]: x["cantidad"] for x in cl.get("/api/deseos").json()["deseos"] if x["mazo_id"] == casi}
    assert post(cl, f"/api/mazos/{casi}/borrar", {"confirmar": True, "acepto_importado": True}).status_code == 200
    d = cl.get("/api/deseos").json()["deseos"]
    assert all(x["mazo_id"] is None for x in d) and len([x for x in d if x["nombre"] == n]) == 1
    assert {x["nombre"]: x["cantidad"] for x in d} == {k: q + (2 if k == n else 0) for k, q in de_mazo.items()}
