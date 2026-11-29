import json
import httpx, pytest
from fastapi.testclient import TestClient
from fortuna import db, mtgjson as mj
from fortuna.main import crear_app
from tests.mtgjson_falso import Falso, LISTA, carta, mazo
from tests.test_api import J, SfFalso, post


def cli(f): return mj.Mtgjson(transport=f.transporte())


@pytest.fixture
def con(tmp_path): return db.conectar(tmp_path / "f.db")


def test_descarga_valida_y_guarda_la_lista(con):
    f = Falso(); r = mj.actualizar_lista(con, cli(f))
    assert r["n"] == 8 and r["cambios"] and not r["caducada"] and r["dias"] == 0
    fila = con.execute("SELECT * FROM precon WHERE file_name='DraconicDissent_CLB'").fetchone()
    assert (fila["code"], fila["nombre"], fila["tipo"], fila["lanzamiento"]) == ("CLB", "Draconic Dissent", "Commander Deck", "2022-06-10")
    assert f.peticiones == ["https://mtgjson.com/api/v5/DeckList.json"]
    assert f.cabeceras[0]["user-agent"].startswith("Fortuna/") and f.cabeceras[0]["accept"] == "application/json"


def test_lista_envuelta_en_data(con):
    assert mj.actualizar_lista(con, cli(Falso(envuelta=True)))["n"] == 8


def test_etag_304_solo_renueva_la_fecha_y_conserva_el_detalle(con):
    f = Falso(); mj.actualizar_lista(con, cli(f))
    con.execute("INSERT INTO precon_detalle VALUES ('GraveDanger_SCD','[]','[]','',1,'x')"); con.commit()
    con.execute("UPDATE mtgjson_meta SET valor='2020-01-01T00:00:00+00:00' WHERE clave='decklist_en'"); con.commit()
    assert mj.estado_lista(con)["caducada"]
    r = mj.actualizar_lista(con, cli(f))
    assert not r["cambios"] and not r["caducada"] and f.cabeceras[-1]["if-none-match"] == '"v1"'
    assert con.execute("SELECT COUNT(*) FROM precon_detalle").fetchone()[0] == 1   # la cascada no se disparó


def test_actualizar_con_cambios_conserva_lo_indexado_y_retira_lo_borrado(con):
    f = Falso(); mj.actualizar_lista(con, cli(f))
    con.execute("INSERT INTO precon_detalle VALUES ('GraveDanger_SCD','[]','[]','',1,'x'),('Jumpstart1_J22','[]','[]','',1,'x')"); con.commit()
    f.lista = [x for x in LISTA if x["fileName"] != "Jumpstart1_J22"]; f.etag = '"v2"'
    r = mj.actualizar_lista(con, cli(f))
    assert r["cambios"] and r["n"] == 7
    assert [x[0] for x in con.execute("SELECT file_name FROM precon_detalle")] == ["GraveDanger_SCD"]


@pytest.mark.parametrize("cuerpo", [b"{no es json", b'{"a": 1}', b"[]", json.dumps([{"code": "X"}]).encode(),
                                    json.dumps([dict(LISTA[0], fileName="../../etc/passwd")]).encode(),
                                    json.dumps([dict(LISTA[0], type="x" * 61)]).encode()])
def test_lista_invalida_se_rechaza_y_conserva_la_cache(con, cuerpo):
    f = Falso(); mj.actualizar_lista(con, cli(f))
    f.cuerpo_lista = cuerpo; f.etag = '"v2"'
    with pytest.raises(mj.MtgjsonError): mj.actualizar_lista(con, cli(f))
    assert mj.estado_lista(con)["n"] == 8 and con.execute("SELECT valor FROM mtgjson_meta WHERE clave='decklist_etag'").fetchone()[0] == '"v1"'


def test_respuesta_gigante_se_corta_por_el_tope(con, monkeypatch):
    monkeypatch.setattr(mj, "TOPE_LISTA", 500)
    f = Falso()
    with pytest.raises(mj.MtgjsonError, match="tope"): mj.actualizar_lista(con, cli(f))     # ~900 bytes reales > 500
    assert con.execute("SELECT COUNT(*) FROM precon").fetchone()[0] == 0
    # sin Content-Length (troceado) también se corta, a mitad de descarga
    class Grande(httpx.SyncByteStream):
        def __iter__(self): return iter([b"[" + b" " * 400] * 10)
    c = mj.Mtgjson(transport=httpx.MockTransport(lambda r: httpx.Response(200, stream=Grande())))
    with pytest.raises(mj.MtgjsonError, match="tope"): c.lista()


def test_content_length_enorme_ni_se_lee(con):
    c = mj.Mtgjson(transport=httpx.MockTransport(lambda r: httpx.Response(200, headers={"content-length": "99999999"}, content=b"[]")))
    with pytest.raises(mj.MtgjsonError, match="tope"): c.lista()


def test_error_500_y_red_conservan_la_cache(con):
    f = Falso(); mj.actualizar_lista(con, cli(f))
    for estropear in (lambda: setattr(f, "error", 500), lambda: (setattr(f, "error", None), setattr(f, "caido", True))):
        estropear(); f.etag = '"v2"'
        with pytest.raises(mj.MtgjsonError): mj.actualizar_lista(con, cli(f))
        assert mj.estado_lista(con)["n"] == 8


def test_redireccion_no_se_sigue(con):
    c = mj.Mtgjson(transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "http://evil.test/x"})))
    with pytest.raises(mj.MtgjsonError, match="302"): c.lista()


@pytest.mark.parametrize("fn", ["../../etc/passwd", "a/b", "a.b", "", "x" * 101, "a b", "a\nb", "DraconicDissent_CLB/../x"])
def test_file_name_malo_no_llega_a_la_red(fn):
    f = Falso()
    with pytest.raises(mj.MtgjsonError, match="file_name"): cli(f).mazo(fn)
    assert f.peticiones == []


def test_mazo_proyeccion_y_url_construida():
    f = Falso(); m = cli(f).mazo("DraconicDissent_CLB")
    assert f.peticiones == ["https://mtgjson.com/api/v5/decks/DraconicDissent_CLB.json"]
    assert m["comandantes"] == ["Firkraag, Cunning Instigator"] and m["total"] == 100
    assert {c["z"] for c in m["cartas"]} == {"commander", "main"}
    f.mazos["Side_CLB"] = mazo("clb", ["X"], 60, side=["Banquillo CLB"])
    z = {c["z"] for c in cli(f).mazo("Side_CLB")["cartas"]}; assert z == {"commander", "main", "side"}   # tokens fuera
    c0 = m["cartas"][0]; assert set(c0) == {"z", "uuid", "sid", "set", "num", "nombre", "n", "foil", "etched", "fin"} and c0["set"] == "clb"
    assert not any(c["nombre"] == "Dragon" for c in m["cartas"])
    assert sum(c["foil"] for c in m["cartas"]) == 3 and not any(c["etched"] for c in m["cartas"])   # 3 foil (isFoil o finishes ['foil']), 0 etched


def test_etched_y_fileName_no_ascii():
    f = Falso(); g = cli(f).mazo("GraveDanger_SCD")
    assert [c["nombre"] for c in g["cartas"] if c["etched"]] == ["Grabada Z"] and sum(c["foil"] for c in g["cartas"]) == 2   # 1 foil + 1 etched (cuenta como foil)
    assert g["comandantes"] == ["Gisa and Geralf"] and g["total"] == 100
    assert cli(f).mazo("ÉtudeRouge_UNI")["total"] == 60 and f.peticiones[-1].endswith("/decks/%C3%89tudeRouge_UNI.json")


@pytest.mark.parametrize("estropear", [
    lambda d: d["mainBoard"].append(carta("X", n=101)),                        # count > 100
    lambda d: d["mainBoard"].__setitem__(0, dict(d["mainBoard"][0], uuid="no-es-uuid")),
    lambda d: d["mainBoard"].__setitem__(0, dict(d["mainBoard"][0], finishes=["nonfoil", "foil", "etched", "x"])),
    lambda d: d["mainBoard"].__setitem__(0, dict(d["mainBoard"][0], name="n" * 301)),
    lambda d: d.update(mainBoard=[carta(f"C{i}") for i in range(401)]),        # > 400 líneas
    lambda d: d.update(mainBoard=[carta(f"C{i}", n=100) for i in range(3)]),   # 300 copias > 250
    lambda d: d.update(mainBoard=[], commander=[]),                            # 0 copias
    lambda d: d["mainBoard"].__setitem__(0, dict(d["mainBoard"][0], name="Carta\n1 Otra")),   # salto de línea: inyectaría líneas en la lista
])
def test_mazo_invalido_se_rechaza_entero(estropear):
    f = Falso(); m = mazo("clb", ["Firkraag, Cunning Instigator"], 100); estropear(m["data"]); f.mazos["Malo_CLB"] = m
    with pytest.raises(mj.MtgjsonError): cli(f).mazo("Malo_CLB")


def test_mazo_inexistente_y_json_roto():
    f = Falso()
    with pytest.raises(mj.MtgjsonError, match="404"): cli(f).mazo("NoExiste_XXX")
    c = mj.Mtgjson(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"<html>")))
    with pytest.raises(mj.MtgjsonError, match="mal formado"): c.mazo("A_B")


# ---- API ----

def app_con(tmp_path, f):
    app = crear_app(tmp_path / "f.db", scryfall=SfFalso(), dir_trabajos=tmp_path / "t", mtgjson=mj.Mtgjson(transport=f.transporte()))
    return TestClient(app, base_url="http://testserver")


def test_el_arranque_no_hace_ninguna_peticion(tmp_path):
    f = Falso()
    with app_con(tmp_path, f) as c:
        c.get("/api/mazos"); c.get("/api/estado")
        assert f.peticiones == []
    # y sin cliente inyectado ni siquiera se construye
    with TestClient(crear_app(tmp_path / "g.db", scryfall=SfFalso(), dir_trabajos=tmp_path / "t")) as c:
        assert c.app.state.mtgjson is None


def test_endpoint_actualizar_ok_error_y_auditoria(tmp_path):
    f = Falso()
    with app_con(tmp_path, f) as c:
        r = post(c, "/api/precons/lista/actualizar"); assert r.status_code == 200 and r.json()["n"] == 8
        f.error = 500; f.etag = '"v2"'
        r = post(c, "/api/precons/lista/actualizar")
        assert r.status_code == 502 and "500" in r.json()["error"] and r.json()["conservada"]["n"] == 8
        assert post(c, "/api/precons/lista/actualizar", {"x": 1}).status_code == 422
        assert c.post("/api/precons/lista/actualizar", content=b"{}", headers={"content-type": "text/plain"}).status_code == 415
        assert db.conectar(tmp_path / "f.db").execute("SELECT COUNT(*) FROM auditoria WHERE accion='precons_lista'").fetchone()[0] == 1


def test_M6_limite_global_de_una_peticion_por_segundo_con_reloj_inyectado(monkeypatch):
    t = [100.0]; dormidas = []
    def dormir(s): dormidas.append(round(s, 3)); t[0] += s
    monkeypatch.setattr(mj, "LIMITE", mj.Limitador(1.0, reloj=lambda: t[0], dormir=dormir))
    f = Falso(); a, b = mj.Mtgjson(transport=f.transporte()), mj.Mtgjson(transport=f.transporte())   # dos clientes: el límite es del proceso
    a.lista(); assert dormidas == []                    # la primera no espera
    b.mazo("BuckleUp_NEC"); assert dormidas == [1.0]    # ficha justo después: espera 1 s
    t[0] += 0.4; a.mazo("BuckleUp_NEC"); assert dormidas == [1.0, 0.6]
    t[0] += 5; b.lista(); assert dormidas == [1.0, 0.6]    # pasado el intervalo no espera
