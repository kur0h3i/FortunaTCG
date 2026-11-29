import json, httpx, pytest
from fortuna import db, inventario as inv, scryfall as sf
from tests.test_inventario import junto

RAW = {  # forma de Scryfall; construida a mano (NO es una respuesta real)
    "id": "aaaaaaaa-0000-0000-0000-000000000001", "set": "fin", "collector_number": "284", "name": "Jidoor, Aristocratic Capital // Overture",
    "layout": "adventure", "cmc": 0.0, "color_identity": ["U"], "rarity": "rare", "edhrec_rank": 5, "prices": {"usd": "1.19"},
    "keywords": ["Mill"], "produced_mana": ["U"], "game_changer": True,
    "type_line": "Land — Town // Sorcery — Adventure", "legalities": {"standard": "legal", "modern": "legal", "commander": "banned"},
    "card_faces": [{"mana_cost": "", "oracle_text": "A", "colors": []}, {"mana_cost": "{4}{U}{U}", "oracle_text": "B"}],
    "all_parts": [{"component": "token", "name": "Treasure", "type_line": "Token Artifact — Treasure"}, {"component": "combo_piece", "name": "X"}],
}


def test_convertir_forma_cards_full():
    x = sf.convertir(RAW)
    assert x["mc"] == "{4}{U}{U}" and x["ot"] == "A // B" and x["ci"] == "U" and x["col"] == "" and x["cmc"] == 0
    assert x["lg"]["mod"] == "legal" and x["lg"]["com"] == "banned" and x["lg"]["pio"] == "not_legal"
    assert x["gc"] is True and x["tk"] == [{"n": "Treasure", "t": "Token Artifact — Treasure"}]
    base = json.load(open("datos/cards_full.json"))[0]
    assert set(base) <= set(x)


class Reloj:
    def __init__(self): self.t = 0.0; self.dormido = []
    def now(self): return self.t
    def dormir(self, s): self.dormido.append(s); self.t += s


def cliente(handler):
    r = Reloj()
    return sf.Scryfall(transport=httpx.MockTransport(handler), dormir=r.dormir, reloj=r.now), r


def test_troceo_75_limitador_y_cabeceras():
    vistos = []
    def h(req):
        vistos.append(req); ids = json.loads(req.content)["identifiers"]; assert len(ids) <= 75
        return httpx.Response(200, json={"data": [], "not_found": ids})
    s, r = cliente(h)
    _, nf = s.coleccion([{"set": "fin", "collector_number": str(i)} for i in range(160)])
    assert len(vistos) == 3 and len(nf) == 160
    assert vistos[0].headers["user-agent"].startswith("Fortuna/") and vistos[0].headers["accept"] == "application/json"
    assert len(r.dormido) == 2 and all(abs(d - 0.55) < 1e-9 for d in r.dormido)  # <= 2 peticiones/s


def test_429_respeta_retry_after_y_5xx_con_backoff():
    n = {"i": 0}
    def h(req):
        n["i"] += 1
        if n["i"] == 1: return httpx.Response(429, headers={"Retry-After": "3"})
        if n["i"] == 2: return httpx.Response(503)
        return httpx.Response(200, json={"data": [RAW], "not_found": []})
    s, r = cliente(h)
    out, _ = s.coleccion([{"id": RAW["id"]}])
    assert out[0]["name"].startswith("Jidoor") and 3.0 in r.dormido and 2 in r.dormido


def test_se_rinde_tras_5_intentos():
    s, _ = cliente(lambda req: httpx.Response(500))
    with pytest.raises(sf.ScryfallNoDisponible):
        s.coleccion([{"id": "x"}])


def test_cache_guardar_y_caducidad(tmp_path):
    c = db.conectar(tmp_path / "f.db"); inv.aplicar_csv(c, inv.parse_csv(junto()))
    assert len(sf.caducadas(c)) == 418  # la semilla no trae gc ni tk: hay que pedirlo todo
    sf.guardar(c, [dict(sf.convertir(RAW), _sid=RAW["id"])])
    assert len(sf.caducadas(c)) == 417
    assert c.execute("SELECT scryfall_id FROM impresion WHERE set_code='fin' AND collector='284'").fetchone()[0] == RAW["id"]
    c.execute("UPDATE carta_scryfall SET obtenido='2020-01-01T00:00:00+00:00' WHERE scryfall_id=?", (RAW["id"],))
    assert len(sf.caducadas(c)) == 418
    assert len(sf.caducadas(c, forzar=True)) == 418


def test_enriquecer_scryfall_caido_no_rompe(tmp_path):
    c = db.conectar(tmp_path / "f.db"); inv.aplicar_csv(c, inv.parse_csv(junto()))
    s, _ = cliente(lambda req: httpx.Response(503))
    r = sf.enriquecer(c, s)
    assert "Scryfall no disponible" in r["aviso"] and inv.own(c)  # la disponibilidad sigue


@pytest.mark.red
def test_dorado_real():
    """Necesita red. En el servidor: python -m fortuna.cli dorado"""
    from fortuna import cli
    assert cli.dorado() == 0


def test_guardar_no_sobrescribe_la_semilla_salvo_campos_vivos(tmp_path):
    from fortuna import db, scryfall as sf
    c = db.conectar(tmp_path / "f.db")
    s, n = c.execute("SELECT set_code, collector FROM carta_scryfall LIMIT 1").fetchone()
    antes = json.loads(c.execute("SELECT datos FROM carta_scryfall WHERE set_code=? AND collector=?", (s, n)).fetchone()[0])
    nueva = dict(antes, ot="TEXTO DISTINTO", tl="Otra cosa", gc=True, usd="9.99", _sid="abc"); nueva["s"], nueva["n"] = s, n
    sf.guardar(c, [nueva])
    d = json.loads(c.execute("SELECT datos FROM carta_scryfall WHERE set_code=? AND collector=?", (s, n)).fetchone()[0])
    assert d["ot"] == antes["ot"] and d["tl"] == antes["tl"] and d["gc"] is True and d["usd"] == "9.99"
    nueva2 = dict(antes, name="Nueva", n="zzz", _sid="def"); nueva2["s"] = s
    sf.guardar(c, [nueva2])
    assert json.loads(c.execute("SELECT datos FROM carta_scryfall WHERE collector='zzz'").fetchone()[0])["name"] == "Nueva"


def test_200_que_no_es_json_es_error_controlado():
    s, _ = cliente(lambda req: httpx.Response(200, text="<html>mantenimiento</html>"))
    with pytest.raises(sf.ScryfallNoDisponible):
        s.coleccion([{"id": "x"}])


def test_poder_y_resistencia_solo_de_la_cara_delantera():
    raw = dict(RAW, card_faces=[{"mana_cost": "{1}", "oracle_text": "A", "colors": []},
                                {"mana_cost": "", "oracle_text": "B", "power": "0", "toughness": "0"}])
    raw.pop("power", None); raw.pop("toughness", None)
    x = sf.convertir(raw); assert x["pw"] is None and x["tg"] is None
    raw["card_faces"][0].update(power="2", toughness="3"); x = sf.convertir(raw); assert (x["pw"], x["tg"]) == ("2", "3")
