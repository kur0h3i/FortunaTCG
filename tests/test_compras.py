"""Compras: precio al dar de alta (misma transacción), historial editable y borrable, coste y beneficio en céntimos,
y monedas mezcladas que no se suman."""
from fastapi.testclient import TestClient
from fortuna import coleccion as col, compras as cp, precios as pr
from fortuna.main import crear_app
from tests.test_api import post
from tests.test_precios import A, B, Mock, c, cliente  # noqa: F401  (fixture c)


def app(tmp_path, c):
    c.close(); return TestClient(crear_app(tmp_path / "f.db", scryfall=cliente(Mock()), dir_trabajos=tmp_path / "t"), base_url="http://testserver")


def test_alta_con_precio_y_validacion(c):
    col.poner(c, 1, scryfall_id=A, cantidad=3, modo="sumar", precio_unidad=125, moneda="EUR")
    f = cp.listar(c)["filas"]; assert len(f) == 1 and (f[0]["cantidad"], f[0]["precio_unidad"], f[0]["origen"], f[0]["nombre"]) == (3, 125, "alta", "Sol Ring")
    col.poner(c, 1, scryfall_id=A, cantidad=7, modo="fijar", precio_unidad=100, moneda="EUR")       # de 5 a 7: entran 2
    assert cp.listar(c)["filas"][0]["cantidad"] == 2
    for kw in (dict(modo="restar", precio_unidad=1, moneda="EUR"), dict(modo="sumar", precio_unidad=1), dict(modo="sumar", precio_unidad=1, moneda="GBP"),
               dict(modo="fijar", cantidad=1, precio_unidad=1, moneda="EUR")):                      # fijar a menos: no entra ninguna
        try: col.poner(c, 1, scryfall_id=A, **{"cantidad": 1, **kw}); assert False, kw
        except col.ColeccionError as e: assert e.codigo == 422
    assert cp.listar(c)["total"] == 2 and col.copias(c, q="Sol", acabado="normal")["filas"][0]["cantidad"] == 7   # nada a medias


def test_coste_beneficio_y_monedas_mezcladas(tmp_path, c):
    pr.actualizar(c, cliente(Mock()))
    col.poner(c, 1, scryfall_id=A, cantidad=1, modo="sumar", precio_unidad=99, moneda="EUR")
    with app(tmp_path, c) as cl:
        k = cl.get("/api/colecciones").json()["colecciones"][0]
        assert (k["valor"], k["coste"], k["beneficio"], k["aviso"]) == (1680, 99, 1680 - 99, None)          # 3 normales a 1,50 + foil 12,30
        r = post(cl, "/api/copias", {"coleccion_id": 1, "scryfall_id": B, "cantidad": 1, "modo": "sumar", "precio_unidad": 50, "moneda": "USD"})
        assert r.status_code == 200, r.text
        k = cl.get("/api/colecciones").json()["colecciones"][0]
        assert k["coste"] is None and k["beneficio"] is None and "EUR y USD" in k["aviso"]
        u = next(x for x in cl.get("/api/compras").json()["filas"] if x["moneda"] == "USD")
        solo = cl.get("/api/compras", params={"impresion_id": u["impresion_id"]}).json()   # la vista ampliada: solo las de esa impresión
        assert solo["total"] == 1 and [x["id"] for x in solo["filas"]] == [u["id"]]
        assert post(cl, f"/api/compras/{u['id']}", {"moneda": "EUR", "precio_unidad": 45, "fecha": "2026-01-02", "nota": "feria"}).json()["moneda"] == "EUR"
        assert cl.get("/api/colecciones").json()["colecciones"][0]["coste"] == 99 + 45
        for malo in ({"moneda": "GBP"}, {"precio_unidad": -1}, {"fecha": "ayer"}, {"cantidad": 0}, {"x": 1}, {"precio_unidad": "1"}):
            assert post(cl, f"/api/compras/{u['id']}", malo).status_code == 422, malo
        assert post(cl, "/api/compras/999/borrar").status_code == 404
        assert post(cl, f"/api/compras/{u['id']}/borrar").status_code == 200 and cl.get("/api/compras").json()["total"] == 1
        assert cl.get("/api/colecciones").json()["colecciones"][0]["copias"] == 13                          # borrar la compra no toca copias
