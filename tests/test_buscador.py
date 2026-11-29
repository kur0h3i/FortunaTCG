"""Buscador de cartas (/api/cartas/*): caché local sin tildes, Scryfall falso con MockTransport (autocomplete, named, search),
límite de 2/s, 429 con Retry-After, sin red, host ajeno rechazado, caras dobles y búsqueda de copias sin tildes."""
import json, uuid
import httpx, pytest
from fastapi.testclient import TestClient
from fortuna import buscador as bs, coleccion as col, db, scryfall as sf
from fortuna.main import crear_app

NS = uuid.UUID("87654321-4321-8765-4321-876543218765")
def sid(s, n): return str(uuid.uuid5(NS, f"{s}:{n}"))


def carta(nombre, s, n, **extra):
    return dict(object="card", id=sid(s, n), name=nombre, set=s, collector_number=n, type_line="Artifact", cmc=1, **extra)


class SfFalso:
    """Scryfall falso: guarda cada petición; prints_search_uri y next_page se pueden cambiar para probar hosts ajenos."""
    def __init__(self):
        self.peticiones, self.respuesta, self.host_prints = [], None, "https://api.scryfall.com"
        self.nombres = ["Zndrsplt, Eye of Wisdom", "Zndrsplt's Judgment"]
        self.prints = {"Sol Ring": [carta("Sol Ring", s, n) for s, n in (("lea", "270"), ("c21", "263"), ("cmm", "410"), ("ltc", "284"), ("pip", "232"))],
                       "Delver of Secrets // Insectile Aberration": [carta("Delver of Secrets // Insectile Aberration", "isd", "51")]}

    def transporte(self): return httpx.MockTransport(self._h)

    def _h(self, req: httpx.Request):
        self.peticiones.append(str(req.url))
        if self.respuesta: return self.respuesta
        p, q = req.url.path, req.url.params
        if p == "/cards/autocomplete":
            return httpx.Response(200, json=dict(object="catalog", data=[x for x in self.nombres if q["q"].lower() in x.lower()]))
        if p == "/cards/named":
            if q["exact"] not in self.prints: return httpx.Response(404, json=dict(object="error", code="not_found"))
            return httpx.Response(200, json=dict(carta(q["exact"], "x", "1"), prints_search_uri=f"{self.host_prints}/cards/search?q=!%22{q['exact']}%22&unique=prints"))
        if p == "/cards/search":
            todas = self.prints[q["q"].strip('!"')]; pag = int(q.get("page", 1))
            trozo = todas[(pag - 1) * 2: pag * 2]; mas = pag * 2 < len(todas)   # 2 por página: Sol Ring tiene 3 páginas
            return httpx.Response(200, json=dict(object="list", data=trozo, has_more=mas,
                                                 **({"next_page": f"https://api.scryfall.com/cards/search?q={q['q']}&unique=prints&page={pag + 1}"} if mas else {})))
        return httpx.Response(404)


class Reloj:
    def __init__(self): self.t, self.esperas = 1000.0, []
    def __call__(self): return self.t
    def dormir(self, s): self.esperas.append(round(s, 2)); self.t += s


@pytest.fixture
def falso(): return SfFalso()


@pytest.fixture
def reloj(): return Reloj()


@pytest.fixture
def cliente(falso, reloj): return sf.Scryfall(transport=falso.transporte(), dormir=reloj.dormir, reloj=reloj)


@pytest.fixture
def c(tmp_path):
    c = db.conectar(tmp_path / "f.db")
    with c:
        c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (sid("zzz", "1"), "zzz", "1", json.dumps({"name": "Lim-Dûl's Vault"}), db.ahora()))
    return c


def test_local_sin_tildes_y_caras_dobles_sin_pedir_nada_si_hay_5(c, cliente, falso):
    assert bs.buscar(c, cliente, "lim-dul")["nombres"][0] == "Lim-Dûl's Vault"
    assert bs.buscar(c, cliente, "LIM-DÛL")["nombres"][0] == "Lim-Dûl's Vault"
    r = bs.buscar(c, cliente, "overture")   # la cara trasera encuentra la carta y se devuelve el nombre completo
    assert "Jidoor, Aristocratic Capital // Overture" in r["nombres"]
    falso.peticiones.clear()
    r = bs.buscar(c, cliente, "the")
    assert len(r["nombres"]) == 20 and r["fuente"] == "local" and not r["sin_red"] and falso.peticiones == []
    assert r["nombres"][0].casefold().startswith("the") or any(x.casefold().startswith("the") for x in r["nombres"][0].split(" // "))


def test_pocos_en_local_completa_con_autocomplete(c, cliente, falso):
    r = bs.buscar(c, cliente, "zndr")
    assert r == dict(nombres=["Zndrsplt, Eye of Wisdom", "Zndrsplt's Judgment"], fuente="local+scryfall", sin_red=False)
    bs.buscar(c, cliente, "zndr")
    assert len(falso.peticiones) == 1   # caché en memoria de 24 h


def test_sin_red_busca_solo_en_lo_guardado(c, reloj):
    def caida(req): raise httpx.ConnectError("sin red")
    cl = sf.Scryfall(transport=httpx.MockTransport(caida), dormir=reloj.dormir, reloj=reloj)
    assert bs.buscar(c, cl, "lim-d") == dict(nombres=["Lim-Dûl's Vault"], fuente="local", sin_red=True)
    r = bs.impresiones(c, cl, "Lim-Dûl's Vault")
    assert r["sin_red"] and [(x["set"], x["numero"], x["scryfall_id"]) for x in r["impresiones"]] == [("ZZZ", "1", sid("zzz", "1"))]


def test_429_con_retry_after_pausa_sin_salir_a_la_red(c, cliente, falso, reloj):
    falso.respuesta = httpx.Response(429, headers={"Retry-After": "45"})
    assert bs.buscar(c, cliente, "zndr")["sin_red"]
    falso.respuesta = None; n = len(falso.peticiones)
    reloj.t += 44; assert bs.buscar(c, cliente, "zndr")["sin_red"] and len(falso.peticiones) == n
    reloj.t += 2; assert not bs.buscar(c, cliente, "zndr")["sin_red"] and len(falso.peticiones) == n + 1


def test_limite_de_2_por_segundo(cliente, reloj):
    for q in ("a", "b", "c"): cliente.autocompletar(q)
    assert reloj.esperas == [sf.INTERVALO, sf.INTERVALO]


def test_impresiones_guarda_en_cache_y_como_mucho_2_paginas(c, cliente, falso):
    r = bs.impresiones(c, cliente, "Sol Ring")
    assert not r["sin_red"] and len(r["impresiones"]) == 4   # 5 impresiones en 3 páginas: se leen 2
    assert sum("/cards/search" in p for p in falso.peticiones) == 2
    assert {x["scryfall_id"] for x in r["impresiones"]} == {sid(s, n) for s, n in (("lea", "270"), ("c21", "263"), ("cmm", "410"), ("ltc", "284"))}
    k = col.crear(c, "C")["id"]; x = r["impresiones"][0]
    assert col.poner(c, k, scryfall_id=x["scryfall_id"], cantidad=1)["nombre"] == "Sol Ring"   # se puede dar de alta lo encontrado
    n = len(falso.peticiones); bs.impresiones(c, cliente, "Sol Ring"); assert len(falso.peticiones) == n
    assert bs.impresiones(c, cliente, "No Existe") == dict(impresiones=[], sin_red=False)


def test_doble_cara_por_nombre_completo_o_por_una_cara(c, cliente):
    r = bs.impresiones(c, cliente, "Delver of Secrets // Insectile Aberration")
    assert [x["nombre"] for x in r["impresiones"]] == ["Delver of Secrets // Insectile Aberration"]
    assert bs.impresiones(c, cliente, "insectile aberration")["impresiones"] == r["impresiones"]   # sin red nueva: ya está en la caché


def test_host_ajeno_en_prints_search_uri_no_se_sigue(c, cliente, falso):
    falso.host_prints = "https://malo.example"
    r = bs.impresiones(c, cliente, "Sol Ring")
    assert r == dict(impresiones=[], sin_red=True) and not any("malo.example" in p for p in falso.peticiones)
    with pytest.raises(sf.ScryfallNoDisponible): cliente._get("http://api.scryfall.com/cards/named")


def test_semilla_sin_scryfall_id_real_da_impresion_id(c, cliente):
    r = bs.impresiones(c, cliente, "Jidoor, Aristocratic Capital // Overture")["impresiones"]
    assert r and r[0]["scryfall_id"] is None and r[0]["impresion_id"].startswith("csv:")


def test_busqueda_de_copias_sin_tildes(c):
    k = col.crear(c, "C")["id"]; col.poner(c, k, scryfall_id=sid("zzz", "1"), cantidad=2)
    for q in ("lim-dul", "LIM-DÛL", "dûl's"): assert col.copias(c, q=q)["total"] == 1, q
    assert col.copias(c, q="100%")["total"] == 0


def test_rutas(tmp_path, falso, reloj):
    app = crear_app(tmp_path / "f.db", scryfall=sf.Scryfall(transport=falso.transporte(), dormir=reloj.dormir, reloj=reloj), dir_trabajos=tmp_path / "t")
    with TestClient(app, base_url="http://testserver") as cl:
        for malo in ({"q": "a"}, {"q": " a "}, {"q": "x" * 101}, {}):
            assert cl.get("/api/cartas/buscar", params=malo).status_code == 422, malo
        assert cl.get("/api/cartas/buscar", params={"q": "zndr"}).json()["fuente"] == "local+scryfall"
        for malo in ({"nombre": ""}, {"nombre": "  "}, {"nombre": "x" * 201}, {}):
            assert cl.get("/api/cartas/impresiones", params=malo).status_code == 422, malo
        r = cl.get("/api/cartas/impresiones", params={"nombre": "Sol Ring"}).json()
        assert len(r["impresiones"]) == 4 and set(r["impresiones"][0]) == {"scryfall_id", "set", "numero", "nombre", "impresion_id", "img"}
        assert cl.get("/api/copias", params={"q": "lim-dûl"}).status_code == 200


@pytest.mark.red
def test_red_named_exact_acepta_dos_caras():
    """[P] del plan: /cards/named?exact= con «A // B». Solo con -m red."""
    r = sf.Scryfall().impresiones("Delver of Secrets // Insectile Aberration")
    assert r and all(x["name"] == "Delver of Secrets // Insectile Aberration" for x in r)
