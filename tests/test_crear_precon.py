import pytest
from tests.mtgjson_falso import E_, mazo
from tests.test_precons import bd, cl, poseer  # noqa: F401  (fixture cl)
from tests.test_api import post

OK = dict(formato="com")


def crear(cl, fn, **kw): return post(cl, f"/api/precons/{fn}/crear", {"formato": "com", **kw})


def test_crea_el_mazo_commander_y_aparece_en_la_lista(cl):
    r = crear(cl, "BuckleUp_NEC"); assert r.status_code == 201, r.text
    d = r.json(); assert (d["id"], d["o"], d["f"], d["cmd"], d["t"], d["guardado"], d["bracket"]) == ("precon-BuckleUp_NEC", "precon", "com", "Kotori, Pilot Prodigy", "Buckle Up", True, None)
    c = bd(cl)
    assert c.execute("SELECT SUM(copias) FROM mazo_carta WHERE mazo_id='precon-BuckleUp_NEC'").fetchone()[0] == 100
    assert c.execute("SELECT nombre FROM mazo_carta WHERE mazo_id='precon-BuckleUp_NEC' AND es_comandante=1").fetchone()[0] == "Kotori, Pilot Prodigy"
    assert any(x["id"] == "precon-BuckleUp_NEC" for x in cl.get("/api/mazos").json()["mazos"])
    assert cl.get("/api/mazos/precon-BuckleUp_NEC").status_code == 200
    assert cl.get("/api/precons/BuckleUp_NEC").json()["mazos_creados"] == ["precon-BuckleUp_NEC"]
    assert c.execute("SELECT COUNT(*) FROM auditoria WHERE accion='precon_mazo_creado'").fetchone()[0] == 1


def test_sesenta_cartas_no_modern_funciona_con_formato_otro_y_etiqueta(cl):
    d = crear(cl, "RedWhite_FIN", formato="pio").json()
    assert (d["f"], d["fmt"], d["n"]) == ("otro", "pio", 60) and d["id"] == "precon-RedWhite_FIN"
    assert crear(cl, "BlueBlack_FIN", formato="mod").json()["f"] == "mod"
    assert crear(cl, "GraveDanger_TOR", formato="otro").json()["f"] == "otro"
    assert cl.get("/api/mazos/precon-RedWhite_FIN").json()["estado"] in ("construible", "casi", "bloqueado")


def test_formato_ilegal_o_que_no_encaja_se_rechaza(cl):
    assert crear(cl, "RedWhite_FIN", formato="com").status_code == 422        # 60 cartas no son Commander
    cl.sf.ilegal = {"Espada Buster": {"mod": "banned"}}
    c = bd(cl); c.execute("DELETE FROM carta_scryfall WHERE json_extract(datos,'$.name')='Espada Buster'"); c.commit()   # fuerza a pedirla de nuevo
    assert crear(cl, "RedWhite_FIN", formato="mod").status_code == 422 and not bd(cl).execute("SELECT 1 FROM mazo WHERE id='precon-RedWhite_FIN'").fetchone()
    assert cl.post("/api/precons/RedWhite_FIN/crear", content=b'{"formato":"x"}', headers={"content-type": "application/json"}).status_code == 422


def test_segunda_copia_pide_confirmacion_y_usa_otro_id(cl):
    crear(cl, "BuckleUp_NEC")
    r = crear(cl, "BuckleUp_NEC"); assert r.status_code == 409 and r.json()["ya_creado"] == ["precon-BuckleUp_NEC"]
    assert crear(cl, "BuckleUp_NEC", otra_copia=True).json()["id"] == "precon-BuckleUp_NEC-2"
    assert crear(cl, "BuckleUp_NEC", otra_copia=True).json()["id"] == "precon-BuckleUp_NEC-3"


def test_banquillo_va_al_registro_y_no_a_mazo_carta(cl):
    cl.f.lista.append(E_("EVT", "Evento_EVT", "Evento", "Event Deck", "2024-01-01")); cl.f.mazos["Evento_EVT"] = mazo("evt", [], 60, side=["Sideboard A", "Sideboard B"])
    cl.f.etag = '"v2"'; post(cl, "/api/precons/lista/actualizar")
    d = crear(cl, "Evento_EVT", formato="otro").json()
    c = bd(cl); assert not c.execute("SELECT 1 FROM mazo_carta WHERE nombre LIKE 'Sideboard%'").fetchone()
    assert "Sideboard A" in c.execute("SELECT registro FROM mazo WHERE id=?", (d["id"],)).fetchone()[0] and d["n"] == 60
    assert any(x["zona"] == "side" for x in cl.get("/api/precons/Evento_EVT").json()["lineas"])


def test_scryfall_caido_crea_con_nombres_de_mtgjson_y_avisa(cl):
    cl.sf.caido = True
    r = crear(cl, "RedWhite_FIN", formato="otro"); assert r.status_code == 201
    assert "sin verificar" in r.json()["aviso"] and r.json()["sin_verificar"]


def test_construido_con_las_copias_en_inventario_baja_libres_sin_doble_computo(cl):
    f = cl.get("/api/precons/RedWhite_FIN").json()
    poseer(cl, [x for x in f["lineas"] if not x["basica"]])
    libres0 = cl.get("/api/inventario?limite=200").json()["libres"]
    r = crear(cl, "RedWhite_FIN", formato="mod", marcar_construido=True); assert r.status_code == 201 and r.json()["estado"] == "construido"
    assert cl.get("/api/inventario?limite=200").json()["libres"] == libres0 - f["resumen"]["no_basicas"]
    assert all(v["libres"] == 0 for v in r.json()["lineas"].values())


def test_construido_sin_las_copias_da_409_y_no_deja_el_mazo_a_medias(cl):
    r = crear(cl, "RedWhite_FIN", formato="mod", marcar_construido=True)
    assert r.status_code == 409 and r.json()["disputadas"] and not bd(cl).execute("SELECT 1 FROM mazo WHERE id='precon-RedWhite_FIN'").fetchone()
    r = crear(cl, "RedWhite_FIN", formato="mod", marcar_construido=True, confirmar=True)
    assert r.status_code == 201 and r.json()["estado"] == "inconsistente"


def test_borrar_un_precon_funciona_y_no_deja_lapida(cl):
    crear(cl, "BuckleUp_NEC")
    assert post(cl, "/api/mazos/precon-BuckleUp_NEC/borrar", {"confirmar": True}).status_code == 200
    assert bd(cl).execute("SELECT COUNT(*) FROM mazo_borrado").fetchone()[0] == 0
    assert crear(cl, "BuckleUp_NEC").status_code == 201      # se puede volver a crear
    post(cl, "/api/mazos/precon-BuckleUp_NEC/construido", {"confirmar": True})
    assert post(cl, "/api/mazos/precon-BuckleUp_NEC/borrar", {"confirmar": True}).status_code == 409   # construido: no se borra


def test_crear_valida_la_entrada(cl):
    assert cl.post("/api/precons/NoEsta_XXX/crear", content=b'{"formato":"com"}', headers={"content-type": "application/json"}).status_code == 404
    assert cl.post("/api/precons/a%20b/crear", content=b'{"formato":"com"}', headers={"content-type": "application/json"}).status_code == 422
    assert crear(cl, "BuckleUp_NEC", extra=1).status_code == 422


def test_I2_un_fichero_con_prefijo_comun_no_bloquea_ni_cuenta(cl):
    cl.f.lista.append(E_("NEC", "BuckleUp_NEC_X", "Buckle Up X", "Commander Deck", "2022-02-18")); cl.f.mazos["BuckleUp_NEC_X"] = cl.f.mazos["BuckleUp_NEC"]
    cl.f.lista.append(E_("NEC", "BuckleUp_NEC-2024", "Buckle Up 24", "Commander Deck", "2024-02-18")); cl.f.mazos["BuckleUp_NEC-2024"] = cl.f.mazos["BuckleUp_NEC"]
    cl.f.etag = '"v2"'; post(cl, "/api/precons/lista/actualizar")
    assert crear(cl, "BuckleUp_NEC_X").json()["id"] == "precon-BuckleUp_NEC_X"
    assert crear(cl, "BuckleUp_NEC-2024").json()["id"] == "precon-BuckleUp_NEC-2024"
    assert crear(cl, "BuckleUp_NEC").json()["id"] == "precon-BuckleUp_NEC"
    r = crear(cl, "BuckleUp_NEC"); assert r.status_code == 409 and r.json()["ya_creado"] == ["precon-BuckleUp_NEC"]
    assert cl.get("/api/precons/BuckleUp_NEC").json()["mazos_creados"] == ["precon-BuckleUp_NEC"]
    assert crear(cl, "BuckleUp_NEC", otra_copia=True).json()["id"] == "precon-BuckleUp_NEC-2"


def test_renombrar_precon_y_copia_de_precon(cl):
    """El usuario renombra el precon (conserva «Buckle Up» como origen) y sus copias saben que salen de un precon y si este está construido."""
    crear(cl, "BuckleUp_NEC")
    r = post(cl, "/api/mazos/precon-BuckleUp_NEC/renombrar", {"nombre": "Kotori"}).json(); assert (r["t"], r["origen_t"], r["o"]) == ("Kotori", "Buckle Up", "precon")
    cp = post(cl, "/api/mazos/precon-BuckleUp_NEC/duplicar", {}).json()
    assert cp["t"] == "Kotori (copia)" and cp["copia"] == dict(id="precon-BuckleUp_NEC", t="Kotori", precon=True, built=False)
    cp2 = post(cl, f"/api/mazos/{cp['id']}/duplicar", {}).json(); assert cp2["copia"]["precon"] and cp2["copia"]["id"] == cp["id"]   # copia de la copia
    post(cl, "/api/mazos/precon-BuckleUp_NEC/construido", {"confirmar": True})
    filas = {m["id"]: m for m in cl.get("/api/mazos").json()["mazos"]}
    assert filas[cp["id"]]["copia"]["built"] and filas["precon-BuckleUp_NEC"]["copia"] is None and filas["precon-BuckleUp_NEC"]["t"] == "Kotori"
    assert post(cl, f"/api/mazos/{cp['id']}/renombrar", {"nombre": "Kotori 2"}).json()["copia"]["precon"]   # renombrar un plan no pierde el origen
    post(cl, "/api/mazos/precon-BuckleUp_NEC/desmarcar", {}); assert post(cl, "/api/mazos/precon-BuckleUp_NEC/borrar", {"confirmar": True}).status_code == 200
    assert cl.get(f"/api/mazos/{cp['id']}").json()["copia"] == dict(id="precon-BuckleUp_NEC", t=None, precon=True, built=False)   # origen borrado: lo dice su id
