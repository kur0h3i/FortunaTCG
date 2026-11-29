"""J1, registro de juegos: por defecto solo Magic (misma CSP y mismas respuestas); un juego sin terminar no se activa; con otro
juego activo, cada colección es de su juego, el valor va en la moneda de cada juego y el total global nunca suma monedas."""
import pytest
from fortuna import coleccion as col, juegos
from fortuna.juegos import riftbound as rb
from tests.test_api import post
from tests.test_api_coleccion import bd, cl, imp  # noqa: F401  (fixtures)


def test_por_defecto_solo_magic_y_csp_de_siempre(cl, monkeypatch):
    assert [j["clave"] for j in cl.get("/api/juegos").json()["juegos"]] == ["mtg"]
    assert "img-src 'self' data: https://cards.scryfall.io;" in cl.get("/api/juegos").headers["content-security-policy"]
    monkeypatch.setattr(juegos.TODOS["pokemon"], "listo", False)   # un juego sin terminar no se activa aunque se pida
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,pokemon")
    assert list(juegos.activos()) == ["mtg"]
    assert cl.get("/api/colecciones", params={"juego": "pokemon"}).status_code == 422
    assert post(cl, "/api/colecciones", {"nombre": "P", "juego": "pokemon"}).status_code == 422
    assert cl.get("/api/cartas/buscar", params={"q": "pika", "juego": "pokemon"}).status_code == 422
    assert post(cl, "/api/precios/actualizar", {"juego": "pokemon"}).status_code == 422


@pytest.fixture
def con_rb(monkeypatch):
    """Riftbound activo (en J1 todavía sin red: solo hace falta el descriptor)."""
    monkeypatch.setattr(rb, "listo", True); monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,riftbound")


def test_colecciones_por_juego_y_total_por_moneda(cl, bd, con_rb):
    i = imp(bd); k = post(cl, "/api/colecciones", {"nombre": "Magic"}).json()["id"]
    r = post(cl, "/api/colecciones", {"nombre": "Rift", "juego": "riftbound"}); assert r.status_code == 201 and r.json()["juego"] == "riftbound"
    kr = r.json()["id"]
    with bd:
        bd.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id) VALUES ('rb:ogn-011','ogn','11','Jinx','riftbound','ogn-011')")
        bd.executemany("INSERT INTO precio VALUES (?,?,?,?,'t','x')", [(i, "normal", "EUR", 150), ("rb:ogn-011", "normal", "USD", 200), ("rb:ogn-011", "normal", "EUR", 999)])
    col.poner(bd, k, i, 2); col.poner(bd, kr, "rb:ogn-011", 3)
    assert post(cl, "/api/copias", {"coleccion_id": kr, "impresion_id": i, "cantidad": 1}).status_code == 422          # de otro juego
    assert post(cl, "/api/copias", {"coleccion_id": kr, "impresion_id": "rb:ogn-011", "cantidad": 1, "acabado": "etched"}).status_code == 422
    m, rj = cl.get("/api/colecciones").json(), cl.get("/api/colecciones", params={"juego": "riftbound"}).json()
    assert [x["nombre"] for x in m["colecciones"]] == ["Magic"] and m["total"]["valor"] == 300 and m["precios"]["moneda"] == "EUR"
    assert [x["nombre"] for x in rj["colecciones"]] == ["Rift"] and rj["total"]["valor"] == 600 and rj["precios"]["moneda"] == "USD"   # nunca el EUR de otra fuente
    assert {x["moneda"]: x["valor"] for x in m["totales"]} == {"EUR": 300, "USD": 600} == {x["moneda"]: x["valor"] for x in rj["totales"]}
    assert [x["nombre"] for x in cl.get("/api/copias", params={"juego": "riftbound"}).json()["filas"]] == ["Jinx"]
    assert cl.get("/api/copias").json()["total"] == 1 and cl.get("/api/copias", params={"juego": "riftbound", "acabado": "etched"}).status_code == 422
    assert "img-src 'self' data: https://cards.scryfall.io;" in cl.get("/api/juegos").headers["content-security-policy"]   # Riftbound sin imágenes por defecto


def test_imagenes_por_juego(con_rb, monkeypatch):
    assert juegos.imagenes("mtg") and not juegos.imagenes("riftbound")
    monkeypatch.setenv("FORTUNA_IMAGENES_RIFTBOUND", "1"); assert juegos.imagenes("riftbound")
    from fortuna.main import csp
    assert "img-src 'self' data: https://cards.scryfall.io https://cmsassets.rgpub.io;" in csp()
    monkeypatch.setenv("FORTUNA_IMAGENES", "0"); assert not juegos.imagenes("riftbound") and "img-src 'self' data:;" in csp()
