"""Vista previa, confirmar, reanudar y deshacer contra un GatheRs simulado con las cuatro combinaciones de semántica
(la real es suma + resta). Ningún test puede escribir a una URL real: solo MockTransport."""
import json
import pytest
from fastapi.testclient import TestClient
from fortuna import db, inventario as inv
from fortuna.gathers import Gathers
from fortuna.gathers_escritura import Escritor
from fortuna.main import crear_app
from tests.gathers_falso import Falso as GFalso, MAGIC
from tests.mtgjson_falso import E_, Falso, carta, mazo
from tests.sf_precons import SfPrecons
from tests.test_api import post
import fortuna.mtgjson as mj

SEMANTICAS = [(True, True), (False, True), (True, False), (False, False)]


def registrar(gf, mf):
    """GatheRs conoce los uuid de MTGJSON (comparten uuid y scryfallId, paso 1)."""
    for m in mf.mazos.values():
        for z in ("commander", "mainBoard", "sideBoard"):
            for c in m["data"][z]:
                gf.cartas[c["uuid"]] = dict(id=c["uuid"], name=c["name"], setCode=c["setCode"], collectorNumber=c["number"], cardIdentifiers=dict(scryfallId=c["identifiers"]["scryfallId"]))


def montar(tmp_path, suma=True, resta=True, escritura=True, mf=None):
    mf = mf or Falso(); sf = SfPrecons(mf); gf = GFalso(escritura=True, suma=suma, resta=resta); registrar(gf, mf)
    g = Gathers("http://gathers.test", transport=gf.transporte()); e = Escritor("http://gathers.test", transport=gf.transporte(), dormir=lambda s: None)
    app = crear_app(tmp_path / "f.db", gathers=g, colecciones=MAGIC, scryfall=sf, dir_trabajos=tmp_path / "t", mtgjson=mj.Mtgjson(transport=mf.transporte()),
                    escritor=e if escritura else None, escritura=escritura)
    c = TestClient(app, base_url="http://testserver"); c.__enter__()
    c.gf, c.mf, c.sf, c.g, c.e, c.tmp = gf, mf, sf, g, e, tmp_path
    post(c, "/api/precons/lista/actualizar"); return c


@pytest.fixture(params=SEMANTICAS, ids=lambda p: f"suma={p[0]},resta={p[1]}")
def cl(request, tmp_path):
    c = montar(tmp_path, *request.param)
    yield c; c.__exit__(None, None, None)


@pytest.fixture
def real(tmp_path):
    c = montar(tmp_path); yield c; c.__exit__(None, None, None)


def bd(cl): return db.conectar(cl.tmp / "f.db")
def rows(cl): return {r["id"]: (r["quantity"], r["foilQuantity"]) for r in cl.gf.filas.get("col-precons", [])}
def prev(cl, fn="BuckleUp_NEC", **kw):
    return post(cl, f"/api/precons/{fn}/vista-previa", {"modo": "gathers_y_mazo", "formato": kw.pop("formato", "com"), **kw})
def conf(cl, token, **kw): return post(cl, "/api/precons/confirmar", {"token": token, **kw})
def esperado(cl, fn="BuckleUp_NEC", banquillo=True):
    """Lo que debe haber en Precons según el fichero de MTGJSON (q y foil por uuid, sumando líneas con el mismo uuid)."""
    d = cl.mf.mazos[fn]["data"]; out = {}
    for z in ("commander", "mainBoard") + (("sideBoard",) if banquillo else ()):
        for c in d[z]:
            q, f = out.get(c["uuid"], (0, 0)); foil = c["isFoil"] or c["finishes"] in (["foil"], ["etched"])
            out[c["uuid"]] = (q + (0 if foil else c["count"]), f + (c["count"] if foil else 0))
    return out


def test_flujo_completo_previa_confirma_mazo_y_sincronizacion(cl):
    p = prev(cl); assert p.status_code == 200, p.text; p = p.json()
    assert p["creara_coleccion"] and p["totales"]["copias"] == 100 and p["token"] and len(p["token"]) >= 40 and "Se creará la colección «Precons»" in " ".join(p["avisos"])
    assert cl.gf.escrituras == [] and p["mazo_id"] == "precon-BuckleUp_NEC"              # la vista previa no escribe nada
    esp = esperado(cl); assert {x["uuid"]: (x["destino_q"], x["destino_f"]) for x in p["lineas"]} == esp
    assert sum(1 for q, f in esp.values() if f) == 2                                      # 2 foil, como el Kotori real
    r = conf(cl, p["token"]); assert r.status_code == 200, r.text; d = r.json()
    assert d["operacion"]["estado"] == "hecha" and d["operacion"]["hechas"] == d["operacion"]["filas"] == len(esp) and d["mazo"]["id"] == "precon-BuckleUp_NEC" and not d["repetida"]
    assert rows(cl) == esp and cl.gf.peligros == []
    c = bd(cl)
    assert c.execute("SELECT valor FROM ajuste WHERE clave='precons_id'").fetchone()[0] == "col-precons"
    assert inv.own(c)["Sol Ring"] == 1 and sum(inv.own(c).values()) == 794 + 100         # las copias entraron por la sincronización
    assert cl.get("/api/estado").json()["colecciones"] == 5
    assert {a["accion"] for a in c.execute("SELECT accion FROM auditoria")} >= {"precon_escritura_aplicada", "precon_mazo_creado"}
    assert all(m[1] == "/api/collection/add" or m[1].startswith("/api/collection/cards/col-precons/") for m in cl.gf.escrituras)   # nada fuera de Precons
    h = cl.get("/api/precons/operaciones").json()["operaciones"]; assert [x["estado"] for x in h] == ["hecha"] and cl.get(f"/api/precons/operaciones/{h[0]['id']}").json()["estado"] == "hecha"


def test_confirmar_dos_veces_seguidas_escribe_una_vez(cl):
    t = prev(cl).json()["token"]; conf(cl, t); n = len(cl.gf.escrituras); estado = dict(rows(cl))
    r = conf(cl, t); assert r.status_code == 409 and "ya se usó" in r.json()["error"] and r.json()["operacion"]["estado"] == "hecha"
    assert len(cl.gf.escrituras) == n and rows(cl) == estado


def test_token_caducado_usado_y_ajeno(cl):
    assert conf(cl, "x" * 43).status_code == 404 and bd(cl).execute("SELECT COUNT(*) FROM auditoria WHERE accion='precon_token_invalido'").fetchone()[0] == 1
    assert cl.post("/api/precons/confirmar", content=b'{"token":"corto"}', headers={"content-type": "application/json"}).status_code == 422
    assert post(cl, "/api/precons/confirmar", {"token": "y" * 43, "lineas": []}).status_code == 422       # el cliente no puede enviar líneas
    t = prev(cl).json()["token"]; c = bd(cl); c.execute("UPDATE escritura SET token_caduca='2020-01-01T00:00:00+00:00'"); c.commit()
    assert conf(cl, t).status_code == 410 and cl.gf.escrituras == []
    r = conf(cl, t); assert r.status_code == 410 and "caducó" in r.json()["error"] and r.json()["operacion"]["estado"] == "caducada" and cl.gf.escrituras == []


def test_precons_modificada_entre_la_vista_previa_y_confirmar_da_409(cl):
    cl.e.crear_coleccion(); sol = next(c["uuid"] for c in cl.mf.mazos["BuckleUp_NEC"]["data"]["mainBoard"] if c["name"] == "Sol Ring")
    cl.e.fijar(cl.g, sol, 2, 0); p = prev(cl).json()
    assert next(x for x in p["lineas"] if x["uuid"] == sol)["previo_q"] == 2 and not p["creara_coleccion"]
    cl.e.fijar(cl.g, sol, 3, 0); n = len(cl.gf.escrituras)         # alguien la cambia
    r = conf(cl, p["token"]); assert r.status_code == 409 and "cambió" in r.json()["error"] and r.json()["operacion"]["estado"] == "fallida"
    assert len(cl.gf.escrituras) == n and rows(cl) == {sol: (3, 0)}


def test_deshacer_restaura_previo_exacto_incluida_una_fila_preexistente(cl):
    cl.e.crear_coleccion(); sol = next(c["uuid"] for c in cl.mf.mazos["BuckleUp_NEC"]["data"]["mainBoard"] if c["name"] == "Sol Ring")
    cl.e.fijar(cl.g, sol, 3, 1); antes = dict(rows(cl))
    p = prev(cl).json(); oid = conf(cl, p["token"]).json()["operacion"]["id"]
    assert rows(cl)[sol] == (4, 1) and len(rows(cl)) > 50
    r = post(cl, f"/api/precons/operaciones/{oid}/deshacer"); assert r.status_code == 200, r.text
    assert r.json()["operacion"]["estado"] == "deshecha" and "sigue en Fortuna" in r.json()["aviso"]
    assert rows(cl) == antes == {sol: (3, 1)} and cl.gf.peligros == []
    assert post(cl, f"/api/precons/operaciones/{oid}/deshacer").status_code == 409          # ya deshecha
    assert bd(cl).execute("SELECT COUNT(*) FROM auditoria WHERE accion='precon_escritura_deshecha'").fetchone()[0] == 1


def test_deshacer_no_pisa_lo_que_cambio_despues(cl):
    p = prev(cl).json(); oid = conf(cl, p["token"]).json()["operacion"]["id"]
    sol = next(x["uuid"] for x in p["lineas"] if x["nombre"] == "Sol Ring"); cl.e.fijar(cl.g, sol, 9, 0); n = len(cl.gf.escrituras)
    r = post(cl, f"/api/precons/operaciones/{oid}/deshacer"); assert r.status_code == 409 and "no se deshace a ciegas" in r.json()["error"]
    assert len(cl.gf.escrituras) == n and rows(cl)[sol] == (9, 0)


def test_corte_a_la_mitad_y_reanudar_dejan_el_mismo_resultado_final(cl):
    limpia = montar(cl.tmp / "limpia" if (cl.tmp / "limpia").mkdir() is None else cl.tmp, *(cl.gf.suma, cl.gf.resta))
    conf(limpia, prev(limpia).json()["token"]); final = rows(limpia); limpia.__exit__(None, None, None)
    p = prev(cl).json(); cl.gf.fallo_en = 1 + 20      # tras crear la colección y 20 líneas nuevas (1 add cada una), cae la red
    r = conf(cl, p["token"]); assert r.status_code == 502 and r.json()["operacion"]["estado"] == "parcial" and r.json()["operacion"]["hechas"] == 20
    assert not bd(cl).execute("SELECT 1 FROM mazo WHERE id LIKE 'precon-%'").fetchone()           # el mazo aún no se creó
    oid = r.json()["operacion"]["id"]; cl.gf.fallo_en = None
    assert post(cl, f"/api/precons/operaciones/{oid}/reanudar").status_code == 200
    assert rows(cl) == final == esperado(cl) and cl.gf.peligros == []
    assert cl.get(f"/api/precons/operaciones/{oid}").json()["estado"] == "hecha" and bd(cl).execute("SELECT 1 FROM mazo WHERE id='precon-BuckleUp_NEC'").fetchone()
    assert post(cl, f"/api/precons/operaciones/{oid}/reanudar").status_code == 409                # ya no está parcial


def test_corte_entre_delete_y_add_se_reanuda(cl):
    cl.e.crear_coleccion(); sol = next(c["uuid"] for c in cl.mf.mazos["BuckleUp_NEC"]["data"]["mainBoard"] if c["name"] == "Sol Ring")
    cl.e.fijar(cl.g, sol, 2, 0); p = prev(cl).json()
    # Sol Ring (fila preexistente) es la primera por orden alfabético de la lista de escritura? no: la forzamos a ser la que se corta
    ordenadas = [x["uuid"] for x in p["lineas"]]; k = ordenadas.index(sol)
    cl.gf.fallo_en = 2 * k + 1                         # k líneas nuevas (1 add c/u) ... ajustado abajo
    cl.gf.fallo_en = sum(1 if not x["previo_q"] and not x["previo_f"] else 2 for x in p["lineas"][:k]) + 1    # cae justo tras el delete de Sol Ring
    r = conf(cl, p["token"]); assert r.status_code == 502 and rows(cl).get(sol) is None            # la fila quedó a cero, a medias
    cl.gf.fallo_en = None; assert post(cl, f"/api/precons/operaciones/{r.json()['operacion']['id']}/reanudar").status_code == 200
    assert rows(cl)[sol] == (3, 0) and cl.gf.peligros == []


def test_corte_al_deshacer_y_vuelta_a_deshacer(cl):
    p = prev(cl).json(); oid = conf(cl, p["token"]).json()["operacion"]["id"]
    cl.gf.fallo_en = 10; r = post(cl, f"/api/precons/operaciones/{oid}/deshacer"); assert r.status_code == 502 and r.json()["operacion"]["estado"] == "parcial"
    cl.gf.fallo_en = None; assert post(cl, f"/api/precons/operaciones/{oid}/deshacer").status_code == 200 and rows(cl) == {} and cl.gf.peligros == []


def test_arranque_deja_parcial_lo_que_estaba_aplicando(cl):
    p = prev(cl).json(); oid = conf(cl, p["token"]).json()["operacion"]["id"]
    c = bd(cl); c.execute("UPDATE escritura SET estado='aplicando' WHERE id=?", (oid,)); c.commit()
    with TestClient(crear_app(cl.tmp / "f.db", scryfall=cl.sf, dir_trabajos=cl.tmp / "t")) as c2:        # un nuevo arranque
        assert c2.get(f"/api/precons/operaciones/{oid}").json()["estado"] == "parcial"
    c = bd(cl); c.execute("UPDATE escritura SET estado='aplicando' WHERE id=?", (oid,)); c.commit()      # y el índice único no bloquea otra después
    assert post(cl, f"/api/precons/operaciones/{oid}/reanudar").status_code == 409                       # 'aplicando' no se reanuda mientras viva


def test_foil_etched_misma_uuid_y_banquillo(tmp_path):
    mf = Falso(); base = carta("Mismo", n=2, set_="evt"); foil = dict(base, count=1, isFoil=True, finishes=["foil"]); etched = carta("Grabada E", set_="evt", foil=True, fin=["etched"])
    dup = dict(base, count=1)    # otra línea con el MISMO uuid y no foil: se suma
    m = mazo("evt", [], 60, extra=[base, foil, dup, etched], side=["Lado 1"]); mf.mazos["Evento_EVT"] = m; mf.lista.append(E_("EVT", "Evento_EVT", "Evento", "Event Deck", "2024-01-01"))
    cl = montar(tmp_path, mf=mf)
    try:
        p = prev(cl, "Evento_EVT", formato="otro").json(); L = {x["nombre"]: x for x in p["lineas"]}
        assert (L["Mismo"]["q"], L["Mismo"]["fo"]) == (3, 1) and (L["Grabada E"]["q"], L["Grabada E"]["fo"], L["Grabada E"]["etched"]) == (0, 1, True)
        assert "Lado 1" in L and any("etched" in a for a in p["avisos"])
        p2 = prev(cl, "Evento_EVT", formato="otro", incluir_banquillo=False).json(); assert "Lado 1" not in {x["nombre"] for x in p2["lineas"]}
        conf(cl, p2["token"]); assert rows(cl)[base["uuid"]] == (3, 1) and rows(cl)[etched["uuid"]] == (0, 1)
        assert not bd(cl).execute("SELECT 1 FROM mazo_carta WHERE nombre='Lado 1'").fetchone()
    finally: cl.__exit__(None, None, None)


def test_uuid_que_gathers_no_resuelve_se_excluye_con_aviso(real):
    del real.gf.cartas[next(c["uuid"] for c in real.mf.mazos["BuckleUp_NEC"]["data"]["mainBoard"] if c["name"] == "Sol Ring")]
    p = prev(real).json(); assert [x["nombre"] for x in p["excluidas"]] == ["Sol Ring"] and "Sol Ring" not in {x["nombre"] for x in p["lineas"]} and any("no las reconoce" in a for a in p["avisos"])
    conf(real, p["token"]); assert len(rows(real)) == len(p["lineas"])


def test_topes_de_filas_copias_y_operaciones_por_dia(real):
    real.mf.mazos["Grande_EVT"] = mazo("evt", [], 200); real.mf.lista.append(E_("EVT", "Grande_EVT", "Grande", "Event Deck", "2024-01-01")); registrar(real.gf, real.mf)
    real.mf.etag = '"v2"'; post(real, "/api/precons/lista/actualizar")
    r = prev(real, "Grande_EVT", formato="otro"); assert r.status_code == 422 and "tope" in r.json()["error"]       # 165 filas
    m = mazo("evt", [], 60, side=[]); m["data"]["sideBoard"] = [carta(f"Lado {i}", n=100, set_="evt") for i in range(4)]
    real.mf.mazos["Lado_EVT"] = m; real.mf.lista.append(E_("EVT", "Lado_EVT", "Lado", "Event Deck", "2024-01-02")); registrar(real.gf, real.mf); real.mf.etag = '"v3"'; post(real, "/api/precons/lista/actualizar")
    assert prev(real, "Lado_EVT", formato="otro").status_code == 422                                                  # 460 copias con banquillo
    assert prev(real, "Lado_EVT", formato="otro", incluir_banquillo=False).status_code == 200                        # sin banquillo, 60
    c = bd(real)
    for i in range(10): c.execute("INSERT INTO escritura(file_name,modo,estado,plan,creado) VALUES ('x','gathers_y_mazo','hecha','{}',?)", (db.ahora(),))
    c.commit(); assert prev(real).status_code == 429


def test_ya_importado_y_otra_copia(cl):
    conf(cl, prev(cl).json()["token"]); r = prev(cl); assert r.status_code == 409 and "ya_importado" in r.json()
    p = prev(cl, otra_copia=True).json(); assert p["mazo_id"] == "precon-BuckleUp_NEC-2"
    assert all(x["previo_q"] + x["previo_f"] > 0 and x["destino_q"] == x["previo_q"] + x["q"] for x in p["lineas"])      # la primera copia cuenta como previo
    conf(cl, p["token"]); assert sum(q + f for q, f in rows(cl).values()) == 200


def test_construido_resta_las_copias_sin_doble_computo(real):
    post(real, "/api/sincronizar"); libres0 = real.get("/api/inventario?limite=200").json()["libres"]
    r = conf(real, prev(real, marcar_construido=True).json()["token"]).json()
    assert r["construido"] and r["mazo"]["estado"] == "construido" and r["conflicto"] is None
    assert real.get("/api/inventario?limite=200").json()["libres"] == libres0     # +65 copias libres por la sincronización, -65 por el mazo construido


def test_construido_con_conflicto_deja_el_mazo_sin_construir(real):
    esp = next(c for c in real.mf.mazos["RedWhite_FIN"]["data"]["mainBoard"] if c["name"] == "Espada Buster"); del real.gf.cartas[esp["uuid"]]   # GatheRs no la conoce: no se escribe
    r = conf(real, prev(real, "RedWhite_FIN", formato="mod", marcar_construido=True).json()["token"]).json()
    assert r["operacion"]["estado"] == "hecha" and not r["construido"] and [x["nombre"] for x in r["conflicto"]["disputadas"]] == ["Espada Buster"] and r["mazo"]["estado"] != "construido"
    assert post(real, "/api/mazos/precon-RedWhite_FIN/construido").status_code == 409        # y por el camino de siempre sigue el 409


def test_vista_previa_valida_la_entrada(real):
    assert post(real, "/api/precons/BuckleUp_NEC/vista-previa", {"modo": "otro", "formato": "com"}).status_code == 422
    assert post(real, "/api/precons/BuckleUp_NEC/vista-previa", {"modo": "gathers_y_mazo", "formato": "com", "x": 1}).status_code == 422
    assert prev(real, "NoEsta_XXX").status_code == 404 and prev(real, "RedWhite_FIN", formato="com").status_code == 422
    assert real.gf.escrituras == [] and bd(real).execute("SELECT COUNT(*) FROM escritura").fetchone()[0] == 0


def test_I1_destino_mayor_de_100_se_rechaza_antes_del_token(real):
    real.e.crear_coleccion(); sol = next(c["uuid"] for c in real.mf.mazos["BuckleUp_NEC"]["data"]["mainBoard"] if c["name"] == "Sol Ring")
    real.e.fijar(real.g, sol, 100, 0); n = len(real.gf.escrituras)
    r = prev(real); assert r.status_code == 409 and "máximo por fila" in r.json()["error"] and "Sol Ring" in r.json()["error"]
    assert bd(real).execute("SELECT COUNT(*) FROM escritura").fetchone()[0] == 0 and len(real.gf.escrituras) == n


def test_M2_fila_negativa_en_precons_da_un_mensaje_claro_en_vista_previa_y_sync(real):
    real.e.crear_coleccion(); real.gf.filas["col-precons"].append(dict(id=next(iter(real.gf.cartas)), quantity=-1, foilQuantity=0, wantQuantity=0, collectionId="col-precons"))
    r = prev(real); assert r.status_code == 502 and "Precons tiene una fila con cantidad negativa: revisar a mano" in r.json()["error"] and "no válida" not in r.json()["error"]
    s = post(real, "/api/sincronizar"); assert "Precons tiene una fila con cantidad negativa: revisar a mano" in s.text, s.text


def test_M3_precons_borrada_y_recreada_con_otro_id_se_puede_volver_a_escribir(real):
    p = prev(real).json(); assert conf(real, p["token"]).status_code == 200 and real.e.precons_id == "col-precons"
    real.gf.lista[:] = [x for x in real.gf.lista if x["id"] != "col-precons"]; del real.gf.filas["col-precons"]; real.gf.id_nueva = "col-p2"
    p = prev(real, otra_copia=True).json(); assert p["creara_coleccion"]
    r = conf(real, p["token"]); assert r.status_code == 200, r.text
    assert real.e.precons_id == "col-p2" and len(real.gf.filas["col-p2"]) == len(p["lineas"])
    # y si localizar encuentra otra Precons (mismo nombre) distinta de la que recordaba el escritor, escribe en la nueva
    real.e.usar("col-precons"); assert real.e.precons_id == "col-precons"; real.e.usar("col-p2")


def test_M4_un_deshacer_rechazado_no_degrada_la_operacion(cl):
    p = prev(cl).json(); oid = conf(cl, p["token"]).json()["operacion"]["id"]; antes = cl.get(f"/api/precons/operaciones/{oid}").json()
    sol = next(x["uuid"] for x in p["lineas"] if x["nombre"] == "Sol Ring"); cl.e.fijar(cl.g, sol, 9, 0)
    assert post(cl, f"/api/precons/operaciones/{oid}/deshacer").status_code == 409
    d = cl.get(f"/api/precons/operaciones/{oid}").json(); assert d["estado"] == "hecha" and d == antes
    cl.e.fijar(cl.g, sol, 1, 0)                       # lo deja como estaba: ahora sí se puede deshacer
    assert post(cl, f"/api/precons/operaciones/{oid}/deshacer").json()["operacion"]["estado"] == "deshecha"
    p2 = prev(cl, otra_copia=True).json(); oid2 = conf(cl, p2["token"]).json()["operacion"]["id"]
    cl.gf.lista[:] = [x for x in cl.gf.lista if x["id"] != "col-precons"]                 # Precons desaparece: también 409 sin dejar «deshaciendo»
    assert post(cl, f"/api/precons/operaciones/{oid2}/deshacer").status_code == 409
    assert cl.get(f"/api/precons/operaciones/{oid2}").json()["estado"] == "hecha"


def test_M5_deshacer_avisa_de_que_el_mazo_construido_quedara_inconsistente(real):
    p = prev(real, marcar_construido=True).json(); d = conf(real, p["token"]).json(); assert d["construido"], d
    o = real.get(f"/api/precons/operaciones/{d['operacion']['id']}").json(); assert o["mazo_construido"] is True
    r = post(real, f"/api/precons/operaciones/{o['id']}/deshacer").json()
    assert "inconsistente" in r["aviso"] and "construido" in r["aviso"]
    assert real.get("/api/mazos/precon-BuckleUp_NEC").json()["estado"] == "inconsistente"


def test_M7_se_purgan_las_previas_caducadas_y_hay_un_tope_de_previas_vivas(real):
    t0 = prev(real).json()["token"]
    c = bd(real); c.execute("UPDATE escritura SET token_caduca='2020-01-01T00:00:00+00:00'"); c.commit()      # una caducada hace años, con sus líneas
    assert c.execute("SELECT COUNT(*) FROM escritura_linea").fetchone()[0] > 0
    primero = prev(real).json()["token"]
    assert c.execute("SELECT COUNT(*) FROM escritura WHERE token=?", (t0,)).fetchone()[0] == 0 and c.execute("SELECT COUNT(*) FROM escritura").fetchone()[0] == 1   # la vieja se borró
    assert c.execute("SELECT COUNT(*) FROM escritura_linea WHERE escritura_id NOT IN (SELECT id FROM escritura)").fetchone()[0] == 0
    ultimo = None
    for _ in range(25): ultimo = prev(real).json()["token"]
    assert c.execute("SELECT COUNT(*) FROM escritura WHERE estado='vista_previa'").fetchone()[0] == 20
    assert c.execute("SELECT estado FROM escritura WHERE token=?", (primero,)).fetchone()[0] == "caducada"      # la desplazada ya no sirve
    assert conf(real, primero).json()["operacion"]["estado"] == "caducada" and real.gf.escrituras == []
    assert conf(real, ultimo).status_code == 200                                           # la última sí


def test_M8_token_usado_caducado_o_fallido_da_error_con_mensaje(real):
    p = prev(real).json(); assert conf(real, p["token"]).status_code == 200; n = len(real.gf.escrituras)
    r = conf(real, p["token"]); assert r.status_code == 409 and "ya se usó" in r.json()["error"] and r.json()["operacion"]["estado"] == "hecha"
    p = prev(real, otra_copia=True).json(); sol = next(x["uuid"] for x in p["lineas"] if x["nombre"] == "Sol Ring"); real.e.fijar(real.g, sol, 9, 0)
    assert conf(real, p["token"]).status_code == 409          # la colección cambió -> la operación queda fallida
    r = conf(real, p["token"]); assert r.status_code == 409 and "ya falló" in r.json()["error"] and "rehazla" in r.json()["error"]
    assert real.get("/").status_code == 200 and "errText(r)" in real.get("/static/app.js").text      # la interfaz muestra r.error en el banner de opResultado
