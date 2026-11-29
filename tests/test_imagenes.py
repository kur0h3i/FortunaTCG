"""Imágenes de cartas enlazadas a cards.scryfall.io: CSP con el host solo si están encendidas, URLs de otro host descartadas,
la de la cara 0 en cartas dobles, img como campo vivo sobre la semilla y `dorado` sin cambios (solo compara campos de la semilla)."""
import json
from fastapi.testclient import TestClient
from fortuna import coleccion as col, db, scryfall as sf
from fortuna.main import crear_app
from tests.test_scryfall import RAW

U = "https://cards.scryfall.io/normal/front/a/b/ab.jpg?1"


def test_convertir_solo_acepta_cards_scryfall_io():
    assert sf.convertir(dict(RAW, image_uris={"normal": U}))["img"] == U
    assert sf.convertir(dict(RAW, image_uris=None, card_faces=[dict(RAW["card_faces"][0], image_uris={"normal": U}), RAW["card_faces"][1]]))["img"] == U
    for malo in ("http://cards.scryfall.io/x.jpg", "https://cards.scryfall.io.evil.com/x.jpg", "https://evil.com/https://cards.scryfall.io/",
                 'https://cards.scryfall.io/x"onerror=1', "javascript:alert(1)", None, 7):
        assert sf.convertir(dict(RAW, image_uris={"normal": malo}))["img"] is None, malo
    assert "img" not in json.load(open("datos/cards_full.json"))[0]   # dorado compara solo los campos de la semilla: img no le afecta


def test_img_entra_como_campo_vivo_en_la_semilla(tmp_path):
    c = db.conectar(tmp_path / "f.db")
    s, n = c.execute("SELECT set_code, collector FROM carta_scryfall LIMIT 1").fetchone()
    antes = json.loads(c.execute("SELECT datos FROM carta_scryfall WHERE set_code=? AND collector=?", (s, n)).fetchone()[0])
    sf.guardar(c, [dict(sf.convertir(dict(RAW, set=s, collector_number=n, name="Otro nombre", image_uris={"normal": U})), _sid="aaaaaaaa-0000-0000-0000-000000000009")])
    d = json.loads(c.execute("SELECT datos FROM carta_scryfall WHERE set_code=? AND collector=?", (s, n)).fetchone()[0])
    assert d["img"] == U and d["name"] == antes["name"] and "_pr" not in d


def test_csp_y_api_segun_el_interruptor(tmp_path, monkeypatch):
    app = crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as cl:
        c = db.conectar(tmp_path / "f.db"); s, n = c.execute("SELECT set_code, collector FROM carta_scryfall LIMIT 1").fetchone()
        sf.guardar(c, [dict(sf.convertir(dict(RAW, set=s, collector_number=n, image_uris={"normal": U})), _sid="aaaaaaaa-0000-0000-0000-000000000009")])
        k = col.crear(c, "C")["id"]; col.poner(c, k, f"csv:{s}:{n}", 1); c.close()
        r = cl.get("/api/copias")
        assert "img-src 'self' data: https://cards.scryfall.io;" in r.headers["content-security-policy"] and r.json()["filas"][0]["img"] == U
        assert cl.get("/api/colecciones").json()["imagenes"] is True
        monkeypatch.setenv("FORTUNA_IMAGENES", "0")
        r = cl.get("/api/copias")
        assert "img-src 'self' data:;" in r.headers["content-security-policy"] and "scryfall" not in r.headers["content-security-policy"]
        assert r.json()["filas"][0]["img"] is None and cl.get("/api/colecciones").json()["imagenes"] is False
