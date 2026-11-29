"""Mover lotes entre colecciones, cambiar estado/idioma y borrar en bloque: todo o nada, sumando al lote que ya exista,
con auditoría; borrar una colección moviendo antes sus cartas. own() no cambia al mover ni al reetiquetar."""
import pytest
from fastapi.testclient import TestClient
from fortuna import coleccion as col, inventario as inv
from fortuna.main import crear_app
from tests.test_api import post
from tests.test_precios import A, B, C_, Mock, c, cliente  # noqa: F401  (fixture c)


def lotes(c, k): return {(r[0], r[1], r[2], r[3]): r[4] for r in c.execute("SELECT impresion_id, acabado, estado, idioma, cantidad FROM copia WHERE coleccion_id=?", (k,))}
def L(sid, acabado="normal", estado="", idioma="", k=1, **kw): return dict(coleccion_id=k, impresion_id=sid, acabado=acabado, estado=estado, idioma=idioma, **kw)


def ia(c, sid): return col.impresion_de_scryfall(c, sid)


def test_mover_parcial_sumar_y_todo_o_nada(c):
    a, b = ia(c, A), ia(c, B); dos = col.crear(c, "Dos")["id"]
    col.poner(c, dos, a, 1); own = inv.own(c)                                        # ya hay un lote igual en destino: se suma
    assert col.en_lote(c, [L(a, cantidad=1), L(b)], "mover", destino=dos) == dict(lotes=2, copias=4)
    assert lotes(c, 1)[(a, "normal", "", "")] == 1 and (b, "normal", "", "") not in lotes(c, 1)
    assert lotes(c, dos) == {(a, "normal", "", ""): 2, (b, "normal", "", ""): 3} and inv.own(c) == own
    antes = (lotes(c, 1), lotes(c, dos))
    for malo, codigo in (([L(a, cantidad=5)], 422), ([L(a), L(a)], 422), ([L("nada")], 404), ([L(a, k=99)], 404)):
        with pytest.raises(col.ColeccionError) as e: col.en_lote(c, malo, "mover", destino=dos)
        assert e.value.codigo == codigo
    col.poner(c, dos, a, 10_000)
    with pytest.raises(col.ColeccionError, match="10000"): col.en_lote(c, [L(b, k=dos), L(a, k=dos)], "mover", destino=1)   # el 2.º pasaría de 10 000
    assert lotes(c, 1) == antes[0] and lotes(c, dos)[(b, "normal", "", "")] == 3                                         # nada a medias
    assert c.execute("SELECT COUNT(*) FROM auditoria WHERE accion='copias_mover'").fetchone()[0] == 1


def test_estado_idioma_y_borrar_en_bloque(c):
    a = ia(c, A); col.poner(c, 1, a, 1, estado="NM")
    col.en_lote(c, [L(a), L(a, estado="NM")], "estado", estado="lp")                # dos lotes que acaban en uno: se suman
    assert {k: v for k, v in lotes(c, 1).items() if k[0] == a and k[1] == "normal"} == {(a, "normal", "LP", ""): 3}
    col.en_lote(c, [L(a, estado="LP"), L(a, "foil")], "idioma", idioma="ES")
    assert lotes(c, 1)[(a, "normal", "LP", "es")] == 3 and lotes(c, 1)[(a, "foil", "", "es")] == 1
    with pytest.raises(col.ColeccionError): col.en_lote(c, [L(a, "etched")], "estado", estado="XX")
    assert col.en_lote(c, [L(a, "etched"), L(a, "foil", idioma="es")], "borrar")["copias"] == 2
    assert not any(k[0] == a and k[1] != "normal" for k in lotes(c, 1))


def test_api_mover_editar_y_borrar_coleccion_moviendo(tmp_path, c):
    a = ia(c, A); c.close()
    with TestClient(crear_app(tmp_path / "f.db", scryfall=cliente(Mock()), dir_trabajos=tmp_path / "t"), base_url="http://testserver") as cl:
        dos = post(cl, "/api/colecciones", {"nombre": "Dos"}).json()["id"]
        r = post(cl, "/api/copias/mover", {"lotes": [L(a, cantidad=1)], "destino": dos}); assert r.status_code == 200 and r.json()["copias"] == 1
        assert post(cl, "/api/copias/mover", {"lotes": [], "destino": dos}).status_code == 422
        assert post(cl, "/api/copias/mover", {"lotes": [L(a, cantidad=0)], "destino": dos}).status_code == 422
        assert post(cl, "/api/copias/editar", {"lotes": [L(a, k=dos)], "accion": "estado"}).status_code == 422          # falta estado
        assert post(cl, "/api/copias/editar", {"lotes": [L(a, k=dos)], "accion": "estado", "estado": "MP"}).status_code == 200
        total = cl.get("/api/colecciones").json()["total"]["copias"]
        assert post(cl, "/api/colecciones/1/borrar", {"mover_a": 1}).status_code == 422
        r = post(cl, "/api/colecciones/1/borrar", {"mover_a": dos}); assert r.status_code == 200 and r.json()["movidas"] == 10
        k = cl.get("/api/colecciones").json(); assert [x["nombre"] for x in k["colecciones"]] == ["Dos"] and k["total"]["copias"] == total
