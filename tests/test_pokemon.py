"""J3, Pokémon: TCGdex simulado (sin red real). Búsqueda en es y, si no hay, en en, guardada en local (sin red, lo guardado); alta;
precios de Cardmarket en EUR (según `variants`: trend la normal o la solo holo, trend-holo el reverse o la holo sin reverse; 0 = sin precio) y TCGplayer en USD, cada uno
en su moneda; clave de propiedad;
apagado por defecto; `pasar-a-propia --juego pokemon --csv` todo o nada; la huella de Magic no cambia."""
import json
import httpx, pytest
from fastapi.testclient import TestClient
from fortuna import cli, db, juegos, pasar as ps
from fortuna.juegos import pokemon as pk
from fortuna.main import crear_app
from tests.test_api import post
from tests.test_huella import preparar

IMG = "https://assets.tcgdex.net/es/swsh/swsh3/136"
ATQ = [dict(name="Impactrueno", damage=20)]


def ficha(i, nombre, cat="Pokémon", hp=60, ataques=ATQ, pricing=None, **extra):
    return dict(dict(id=i, localId=i.rsplit("-", 1)[1], name=nombre, image=IMG, category=cat, hp=hp, attacks=ataques, rarity="Común",
                     set=dict(id=i.rsplit("-", 1)[0], name="Oscuridad Incandescente"), variants=dict(normal=True, reverse=True, holo=False),
                     pricing=pricing), **extra)


PRECIOS = dict(cardmarket=dict(unit="EUR", avg=0.3, trend=0.25, **{"trend-holo": 1.1}),
               tcgplayer=dict(unit="USD", normal=dict(marketPrice=0.4), **{"reverse-holofoil": dict(marketPrice=0.9)}))
ES = {"swsh3-136": ficha("swsh3-136", "Pikachu", pricing=PRECIOS),
      "sv01-050": ficha("sv01-050", "Pikachu", hp=70, ataques=[dict(name="Chispa", damage=30)], pricing=dict(cardmarket=dict(trend=2))),
      "sv01-190": ficha("sv01-190", "Investigación de Profesores", cat="Entrenador", hp=None, ataques=None)}
EN = {"base1-58": ficha("base1-58", "Pikachu", pricing=dict(tcgplayer=dict(normal=dict(marketPrice=5)))),
      "base1-4": ficha("base1-4", "Charizard", hp=120)}


class Falso:
    """TCGdex: /v2/{es,en}/cards?name=… (contiene, o eq:) y /v2/{lang}/cards/{id}; cuenta las peticiones y puede caerse."""
    def __init__(self): self.pedidas, self.caido = [], False

    def __call__(self, req):
        self.pedidas.append(str(req.url))
        if self.caido: return httpx.Response(503)
        assert req.headers["user-agent"].startswith("Fortuna/") and req.url.host == "api.tcgdex.net"
        _, _, lang, _, *resto = req.url.path.split("/")
        base = ES if lang == "es" else EN
        if resto:
            return httpx.Response(200, json=base[resto[0]]) if resto[0] in base else httpx.Response(404, json={"error": "no"})
        q = req.url.params["name"]
        ok = (lambda n: n == q[3:]) if q.startswith("eq:") else (lambda n: q.lower() in n.lower())   # eq: distingue mayúsculas, como TCGdex
        breves = [dict(id=x["id"], localId=x["localId"], name=x["name"], image=x["image"]) for x in base.values() if ok(x["name"])]
        return httpx.Response(200, json=breves + ([{"id": "<b>", "name": "mala"}] if breves else []))


@pytest.fixture
def red():
    f = Falso(); f.cli = pk.Cliente(transport=httpx.MockTransport(f), dormir=lambda s: None); return f


def test_busqueda_es_luego_en_y_sin_red_lo_guardado(tmp_path, red):
    c = db.conectar(tmp_path / "f.db")
    r = pk.buscar(c, red.cli, "pika")
    assert r["nombres"] == ["Pikachu"] and r["fuente"] == "local+tcgdex" and len(red.pedidas) == 1 and "/es/" in red.pedidas[0]
    assert pk.buscar(c, red.cli, "chari")["nombres"] == ["Charizard"] and "/en/" in red.pedidas[-1]       # no está en es: en
    im = {r["gathers_id"]: dict(r) for r in c.execute("SELECT * FROM impresion WHERE juego='pokemon'")}
    assert im["pk:swsh3-136"]["set_code"] == "swsh3" and im["pk:swsh3-136"]["collector"] == "136" and "pk:<b>" not in im
    d = json.loads(c.execute("SELECT datos FROM carta_ext WHERE ext_id='swsh3-136'").fetchone()[0])
    assert d == dict(name="Pikachu", lang="es", img=IMG + "/low.webp")
    red.caido = True
    r = pk.buscar(c, red.cli, "pik"); assert r["nombres"] == ["Pikachu"] and r["sin_red"]
    red.caido = False
    imp = pk.impresiones(c, red.cli, "pikachu")["impresiones"]
    assert [x["impresion_id"] for x in imp] == ["pk:sv01-050", "pk:swsh3-136"] and "eq%3APikachu" in red.pedidas[-1]   # en es hay: base1-58 no
    assert not pk.impresiones(c, red.cli, "charmander")["impresiones"] and "eq%3Acharmander" in red.pedidas[-1]          # no guardada: tal cual
    red.caido = True; assert pk.impresiones(c, red.cli, "pikachu")["sin_red"]


def test_clave_de_propiedad():
    d = lambda i: pk._detalle(dict(ES, **EN)[i], "es")["clave"]
    assert d("sv01-190") == "Investigación de Profesores"                                                   # Entrenador: el nombre
    assert d("swsh3-136").startswith("Pikachu #") and d("swsh3-136") != d("sv01-050")                     # otros PS y ataques
    assert d("swsh3-136") == d("base1-58")                                                                  # mismo texto: la misma


def test_precios_por_moneda():
    assert pk._precios(ES["swsh3-136"]) == {("normal", "EUR"): 25, ("reverse", "EUR"): 110, ("normal", "USD"): 40, ("reverse", "USD"): 90}
    eur = lambda var, trend, holo: pk._precios(dict(variants=var, pricing=dict(cardmarket={"unit": "EUR", "trend": trend, "trend-holo": holo})))
    v = lambda **k: dict(dict(normal=False, holo=False, reverse=False), **k)
    assert eur(v(holo=True), 7.9, 0) == {("holo", "EUR"): 790}                                             # sv03.5-006, solo holo: el 0, sin precio
    assert eur(v(normal=True, reverse=True), 14, 34) == {("normal", "EUR"): 1400, ("reverse", "EUR"): 3400}   # swsh3-136
    assert eur(v(normal=True, holo=True), 0.58, 7.40) == {("normal", "EUR"): 58, ("holo", "EUR"): 740}      # 2021swsh-1: sin reverse, sin precio
    assert eur(v(normal=True, holo=True, reverse=True), 1, 2) == {("normal", "EUR"): 100, ("reverse", "EUR"): 200}   # sv10.5b-001: holo sin EUR
    assert eur(v(holo=True, reverse=True), 3.5, 0) == {("holo", "EUR"): 350}                               # holo = trend; reverse a 0: sin dato
    assert eur(v(normal=True), 1, 2) == {("normal", "EUR"): 100} and eur({}, 1, 2) == {}                    # sin reverse: nunca trend-holo
    assert pk._precios(dict(ES["swsh3-136"], pricing=dict(cardmarket=dict(trend=0)))) == {}                # 0: sin precio, nunca 0 €
    assert pk._precios(dict(pricing=dict(cardmarket=dict(unit="USD", trend=1)))) == {}                    # unidad rara: fuera
    assert pk._precios(dict(pricing=dict(cardmarket=dict(trend=-1, **{"trend-holo": "1"})))) == {} and pk._precios({}) == {}


@pytest.fixture
def cl(tmp_path, red, monkeypatch):
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,pokemon")
    preparar(tmp_path / "f.db")
    with TestClient(crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t", clientes={"pokemon": red.cli}), base_url="http://testserver") as c:
        c.tmp, c.red = tmp_path, red; yield c


def test_apagado_por_defecto(monkeypatch):
    monkeypatch.delenv("FORTUNA_JUEGOS", raising=False); assert "pokemon" not in juegos.activos()
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,pokemon"); assert "pokemon" in juegos.activos()


def test_alta_precios_eur_usd_sin_sumar_e_imagenes(cl, monkeypatch):
    antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    j = {x["clave"]: x for x in cl.get("/api/juegos").json()["juegos"]}
    assert j["pokemon"]["moneda"] == "EUR" and j["pokemon"]["imagenes"] is True and j["pokemon"]["acabados"] == ["normal", "holo", "reverse"]
    assert "https://assets.tcgdex.net;" in cl.get("/api/juegos").headers["content-security-policy"]
    assert cl.get("/api/cartas/buscar", params={"q": "pika", "juego": "pokemon"}).json()["nombres"] == ["Pikachu"]
    imp = cl.get("/api/cartas/impresiones", params={"nombre": "Pikachu", "juego": "pokemon"}).json()["impresiones"]
    assert any(x["img"] and x["img"].startswith("https://assets.tcgdex.net/") for x in imp)   # miniatura en el selector
    monkeypatch.setenv("FORTUNA_IMAGENES", "0")
    assert all(x["img"] is None for x in cl.get("/api/cartas/impresiones", params={"nombre": "Pikachu", "juego": "pokemon"}).json()["impresiones"])
    monkeypatch.delenv("FORTUNA_IMAGENES")
    k = post(cl, "/api/colecciones", {"nombre": "Poké", "juego": "pokemon"}).json()["id"]
    for i, a, q in (("pk:swsh3-136", "normal", 2), ("pk:swsh3-136", "reverse", 1), ("pk:sv01-050", "holo", 1)):
        assert i in {x["impresion_id"] for x in imp}
        assert post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": i, "cantidad": q, "acabado": a, "modo": "sumar"}).status_code == 200
    assert post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": "pk:swsh3-136", "cantidad": 1, "acabado": "foil"}).status_code == 422
    n = len(cl.red.pedidas)
    r = post(cl, "/api/precios/actualizar", {"juego": "pokemon"}).json()
    assert r["pedidas"] == 2 and r["pendientes"] == 0 and r["precios"]["fuente"] == "tcgdex" and len(cl.red.pedidas) - n == 2   # 1 por carta
    c = db.conectar(cl.tmp / "f.db")
    assert c.execute("SELECT clave FROM impresion WHERE gathers_id='pk:swsh3-136'").fetchone()[0].startswith("Pikachu #")
    z = cl.get("/api/cartas/ampliada", params={"impresion_id": "pk:swsh3-136"}).json()                  # ficha completa: el set una vez, con su nombre una vez, con su nombre si lo hay
    et = [e for e, _ in z["campos"]]
    assert "Set" not in et and len(et) == len(set(et)) and z["set"] == "SWSH3" and z["set_nombre"] == "Oscuridad Incandescente"
    kk = cl.get("/api/colecciones", params={"juego": "pokemon"}).json()
    assert kk["total"] == dict(copias=4, valor=2 * 25 + 110, sin_precio=1)               # reverse = trend-holo; sv01 no es holo: su trend no vale
    assert {x["moneda"] for x in kk["totales"]} == {"EUR"} and len(kk["totales"]) == 1  # Magic y Pokémon en EUR: una cifra por moneda
    monkeypatch.setenv("FORTUNA_MONEDA", "USD")
    kk = cl.get("/api/colecciones", params={"juego": "pokemon"}).json()
    assert kk["total"] == dict(copias=4, valor=2 * 40 + 90, sin_precio=1) and kk["precios"]["moneda"] == "USD"   # nunca EUR + USD
    assert IMG + "/low.webp" in {x["img"] for x in cl.get("/api/copias", params={"juego": "pokemon"}).json()["filas"]}
    assert post(cl, "/api/precios/actualizar", {"juego": "pokemon"}).json()["pedidas"] == 0                       # menos de 24 h
    cl.red.caido = True
    r = post(cl, "/api/precios/actualizar", {"juego": "pokemon", "forzar": True}).json()
    assert "TCGdex no disponible" in r["aviso"] and c.execute("SELECT COUNT(*) FROM precio WHERE fuente='tcgdex'").fetchone()[0] == 5
    monkeypatch.setenv("FORTUNA_IMAGENES_POKEMON", "0")
    assert all(x["img"] is None for x in cl.get("/api/copias", params={"juego": "pokemon"}).json()["filas"])
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes                                                     # Magic no cambia


def test_precios_por_tandas(cl, monkeypatch):
    monkeypatch.setattr(pk, "MAX_POR_VEZ", 1)
    k = post(cl, "/api/colecciones", {"nombre": "P", "juego": "pokemon"}).json()["id"]
    cl.get("/api/cartas/impresiones", params={"nombre": "Pikachu", "juego": "pokemon"})
    for i in ("pk:swsh3-136", "pk:sv01-050"): post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": i, "cantidad": 1})
    r = post(cl, "/api/precios/actualizar", {"juego": "pokemon"}).json(); assert (r["pedidas"], r["pendientes"]) == (1, 1) and r["aviso"]
    r = post(cl, "/api/precios/actualizar", {"juego": "pokemon"}).json(); assert (r["pedidas"], r["pendientes"]) == (1, 0)   # la que faltaba


CSV = "ext_id,cantidad,acabado\nswsh3-136,2,\nswsh3-136,1,reverse\nbase1-4,1,holo\n"


def test_pasar_pokemon_todo_o_nada_y_revertir(cl, monkeypatch):
    c = db.conectar(cl.tmp / "f.db"); antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    with pytest.raises(ps.PasarError, match="1 cartas que no están.*xx1-1"): pk.pasar(c, CSV + "xx1-1,1,\n", cliente=cl.red.cli)
    assert c.execute("SELECT COUNT(*) FROM coleccion WHERE juego='pokemon'").fetchone()[0] == 0
    with pytest.raises(ps.PasarError, match="línea 2: acabado"): pk.pasar(c, "ext_id,cantidad,acabado\nswsh3-136,1,foil\n", cliente=cl.red.cli)
    with pytest.raises(ps.PasarError, match="cabecera"): pk.pasar(c, "id,cantidad\n", cliente=cl.red.cli)
    s = pk.pasar(c, CSV, simular=True, cliente=cl.red.cli); assert (s["filas"], s["copias"], s["lotes"], s["sin_emparejar"]) == (3, 4, 3, [])
    csv = cl.tmp / "poke.csv"; csv.write_text(CSV, encoding="utf-8")
    monkeypatch.setattr(pk, "Cliente", lambda: cl.red.cli)
    assert cli.pasar_a_propia(["--juego", "pokemon", "--csv", str(csv)], cl.tmp / "f.db") == 0
    k = c.execute("SELECT id FROM coleccion WHERE juego='pokemon' AND nombre='Pokémon'").fetchone()[0]
    assert dict(c.execute("SELECT impresion_id || '/' || acabado, cantidad FROM copia WHERE coleccion_id=?", (k,)).fetchall()) == {
        "pk:swsh3-136/normal": 2, "pk:swsh3-136/reverse": 1, "pk:base1-4/holo": 1}
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes
    assert cli.pasar_a_propia(["--juego", "pokemon", "--csv", str(csv)], cl.tmp / "f.db") == 1       # ya pasado
    assert pk.revertir(c) == dict(coleccion=k, copias_borradas=4) and not c.execute("SELECT 1 FROM coleccion WHERE id=?", (k,)).fetchone()
    cl.red.caido = True
    with pytest.raises(ps.PasarError, match="TCGdex no disponible"): pk.pasar(db.conectar(cl.tmp / "otra.db"), CSV, cliente=cl.red.cli)
