import pytest
from fastapi.testclient import TestClient
from fortuna import db, indice, mtgjson as mj
from fortuna.main import crear_app
from tests.mtgjson_falso import Falso, LISTA, E_, mazo
from tests.test_api import SfFalso, post


class Reloj:
    def __init__(self): self.t = 100.0; self.dormidas = []
    def __call__(self): return self.t
    def dormir(self, s): self.dormidas.append(s); self.t += s


@pytest.fixture
def ctx(tmp_path):
    f = Falso(); c = db.conectar(tmp_path / "f.db"); cli = mj.Mtgjson(transport=f.transporte()); mj.actualizar_lista(c, cli)
    r = Reloj(); tiempos = []
    class Medido:   # anota cuándo se pide cada mazo (reloj simulado)
        def mazo(self, fn): tiempos.append(r()); return cli.mazo(fn)
    ix = indice.Indexador(tmp_path / "f.db", lambda: Medido(), dormir=r.dormir, reloj=r)
    ix.f, ix.c, ix.r, ix.tiempos, ix.cli = f, c, r, tiempos, cli
    return ix


def correr(ix, alcance, **kw):
    ix.iniciar(alcance, indice.pendientes(ix.c, alcance, **kw)); ix.esperar(); return ix.estado()


def test_busqueda_por_comandante_set_nombre_y_carta(ctx):
    ix = ctx; c = ix.c
    assert [x["nombre"] for x in indice.buscar(c, "buckle up")["filas"]] == ["Buckle Up"]      # por nombre, sin indexar
    b = indice.buscar(c, "kotori"); assert b["total"] == 0 and b["sin_indexar"] == 8
    e = correr(ix, "commander"); assert (e["estado"], e["hecho"], e["total"]) == ("hecho", 3, 3)
    b = indice.buscar(c, "kotori"); assert [(x["file_name"], x["coincide"], x["indexado"]) for x in b["filas"]] == [("BuckleUp_NEC", "comandante", True)]
    assert [x["file_name"] for x in indice.buscar(c, "firkraag")["filas"]] == ["DraconicDissent_CLB"]
    assert [x["file_name"] for x in indice.buscar(c, "GISA")["filas"]] == ["GraveDanger_SCD"]        # sin distinguir mayúsculas
    assert {x["file_name"] for x in indice.buscar(c, "sol ring")["filas"]} == {"DraconicDissent_CLB", "GraveDanger_SCD", "BuckleUp_NEC"}
    assert indice.buscar(c, "sol ring")["filas"][0]["coincide"] == "carta"
    # Final Fantasy por set: Cloud y Sefirot/Sephiroth (60 cartas, sin comandante) por nombre y por carta destacada
    e = correr(ix, "set", code="fin"); assert e["hecho"] == 2
    assert {x["file_name"] for x in indice.buscar(c, "", set_="fin")["filas"]} == {"RedWhite_FIN", "BlueBlack_FIN"}
    assert [(x["file_name"], x["coincide"]) for x in indice.buscar(c, "red-white")["filas"]] == [("RedWhite_FIN", "nombre")]
    assert [(x["file_name"], x["coincide"]) for x in indice.buscar(c, "cloud")["filas"]] == [("RedWhite_FIN", "carta")]
    assert [x["file_name"] for x in indice.buscar(c, "sephiroth")["filas"]] == ["BlueBlack_FIN"]
    # el mismo nombre en dos tipos se distingue por file_name
    assert {x["file_name"]: x["tipo"] for x in indice.buscar(c, "grave danger")["filas"]} == {"GraveDanger_SCD": "Commander Deck", "GraveDanger_TOR": "Theme Deck"}
    assert indice.buscar(c, "", tipo="Theme Deck")["total"] == 2
    assert indice.buscar(c, "", excluidos=mj.TIPOS_NO_JUGABLES)["total"] == 7 and indice.buscar(c, "")["total"] == 8
    assert {t["tipo"]: t["n"] for t in indice.buscar(c)["tipos"]} == {"Commander Deck": 3, "Theme Deck": 2, "Starter Kit": 2, "Jumpstart": 1}
    assert indice.buscar(c, "", indexado=False)["total"] == 3 and len(indice.buscar(c, "", limite=2, desde=7)["filas"]) == 1


def test_solo_se_piden_los_que_faltan_y_mazo_siempre_descarga(ctx):
    ix = ctx; correr(ix, "commander"); n = len(ix.f.peticiones)
    assert indice.pendientes(ix.c, "commander") == [] and indice.pendientes(ix.c, "set", code="CLB") == []
    correr(ix, "mazo", file_name="DraconicDissent_CLB")
    assert len(ix.f.peticiones) == n + 1


def test_ritmo_una_descarga_por_segundo_con_reloj_inyectado(ctx):
    ix = ctx; ix.r.t = 100.0; correr(ix, "set", code="fin"); correr(ix, "commander")
    assert len(ix.tiempos) == 5
    assert all(b - a >= 1.0 for a, b in zip(ix.tiempos, ix.tiempos[1:]))


def test_429_con_backoff_y_luego_ok(ctx):
    ix = ctx; ix.f.fallos_mazo["GraveDanger_SCD"] = 2
    e = correr(ix, "mazo", file_name="GraveDanger_SCD")
    assert e["estado"] == "hecho" and e["hecho"] == 1 and ix.r.dormidas[-2:] == [1, 2] and len(ix.tiempos) == 3


def test_fallo_a_mitad_conserva_lo_indexado_y_se_reanuda(ctx):
    ix = ctx; ix.f.fallos_mazo["GraveDanger_SCD"] = 99     # 429 permanente: agota los 4 reintentos
    e = correr(ix, "commander")
    assert e["estado"] == "hecho" and e["hecho"] == 2 and len(e["errores"]) == 1 and "429" in e["errores"][0]     # un solo error: no aborta
    assert {r[0] for r in ix.c.execute("SELECT file_name FROM precon_detalle")} == {"DraconicDissent_CLB", "BuckleUp_NEC"}
    ix.f.fallos_mazo.clear(); assert indice.pendientes(ix.c, "commander") == ["GraveDanger_SCD"]
    assert correr(ix, "commander")["hecho"] == 1 and ix.c.execute("SELECT COUNT(*) FROM precon_detalle").fetchone()[0] == 3


def test_cinco_errores_seguidos_abortan(tmp_path):
    f = Falso(lista=[E_("X", f"Malo{i}_XXX", f"Malo {i}", "Commander Deck", f"2020-01-0{i}") for i in range(1, 9)], mazos={})
    c = db.conectar(tmp_path / "f.db"); cli = mj.Mtgjson(transport=f.transporte()); mj.actualizar_lista(c, cli)
    r = Reloj(); ix = indice.Indexador(tmp_path / "f.db", lambda: cli, dormir=r.dormir, reloj=r)
    ix.iniciar("commander", indice.pendientes(c, "commander")); ix.esperar(); e = ix.estado()
    assert e["estado"] == "abortado" and e["errores_seguidos"] == 5 and "5 errores seguidos" in e["error"] and len(f.peticiones) == 1 + 5


def test_cancelar_conserva_lo_hecho(ctx):
    ix = ctx; cli = ix._cliente()
    class Cancela:
        def mazo(self, fn): m = cli.mazo(fn); ix.cancelar(); return m
    ix._cliente = lambda: Cancela()
    e = correr(ix, "commander")
    assert e["estado"] == "cancelado" and e["hecho"] == 1 and ix.c.execute("SELECT COUNT(*) FROM precon_detalle").fetchone()[0] == 1


def test_conteos_incoherentes_no_se_indexan(ctx):
    ix = ctx; ix.f.mazos["GraveDanger_SCD"] = mazo("scd", ["Gisa and Geralf"], 99)        # Commander con 99 (tolerancia 0)
    with pytest.raises(mj.MtgjsonError, match="Commander Deck suma 99"): indice.indexar_uno(ix.c, ix.cli, "GraveDanger_SCD")
    ix.f.mazos["GraveDanger_SCD"] = mazo("scd", ["Gisa and Geralf"], 100)
    assert indice.indexar_uno(ix.c, ix.cli, "GraveDanger_SCD")["total"] == 100
    ix.f.mazos["RedWhite_FIN"] = mazo("fin", [], 60, extra=[("Sol Ring", 300)])           # copias absurdas (>250)
    with pytest.raises(mj.MtgjsonError): indice.indexar_uno(ix.c, ix.cli, "RedWhite_FIN")
    assert ix.c.execute("SELECT COUNT(*) FROM precon_detalle").fetchone()[0] == 1


def test_precon_fuera_de_la_lista_no_se_descarga(ctx):
    with pytest.raises(mj.MtgjsonError): indice.indexar_uno(ctx.c, ctx.cli, "NoEsta_XXX")


# ---- API ----

@pytest.fixture
def cl(tmp_path):
    f = Falso(); r = Reloj(); cli = mj.Mtgjson(transport=f.transporte())
    ix = indice.Indexador(tmp_path / "f.db", lambda: cli, dormir=r.dormir, reloj=r)
    app = crear_app(tmp_path / "f.db", scryfall=SfFalso(), dir_trabajos=tmp_path / "t", mtgjson=cli, indexador=ix)
    with TestClient(app, base_url="http://testserver") as c:
        c.f, c.ix = f, ix; yield c


def test_api_flujo_completo(cl):
    assert cl.get("/api/precons").json() == dict(total=0, filas=[], sin_indexar=0, tipos=[], sets=[], lista=dict(n=0, descargada=None, dias=None, caducada=True))
    post(cl, "/api/precons/lista/actualizar")
    assert cl.get("/api/precons?q=firkraag").json()["total"] == 0
    r = post(cl, "/api/precons/indice", {"alcance": "commander"}); assert r.status_code == 202 and r.json()["total"] == 3
    cl.ix.esperar()
    e = cl.get("/api/precons/indice").json()
    assert e["estado"] == "hecho" and (e["indexados"], e["catalogo"], e["commander_indexados"], e["commander_total"]) == (3, 8, 3, 3)
    b = cl.get("/api/precons?q=firkraag&tipo=Commander%20Deck&limite=5").json()
    assert [x["nombre"] for x in b["filas"]] == ["Draconic Dissent"] and b["filas"][0]["comandantes"] == ["Firkraag, Cunning Instigator"]
    assert post(cl, "/api/precons/indice", {"alcance": "commander"}).json()["nada_que_indexar"] is True
    assert post(cl, "/api/precons/indice/cancelar").json() == {"cancelando": False}


@pytest.mark.parametrize("cuerpo,codigo", [({"alcance": "mazo"}, 422), ({"alcance": "set"}, 422), ({"alcance": "todo"}, 422),
                                           ({"alcance": "mazo", "file_name": "../x"}, 422), ({"alcance": "mazo", "file_name": "NoEsta_XXX"}, 404),
                                           ({"alcance": "set", "code": "a b"}, 422), ({"alcance": "commander", "extra": 1}, 422)])
def test_api_indice_valida_la_entrada(cl, cuerpo, codigo):
    post(cl, "/api/precons/lista/actualizar")
    assert post(cl, "/api/precons/indice", cuerpo).status_code == codigo and cl.f.peticiones.count("https://mtgjson.com/api/v5/DeckList.json") == 1
    assert not any("/decks/" in p for p in cl.f.peticiones)


def test_api_busca_con_parametros_invalidos(cl):
    assert cl.get("/api/precons?q=" + "x" * 101).status_code == 422 and cl.get("/api/precons?limite=0").status_code == 422


def test_api_indice_ocupado_409(cl):
    post(cl, "/api/precons/lista/actualizar")
    import threading
    libre = threading.Event(); real = cl.ix._cliente
    class Lento:
        def mazo(self, fn): libre.wait(5); return real().mazo(fn)
    cl.ix._cliente = lambda: Lento()
    assert post(cl, "/api/precons/indice", {"alcance": "set", "code": "SCD"}).status_code == 202
    assert post(cl, "/api/precons/indice", {"alcance": "set", "code": "CLB"}).status_code == 409
    assert post(cl, "/api/precons/indice/cancelar").json() == {"cancelando": True}
    libre.set(); cl.ix.esperar(); assert cl.ix.estado()["hecho"] == 1
