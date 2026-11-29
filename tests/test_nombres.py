"""Buscador global (/api/buscador): nombres en varios idiomas (AtomicCards de MTGJSON y listas de TCGdex falsas, sin red), sin tildes,
mayúsculas ni puntuación, límite, cada juego con lo suyo, copias y entrada inválida."""
import gzip, json
import httpx, pytest
from fastapi.testclient import TestClient
from fortuna import db, nombres as nm, scryfall as sf
from fortuna.juegos import pokemon as pk, riftbound as rb
from fortuna.main import crear_app

IMG = "https://cards.scryfall.io/normal/front/0/0/bolt.jpg"
ATOMIC = {"meta": {"version": "5"}, "data": {
    "Lightning Bolt": [{"type": "Instant", "foreignData": [{"language": "Spanish", "name": "Rayo"}, {"language": "German", "name": "Blitzschlag"},
                                                           {"language": "Japanese", "name": "稲妻"}, {"language": "Klingon", "name": "x"}]}],
    "Lightning Helix": [{"type": "Instant", "foreignData": [{"language": "Spanish", "name": "Hélice relampagueante"}]}],
    "Lim-Dûl's Vault": [{"type": "Instant"}],
    "Fire // Ice": [{"type": "Instant // Instant", "foreignData": [{"language": "French", "name": "Feu // Glace"}]}, {"type": "Instant"}]}}
TCG = {"es": [dict(id="base1-58", localId="58", name="Pikachu", image="https://assets.tcgdex.net/es/base/base1/58"),
              dict(id="swsh1-178", localId="178", name="Investigación de Profesores")],
       "en": [dict(id="base1-58", localId="58", name="Pikachu"), dict(id="base1-4", localId="4", name="Charizard"), dict(id="swsh1-178", localId="178", name="Professor's Research")],
       "de": [dict(id="base1-4", localId="4", name="Glurak"), dict(id="swsh1-178", localId="178", name="Forschung des Professors")],
       "fr": [dict(id="base1-4", localId="4", name="Dracaufeu")]}


def gz(obj): return gzip.compress(json.dumps(obj).encode())


class TcgFalso:
    def __init__(self): self.pedidas = []
    def get(self, url, **params):
        self.pedidas.append(url)
        if params: return []                          # la búsqueda por nombre de pokemon.buscar: nada nuevo
        l = url.split("/v2/")[1].split("/")[0]
        if l not in TCG: raise rb.NoEncontrada(url)   # it y pt: TCGdex no responde a ese idioma
        return TCG[l]


def poner(c, juego, gid, nombre, s, n, copias=0, datos=None, clave=None):
    with c:
        c.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id,clave) VALUES (?,?,?,?,?,?,?)", (gid, s, n, nombre, juego, gid, clave))
        if datos and juego == "mtg": c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (gid, s, n, json.dumps(datos), db.ahora()))
        elif datos: c.execute("INSERT INTO carta_ext VALUES (?,?,?,?)", (juego, gid, json.dumps(datos), db.ahora()))
        if copias:
            k = c.execute("SELECT id FROM coleccion WHERE juego=?", (juego,)).fetchone()
            k = k[0] if k else c.execute("INSERT INTO coleccion(nombre,origen,creado,juego) VALUES (?,'propia',?,?)", ("Mía " + juego, db.ahora(), juego)).lastrowid
            c.execute("INSERT INTO copia VALUES (?,?,'normal','','',?,?,?)", (k, gid, copias, db.ahora(), db.ahora()))


@pytest.fixture
def c(tmp_path):
    c = db.conectar(tmp_path / "f.db")
    poner(c, "mtg", "g-bolt", "Lightning Bolt", "m10", "146", 3, dict(name="Lightning Bolt", tl="Instant", img=IMG))
    poner(c, "mtg", "g-vault", "Lim-Dûl's Vault", "all", "48", 0, dict(name="Lim-Dûl's Vault", tl="Instant"))
    return c


def mtg(c): return nm.descargar(c, "mtg", httpx.MockTransport(lambda r: httpx.Response(200, stream=httpx.ByteStream(gz(ATOMIC)))))


def nombres(r): return [x["nombre"] for x in r["cartas"]]


def test_magic_en_varios_idiomas_con_copias_e_imagen(c):
    e = mtg(c)
    assert e["cartas"] == 4 and e["idiomas"] == ["de", "es", "fr", "ja"]
    assert "Lightning Bolt" in nombres(nm.buscar(c, "mtg", "Blitz"))[:1]   # a igual rango, primero las que tienes
    for q, idioma in (("Rayo", "es"), ("rayo", "es"), ("RAYÓ", "es"), ("blitzschlag", "de"), ("稲妻", "ja"), ("Lightning Bolt", None), ("lightning-bolt", None), ("lightningbolt", None)):
        r = nm.buscar(c, "mtg", q)
        x = r["cartas"][0]
        assert x["nombre"] == "Lightning Bolt", q
        assert (x["coincide"] or {}).get("idioma") == idioma, q
        assert x["copias"] == 3 and x["img"] == IMG and x["impresion_id"] == "g-bolt" and x["tipo"] == "Instant" and x["set"] == "M10", q
    assert nm.buscar(c, "mtg", "feu glace")["cartas"][0]["nombre"] == "Fire // Ice"   # «//» es puntuación
    assert nm.buscar(c, "mtg", "helice")["cartas"][0]["coincide"] == dict(nombre="Hélice relampagueante", idioma="es")
    assert nombres(nm.buscar(c, "mtg", "lightning"))[:2] == ["Lightning Bolt", "Lightning Helix"]


def test_sin_fichero_busca_en_ingles_sin_tildes_ni_puntuacion(c):
    for q in ("lim dul", "LIM-DÛL", "limdul", "dûl's vault"): assert nombres(nm.buscar(c, "mtg", q)) == ["Lim-Dûl's Vault"], q
    assert nm.buscar(c, "mtg", "rayo")["cartas"] == [] and nm.estado(c, "mtg")["idiomas"] == []


def test_limite_y_total(c):
    for i in range(30): poner(c, "mtg", f"g{i}", f"Zzqgoblin {i:02}", "m10", str(200 + i))
    r = nm.buscar(c, "mtg", "zzqgoblin", limite=5)
    assert len(r["cartas"]) == 5 and r["total"] == 30 and nombres(r)[0] == "Zzqgoblin 00"
    assert len(nm.buscar(c, "mtg", "zzqgoblin", limite=999)["cartas"]) == 30 and nm.MAX_LIMITE == 50   # el tope es MAX_LIMITE


def test_cada_juego_con_lo_suyo_y_pokemon_por_id(c):
    tcg = TcgFalso(); e = nm.descargar(c, "pokemon", cliente=tcg)
    assert e["idiomas"] == ["de", "en", "fr"] and e["cartas"] == 3
    poner(c, "pokemon", "pk:swsh1-178", "Professor's Research", "swsh1", "178", 2, dict(name="Professor's Research", cat="Trainer"))   # guardada en inglés
    for q in ("investigacion", "Professor's Research", "forschung des"):
        r = nm.buscar(c, "pokemon", q)
        assert nombres(r) == ["Investigación de Profesores"], q   # una sola carta: la fila en inglés es la misma
        assert r["cartas"][0]["copias"] == 2 and r["cartas"][0]["impresion_id"] == "pk:swsh1-178"
    g = nm.buscar(c, "pokemon", "glurak")["cartas"][0]
    assert g["nombre"] == "Charizard" and g["coincide"] == dict(nombre="Glurak", idioma="de") and g["impresion_id"] is None   # sin es: el de en
    assert nm.buscar(c, "pokemon", "pikachu")["cartas"][0]["img"] == "https://assets.tcgdex.net/es/base/base1/58/low.webp"
    assert nm.buscar(c, "mtg", "pikachu")["cartas"] == [] and nm.buscar(c, "pokemon", "rayo")["cartas"] == []
    poner(c, "riftbound", "rb:1", "Jinx (Signature)", "ogn", "1", 1, dict(name="Jinx (Signature)", t="Unit"), clave="Jinx")
    poner(c, "riftbound", "rb:2", "Jinx", "ogn", "2", 2, dict(name="Jinx", t="Unit"), clave="Jinx")
    r = nm.buscar(c, "riftbound", "JINX")
    assert nombres(r) == ["Jinx"] and r["cartas"][0]["copias"] == 3 and r["cartas"][0]["tipo"] == "Unit"
    with pytest.raises(nm.NombresError): nm.descargar(c, "riftbound")
    assert nm.estado(c, "riftbound")["descargable"] is False


def test_entrada_invalida(c):
    for q in ("", "a", "!!", " - ", "é"):
        with pytest.raises(ValueError): nm.buscar(c, "mtg", q)


def test_descarga_que_falla_conserva_lo_anterior(c):
    mtg(c)
    for t in (lambda r: httpx.Response(503), lambda r: httpx.Response(200, stream=httpx.ByteStream(b"no es gzip")), lambda r: httpx.Response(200, stream=httpx.ByteStream(gz({"data": {}})))):
        with pytest.raises(nm.NombresError): nm.descargar(c, "mtg", httpx.MockTransport(t))
    assert nm.buscar(c, "mtg", "rayo")["cartas"][0]["nombre"] == "Lightning Bolt"
    def caida(r): raise httpx.ConnectError("sin red")
    with pytest.raises(nm.NombresError, match="salida a mtgjson.com"): nm.descargar(c, "mtg", httpx.MockTransport(caida))


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,pokemon,riftbound")
    def caida(r): raise httpx.ConnectError("sin red")
    app = crear_app(tmp_path / "f.db", scryfall=sf.Scryfall(transport=httpx.MockTransport(caida), dormir=lambda s: None), dir_trabajos=tmp_path / "t",
                    clientes={"pokemon": TcgFalso()})
    with TestClient(app, base_url="http://testserver") as cl:
        c = db.conectar(tmp_path / "f.db")
        poner(c, "mtg", "g-bolt", "Lightning Bolt", "m10", "146", 3, dict(name="Lightning Bolt", tl="Instant", img=IMG))
        for malo in ({"q": ""}, {"q": "a"}, {"q": "!!"}, {"q": "x" * 101}, {"q": "rayo", "limite": 0}, {"q": "rayo", "limite": 51}, {"q": "rayo", "juego": "MTG!"}, {"q": "rayo", "juego": "yugioh"}, {}):
            assert cl.get("/api/buscador", params=malo).status_code == 422, malo
        r = cl.get("/api/buscador", params={"q": "rayo"}).json()
        assert r["cartas"] == [] and r["sin_red"] is True   # sin nombres descargados ni red: lo dice
        app.state.transporte_nombres = httpx.MockTransport(lambda r: httpx.Response(503))
        assert cl.post("/api/buscador/nombres", json={"juego": "mtg"}).status_code == 502
        app.state.transporte_nombres = httpx.MockTransport(lambda r: httpx.Response(200, stream=httpx.ByteStream(gz(ATOMIC))))
        assert cl.post("/api/buscador/nombres", json={"juego": "mtg"}).json()["idiomas"] == ["de", "es", "fr", "ja"]
        assert cl.get("/api/buscador/nombres", params={"juego": "mtg"}).json()["cartas"] == 4
        x = cl.get("/api/buscador", params={"q": "Blitzschlag", "remoto": "false"}).json()["cartas"][0]
        assert x["nombre"] == "Lightning Bolt" and x["copias"] == 3 and x["coincide"]["idioma"] == "de"
        assert cl.post("/api/buscador/nombres", json={"juego": "pokemon"}).json()["idiomas"] == ["de", "en", "fr"]
        assert cl.get("/api/buscador", params={"q": "dracaufeu", "juego": "pokemon"}).json()["cartas"][0]["nombre"] == "Charizard"
        assert cl.post("/api/buscador/nombres", json={"juego": "riftbound"}).status_code == 422
        monkeypatch.setenv("FORTUNA_IMAGENES", "0")
        assert cl.get("/api/buscador", params={"q": "bolt"}).json()["cartas"][0]["img"] is None
