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


def test_preparar_magic_guarda_impresion_y_precio_para_la_vista_ampliada(tmp_path):
    """Una carta de Magic que no está en ninguna colección: se pide a Scryfall, queda como 'sf:<id>' con su precio y abre la vista ampliada."""
    from tests.test_buscador import SfFalso, carta, sid
    falso = SfFalso(); w = "https://cards.scryfall.io/normal/front/0/0/wurm.jpg"
    falso.prints["Gorger Wurm"] = [dict(carta("Gorger Wurm", "arb", "56", mana_cost="{3}{R}{G}", rarity="common",
                                              prices={"eur": "0.15", "usd": "0.20", "usd_foil": "1.5"}, image_uris={"normal": w}), type_line="Creature — Wurm")]
    app = crear_app(tmp_path / "f.db", scryfall=sf.Scryfall(transport=falso.transporte(), dormir=lambda s: None), dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as cl:
        for malo in ({}, {"nombre": ""}, {"nombre": "x", "set": "a b"}, {"nombre": "x", "juego": "yugioh"}, {"nombre": "x", "otro": 1}):
            assert cl.post("/api/cartas/preparar", json=malo).status_code == 422, malo
        r = cl.post("/api/cartas/preparar", json={"nombre": "Gorger Wurm", "set": "ARB", "numero": "56"}).json()
        assert r == {"impresion_id": "sf:" + sid("arb", "56"), "sin_red": False}
        a = cl.get("/api/cartas/ampliada", params={"impresion_id": r["impresion_id"]}).json()
        assert a["nombre"] == "Gorger Wurm" and a["img"] == w and a["lotes"] == [] and ["Coste", "{3}{R}{G}"] in a["campos"]
        assert {(p["acabado"], p["moneda"], p["valor"]) for p in a["precios"]} == {("normal", "EUR", 15), ("normal", "USD", 20), ("foil", "USD", 150)}
        n = len(falso.peticiones)
        assert cl.post("/api/cartas/preparar", json={"nombre": "Gorger Wurm", "impresion_id": r["impresion_id"]}).json()["impresion_id"] == r["impresion_id"]
        assert len(falso.peticiones) == n   # ya tiene precio: no se vuelve a pedir
        assert cl.get("/api/buscador", params={"q": "gorger", "remoto": "false"}).json()["cartas"][0]["impresion_id"] == r["impresion_id"]
        assert cl.get("/api/copias").json()["total"] == 0   # ninguna copia nueva: es caché
        assert cl.post("/api/cartas/preparar", json={"nombre": "No Existe Jamás"}).status_code == 404
        assert cl.post("/api/cartas/preparar", json={"nombre": "x", "impresion_id": "no-existe"}).status_code == 404


def test_preparar_sin_red_usa_la_cache_y_pokemon_pide_su_precio(tmp_path, monkeypatch):
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,pokemon,riftbound")
    def caida(r): raise httpx.ConnectError("sin red")
    class Tcg(TcgFalso):
        def get(self, url, **params):
            if "/cards/" in url: return dict(id="swsh1-178", localId="178", name="Investigación de Profesores", category="Entrenador",
                                             pricing={"cardmarket": {"unit": "EUR", "trend": 0.3}}, variants={"normal": True})
            return super().get(url, **params)
    app = crear_app(tmp_path / "f.db", scryfall=sf.Scryfall(transport=httpx.MockTransport(caida), dormir=lambda s: None), dir_trabajos=tmp_path / "t", clientes={"pokemon": Tcg()})
    with TestClient(app, base_url="http://testserver") as cl:
        c = db.conectar(tmp_path / "f.db")
        with c: c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", ("11111111-2222-3333-4444-555555555555", "arb", "56", json.dumps(dict(name="Gorger Wurm", tl="Creature", mc="{3}{R}{G}", ot="")), db.ahora()))
        r = cl.post("/api/cartas/preparar", json={"nombre": "Gorger Wurm"}).json()
        assert r == {"impresion_id": "sf:11111111-2222-3333-4444-555555555555", "sin_red": True}
        assert cl.get("/api/cartas/ampliada", params={"impresion_id": r["impresion_id"]}).json()["precios"] == []   # sin red: sin precio, y se dice
        poner(c, "pokemon", "pk:swsh1-178", "Investigación de Profesores", "swsh1", "178", 0, dict(name="Investigación de Profesores", lang="es"))
        with c: c.execute("UPDATE impresion SET ext_id='swsh1-178' WHERE gathers_id='pk:swsh1-178'"); c.execute("UPDATE carta_ext SET ext_id='swsh1-178' WHERE ext_id='pk:swsh1-178'")
        r = cl.post("/api/cartas/preparar", json={"juego": "pokemon", "nombre": "x", "impresion_id": "pk:swsh1-178"}).json()
        a = cl.get("/api/cartas/ampliada", params={"impresion_id": "pk:swsh1-178"}).json()
        assert r["impresion_id"] == "pk:swsh1-178" and [(p["moneda"], p["valor"]) for p in a["precios"]] == [("EUR", 30)]
        assert cl.post("/api/cartas/preparar", json={"juego": "riftbound", "nombre": "Jinx"}).status_code == 422   # su catálogo ya está en local


def test_sin_salida_a_mtgjson_usa_el_atomiccards_copiado_a_mano(c, tmp_path):
    """Red que bloquea mtgjson.com: «Descargar nombres» usa AtomicCards.json.gz (o .json) de la carpeta de la BD, con el mismo procesado."""
    def bloqueada(r): raise httpx.ConnectError("bloqueado")
    t = httpx.MockTransport(bloqueada)
    with pytest.raises(nm.NombresError, match="cópialo a la carpeta de datos"): nm.descargar(c, "mtg", t)   # sin fichero: lo explica
    (tmp_path / "AtomicCards.json").write_text(json.dumps(ATOMIC), encoding="utf-8")
    e = nm.descargar(c, "mtg", t)
    assert e["origen"] == "MTGJSON (fichero local AtomicCards.json)" and e["idiomas"] == ["de", "es", "fr", "ja"] and "carpeta de datos" in e["ayuda"]
    (tmp_path / "AtomicCards.json.gz").write_bytes(gz({"data": {"Lightning Bolt": ATOMIC["data"]["Lightning Bolt"]}}))   # .gz va primero
    assert nm.descargar(c, "mtg", t)["cartas"] == 1 and nm.buscar(c, "mtg", "rayo")["cartas"][0]["nombre"] == "Lightning Bolt"
    (tmp_path / "AtomicCards.json.gz").write_bytes(b"roto")
    with pytest.raises(nm.NombresError, match="no se pudo leer"): nm.descargar(c, "mtg", t)
    assert nm.estado(c, "mtg")["cartas"] == 1   # se conserva lo anterior
    with pytest.raises(nm.NombresError): nm.descargar(c, "pokemon", cliente=type("Caido", (), {"get": lambda self, url, **k: (_ for _ in ()).throw(rb.NoDisponible("x"))})())


def test_todas_las_impresiones_de_una_carta(tmp_path, monkeypatch):
    """«Crecimiento gigante» -> Giant Growth -> todas sus ediciones (orden de Scryfall: la más nueva primero), con rareza, precio y tus
    copias; sin red, las guardadas. Riftbound: sus variantes del catálogo local. Pokémon: las de ese nombre."""
    from tests.test_buscador import SfFalso, carta
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,pokemon,riftbound")
    falso = SfFalso()
    falso.prints["Giant Growth"] = [dict(carta("Giant Growth", s, n, rarity=r, prices=p), type_line="Instant") for s, n, r, p in (
        ("dsc", "180", "common", {"eur": "0.30"}), ("bro", "183", "common", {"eur": "0.10", "usd": "0.12"}), ("lea", "198", "common", {"usd": "40.00"}))]
    app = crear_app(tmp_path / "f.db", scryfall=sf.Scryfall(transport=falso.transporte(), dormir=lambda s: None), dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as cl:
        c = db.conectar(tmp_path / "f.db")
        poner(c, "mtg", "g-gg", "Giant Growth", "bro", "183", 1)
        for malo in ({}, {"nombre": " "}, {"nombre": "x", "limite": 0}, {"nombre": "x", "juego": "yugioh"}):
            assert cl.get("/api/buscador/impresiones", params=malo).status_code == 422, malo
        r = cl.get("/api/buscador/impresiones", params={"nombre": "Giant Growth"}).json()
        assert [(x["set"], x["numero"], x["copias"], x["rareza"], x["precio"], x["moneda"]) for x in r["impresiones"]] == [
            ("DSC", "180", 0, "common", 30, "EUR"), ("BRO", "183", 1, "common", 10, "EUR"), ("LEA", "198", 0, "common", 4000, "USD")]
        assert r["total"] == 3 and r["sin_red"] is False and r["impresiones"][1]["impresion_id"] in ("g-gg", "csv:bro:183")   # la semilla ya tiene BRO 183
        assert len(cl.get("/api/buscador/impresiones", params={"nombre": "Giant Growth", "limite": 2}).json()["impresiones"]) == 2
        x = r["impresiones"][0]   # una que no tienes: preparar la guarda y abre la vista ampliada con su precio
        assert cl.post("/api/cartas/preparar", json={"nombre": "Giant Growth", "set": x["set"], "numero": x["numero"]}).status_code == 200
        poner(c, "riftbound", "rb:1", "Jinx (Signature)", "ogn", "1", 1, dict(name="Jinx (Signature)", r="Epic"), clave="Jinx")
        poner(c, "riftbound", "rb:2", "Jinx", "ogn", "2", 0, dict(name="Jinx", r="Rare"), clave="Jinx")
        r = cl.get("/api/buscador/impresiones", params={"nombre": "Jinx", "juego": "riftbound"}).json()
        assert [(x["nombre"], x["copias"], x["rareza"]) for x in r["impresiones"]] == [("Jinx (Signature)", 1, "Epic"), ("Jinx", 0, "Rare")]
    def caida(req): raise httpx.ConnectError("sin red")
    app = crear_app(tmp_path / "f.db", scryfall=sf.Scryfall(transport=httpx.MockTransport(caida), dormir=lambda s: None), dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as cl:
        r = cl.get("/api/buscador/impresiones", params={"nombre": "Giant Growth"}).json()
        assert r["sin_red"] is True and {(x["set"], x["numero"]) for x in r["impresiones"]} >= {("DSC", "180"), ("BRO", "183"), ("LEA", "198")}   # lo guardado
        assert next(x for x in r["impresiones"] if x["set"] == "DSC")["precio"] == 30   # el precio que guardó preparar
