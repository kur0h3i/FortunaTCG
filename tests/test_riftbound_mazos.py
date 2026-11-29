"""R2/R3 y R5, Riftbound: precons oficiales (datos/riftbound_precons.json) resueltos contra un catálogo de prueba y comparados con la
colección, y el generador puro. Ningún dato real de nadie: catálogo y copias de juguete."""
import json
import pytest
from collections import Counter
from fastapi.testclient import TestClient
from fortuna import cli, db, inventario as inv, mazos as mz
from fortuna.juegos import riftbound as rb, riftbound_mazos as rbm
from fortuna.main import crear_app
from tests.test_api import post
from tests.test_huella import preparar
from tests.test_riftbound import carta


def rc(i, nombre, tipo, dom, st=None, en=None, tcg=True, rid=None):
    return carta(f"k{i}", rid or f"ogn-{i:03d}-298", nombre, i, 9000 + i if tcg else "", classification=dict(type=tipo, supertype=st, rarity="Common", domain=dom),
                 attributes=dict(energy=en))


LEY = rc(1, "Jinx - Loose Cannon", "Legend", ["Fury", "Chaos"])
LEY2 = rc(5, "Vi - Brawler", "Legend", ["Body", "Order"])
CAMPEON = rc(2, "Jinx - Demolitionist", "Unit", ["Chaos"], "Champion", en=4)
CAMPEON_COPIA = rc(3, "Demolitionist", "Unit", ["Chaos"], "Champion", en=4, tcg=False, rid="ogn-002-298")   # Riftcodex repite: sin tcgplayer_id
UNIDADES = [rc(10 + k, f"Unidad {k}", "Unit", ["Fury" if k % 2 else "Chaos"], en=1 + k % 6) for k in range(13)]
AJENA = rc(30, "Ajena", "Unit", ["Body"], en=2)
CAMPOS = [rc(40 + k, f"Campo {k}", "Battlefield", ["Colorless"]) for k in range(3)]
RUNAS = [rc(50, "Fury Rune", "Rune", ["Fury"], "Basic"), rc(51, "Chaos Rune", "Rune", ["Chaos"], "Basic")]
TODAS = [LEY, LEY2, CAMPEON, CAMPEON_COPIA, AJENA] + UNIDADES + CAMPOS + RUNAS
PRECON = dict(mazo="Jinx (Prueba)", leyenda="ogn-001-298", main40=[[3, "ogn-002-298"]] + [[3, x["riftbound_id"]] for x in UNIDADES][:12] + [[1, UNIDADES[12]["riftbound_id"]]],
              campos=[x["riftbound_id"] for x in CAMPOS], runas=[[6, "ogn-050-298"], [6, "ogn-051-298"]])


def meter(c, cartas, copias=None):
    """Catálogo de prueba (como lo deja rb.catalogo) y, si se pide, una colección de Riftbound con {nombre: copias}."""
    ys = [rb._carta(x) for x in cartas]; t = db.ahora()
    with c:
        c.executemany("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id,tcgplayer_id,clave) VALUES (?,?,?,?,'riftbound',?,?,?)",
                      [("rb:" + y["id"], y["s"], y["n"], y["nombre"], y["id"], y["tcg"], y["clave"]) for y in ys])
        c.executemany("INSERT INTO carta_ext VALUES ('riftbound',?,?,?)", [(y["id"], json.dumps(y["datos"]), t) for y in ys])
        if copias:
            k = c.execute("INSERT INTO coleccion(nombre,origen,creado,juego) VALUES ('RB','propia',?,'riftbound')", (t,)).lastrowid
            por = {y["nombre"]: "rb:" + y["id"] for y in reversed(ys)}
            c.executemany("INSERT INTO copia VALUES (?,?,'normal','','',?,?,?)", [(k, por[n], q, t, t) for n, q in copias.items()])


@pytest.fixture
def c(tmp_path): return db.conectar(tmp_path / "f.db")


def test_el_json_oficial_tiene_la_forma_esperada():
    ps = rbm.cargar()
    assert len(ps) == 8 and len({rbm._id(p["mazo"]) for p in ps}) == 8
    for p in ps:
        n = Counter()
        for z, q, rid in rbm.lineas(p): n[z] += q; assert rb._ID.fullmatch(rid), rid
        assert (n["leyenda"], n["mazo"], n["runas"]) == (1, 40, 12) and n["campos"] == (1 if p.get("campo") else 3), p["mazo"]
    assert rbm.cargar(rbm.DATOS / "no-existe.json") == []


def test_precon_resuelto_y_comparado_con_la_coleccion(c):
    meter(c, TODAS, {"Jinx - Loose Cannon": 1, "Jinx - Demolitionist": 2, "Unidad 0": 3, "Campo 0": 1})
    f = rbm.ficha(PRECON, rbm.catalogo(c), inv.own(c, "riftbound"))
    assert f["errores"] == [] and f["avisos"] == [] and f["id"] == "jinx-prueba" and f["leyenda"] == "Jinx - Loose Cannon"
    assert next(x for x in f["lineas"] if x["rid"] == "ogn-002-298")["impresion_id"] == "rb:k2"     # el repetido: el que tiene tcgplayer_id
    # 1 Leyenda + 40 + 3 campos = 44 que se poseen; las 12 runas no cuentan. Tengo 1 + 2 + 3 + 1 = 7
    assert f["resumen"]["total"] == 44 and f["resumen"]["tengo"] == 7 and f["estado"] == "bloqueado"
    assert {x["nombre"]: x["libres"] for x in f["falta"]}["Jinx - Demolitionist"] == 2 and not any(x["nombre"].endswith("Rune") for x in f["falta"])
    assert all(x["basica"] for x in f["lineas"] if x["zona"] == "runas")


def test_proving_grounds_un_campo_es_aviso_y_un_id_desconocido_no_rompe(c):
    meter(c, TODAS)
    pg = dict(PRECON, campo=PRECON["campos"][0]); del pg["campos"]
    f = rbm.ficha(pg, rbm.catalogo(c), Counter())
    assert f["errores"] == [] and f["avisos"] == ["mazo de producto: trae 1 campo de batalla; para un mazo de torneo hacen falta 3 distintos"]
    f = rbm.ficha(dict(PRECON, leyenda="xyz-999-999"), rbm.catalogo(c), Counter(), img=False)
    assert f["avisos"][0].startswith("xyz-999-999: no está en el catálogo") and f["leyenda"] == "xyz-999-999" and f["img"] is None


def datos(*cartas): return {rb.clave_propiedad(x["name"]): rb._carta(x)["datos"] for x in cartas}


def test_generador_completo_y_valido():
    fichas = datos(*TODAS)
    libres = {k: 3 for k in fichas} | {"Jinx - Loose Cannon": 1, "Vi - Brawler": 1}
    r = rbm.generar(libres, fichas)
    assert r["completo"] and r["falta"] == [] and r["errores"] == [] and r["leyenda"] == "Jinx - Loose Cannon" and r["campeon"] == "Jinx - Demolitionist"
    n = Counter()
    for x in r["lineas"]: n[x["zona"]] += x["n"]; assert x["n"] <= 3 or x["zona"] == "runas"
    assert (n["leyenda"], n["mazo"], n["campos"], n["runas"]) == (1, 40, 3, 12) and "Ajena" not in {x["nombre"] for x in r["lineas"]}
    assert rbm.generar(libres, fichas) == r   # determinista


def test_generador_parcial_dice_que_falta_sin_inventar():
    fichas = datos(*TODAS)
    r = rbm.generar({"Jinx - Loose Cannon": 1, "Unidad 0": 2, "Campo 0": 1}, fichas)
    assert not r["completo"] and r["total"] == 2 and r["campeon"] is None
    assert r["falta"] == ["el Campeón de Jinx - Loose Cannon: una unidad Campeón con su nombre", "38 cartas jugables de Fury, Chaos o incoloras",
                          "2 campos de batalla distintos"]
    r = rbm.generar({"Unidad 0": 3}, fichas)   # sin Leyenda: las mismas claves que una propuesta, total 0 (el front no pinta «undefined»)
    assert r == dict(completo=False, leyenda=None, campeon=None, falta=["una Leyenda: no tienes ninguna"], errores=[], avisos=[], total=0, lineas=[], faltan=[])


def test_generar_con_leyendas_en_mazos_construidos_lo_dice_y_puede_contarlas(cl, monkeypatch):
    """Tienes la Leyenda pero está en un mazo construido: el aviso lo dice y «todas» cuenta las copias totales (también al guardar)."""
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [PRECON])
    c = db.conectar(cl.tmp / "f.db")
    with c: c.execute("DELETE FROM copia WHERE impresion_id='rb:k5'")   # sin Vi: la única Leyenda es Jinx
    assert post(cl, "/api/riftbound/precons/jinx-prueba/guardar", {}).status_code == 200
    assert post(cl, "/api/mazos/rb-jinx-prueba/construido", {"confirmar": True}).status_code == 200
    r = post(cl, "/api/mazos/rb-jinx-prueba/renombrar", {"nombre": "Mi Jinx"}).json()   # construido también se renombra; la ficha sigue siendo la del precon
    assert (r["t"], r["origen_t"], r["juego"], r["precon"]) == ("Mi Jinx", PRECON["mazo"], "riftbound", "jinx-prueba")
    r = post(cl, "/api/riftbound/generar", {}).json()
    assert r["total"] == 0 and r["leyenda"] is None and "Jinx - Loose Cannon" in r["falta"][0] and "mazos construidos" in r["falta"][0]
    assert post(cl, "/api/riftbound/generar/guardar", {}).status_code == 409
    r = post(cl, "/api/riftbound/generar", {"todas": True}).json()
    assert r["leyenda"] == "Jinx - Loose Cannon" and r["total"] == 40 and r["completo"]
    g = post(cl, "/api/riftbound/generar/guardar", {"todas": True})
    assert g.status_code == 200 and g.json()["o"] == "generado"


def test_generador_respeta_la_leyenda_elegida_y_el_filtro_de_dominios():
    fichas = datos(*TODAS)
    libres = {k: 3 for k in fichas} | {"Jinx - Loose Cannon": 1, "Vi - Brawler": 1}
    r = rbm.generar(libres, fichas, leyenda="Vi - Brawler")
    assert r["leyenda"] == "Vi - Brawler" and r["lineas"][0]["nombre"] == "Vi - Brawler" and not r["completo"]
    assert {x["nombre"] for x in r["lineas"] if x["zona"] == "mazo"} == {"Ajena"}   # solo Cuerpo/Orden o incoloras
    assert rbm.generar(libres, fichas, dominios=("Body",))["leyenda"] == "Vi - Brawler"
    assert rbm.generar(libres, fichas, dominios=("Fury", "Chaos", "Mind"))["leyenda"] == "Jinx - Loose Cannon"
    r = rbm.generar(libres, fichas, dominios=("Mind",))
    assert r["leyenda"] is None and "Mind" in r["falta"][0] and "Incluir cartas que no tengo" in r["falta"][0]
    r = rbm.generar({k: q for k, q in libres.items() if k != "Vi - Brawler"}, fichas, leyenda="Vi - Brawler")
    assert r["leyenda"] is None and "no la tienes" in r["falta"][0]
    r = rbm.generar({k: q for k, q in libres.items() if k != "Vi - Brawler"}, fichas, ["Vi - Brawler"], leyenda="Vi - Brawler")
    assert "mazo construido" in r["falta"][0]


def test_api_generar_con_leyenda_que_no_tienes_y_guardarla(cl):
    """«Incluir cartas que no tengo»: la Leyenda elegida sale aunque no la tengas, lo que falta va en `faltan` y se guarda igual."""
    c = db.conectar(cl.tmp / "f.db")
    with c: c.execute("DELETE FROM copia WHERE impresion_id='rb:k1'")   # sin Jinx
    assert post(cl, "/api/riftbound/generar", {"leyenda": "ogn-001-298"}).json()["leyenda"] is None
    cuerpo = {"leyenda": "ogn-001-298", "sin_tener": True}
    r = post(cl, "/api/riftbound/generar", cuerpo).json()
    assert r["leyenda"] == "Jinx - Loose Cannon" and r["completo"] and r["faltan"][0] == "1× Jinx - Loose Cannon" and r["lineas"][0]["tengo"] == 0
    assert len(r["faltan"]) == sum(1 for x in r["lineas"] if x["tengo"] is not None and x["tengo"] < x["n"]) and r["campeon"] == "Jinx - Demolitionist"
    g = post(cl, "/api/riftbound/generar/guardar", cuerpo)
    assert g.status_code == 200 and g.json()["leyenda"] == "Jinx - Loose Cannon" and g.json()["estado"] != "construible"
    assert post(cl, "/api/riftbound/generar", {"leyenda": "ogn-010-298"}).status_code == 422   # una unidad no es Leyenda
    assert post(cl, "/api/riftbound/generar", {"dominios": ["Azul"]}).status_code == 422


@pytest.fixture
def cl(tmp_path, monkeypatch):
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,riftbound")
    preparar(tmp_path / "f.db")
    c = db.conectar(tmp_path / "f.db"); meter(c, TODAS, {k["name"]: 3 for k in TODAS if k is not CAMPEON_COPIA} | {"Jinx - Loose Cannon": 1, "Vi - Brawler": 1}); c.close()
    with TestClient(crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t"), base_url="http://testserver") as t:
        t.tmp = tmp_path; yield t


def test_api_precons_y_generar_sin_tocar_magic(cl, monkeypatch):
    antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    j = {x["clave"]: x for x in cl.get("/api/juegos").json()["juegos"]}["riftbound"]
    assert (j["mazos"], j["precons"], j["generador"]) == (True, True, True)
    ps = cl.get("/api/riftbound/precons").json()["precons"]
    assert len(ps) == 8 and all(p["avisos"] for p in ps)   # los ids reales no están en el catálogo de prueba: aviso, no error
    assert cl.get("/api/riftbound/precons/" + ps[0]["id"]).json()["nombre"] == ps[0]["nombre"]
    assert cl.get("/api/riftbound/precons/nada").status_code == 404
    r = post(cl, "/api/riftbound/generar", {}).json()
    assert r["completo"] and all(x["img"] is None for x in r["lineas"])   # imágenes de Riftbound apagadas por defecto
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg")
    assert cl.get("/api/riftbound/precons").status_code == 422 and post(cl, "/api/riftbound/generar", {}).status_code == 422


def test_tengo_este_mazo_suma_todo_o_nada_y_no_toca_magic(cl, monkeypatch):
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [PRECON])
    c = db.conectar(cl.tmp / "f.db")
    rb_id = c.execute("SELECT id FROM coleccion WHERE nombre='RB'").fetchone()[0]
    with c: c.execute("UPDATE copia SET cantidad=1 WHERE coleccion_id=? AND impresion_id='rb:k2'", (rb_id,))   # el Campeón: tengo 1 de 3
    magic = post(cl, "/api/colecciones", {"nombre": "Magia", "juego": "mtg"}).json()["id"]
    antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    mio = post(cl, "/api/colecciones", {"nombre": "Jinx (Prueba)", "juego": "riftbound"}).json()["id"]
    def lotes(k): return dict(c.execute("SELECT impresion_id, cantidad FROM copia WHERE coleccion_id=? AND acabado='normal'", (k,)).fetchall())
    rb0 = lotes(rb_id)
    assert cl.get("/api/riftbound/precons/jinx-prueba").json()["resumen"]["tengo"] == 42
    r = post(cl, "/api/riftbound/precons/jinx-prueba/anadir", {"coleccion_id": mio})
    assert r.status_code == 200, r.text
    assert (r.json()["copias"], r.json()["lotes"]) == (1 + 40 + 3 + 12, 1 + 14 + 3 + 2) and r.json()["precon"]["resumen"]["tengo"] == 44   # runas incluidas
    m = lotes(mio)
    assert (m["rb:k1"], m["rb:k2"], m["rb:k50"], m["rb:k51"], m["rb:k40"]) == (1, 3, 6, 6, 1) and "rb:k3" not in m   # la impresión de catalogo()
    assert lotes(rb_id) == rb0                                                                                  # otras colecciones, igual
    assert post(cl, "/api/riftbound/precons/jinx-prueba/anadir", {"coleccion_id": rb_id}).status_code == 200
    assert lotes(rb_id)["rb:k2"] == 1 + 3 and lotes(rb_id)["rb:k50"] == 3 + 6 and lotes(mio) == m               # suma, no sobrescribe
    # todo o nada: un id sin impresión no añade nada y lo dice
    copia0 = c.execute("SELECT * FROM copia ORDER BY 1,2,3").fetchall()
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [dict(PRECON, main40=PRECON["main40"] + [[1, "xyz-999-999"]])])
    r = post(cl, "/api/riftbound/precons/jinx-prueba/anadir", {"coleccion_id": mio})
    assert r.status_code == 422 and r.json()["sin_resolver"] == ["xyz-999-999"] and "no se ha añadido nada" in r.json()["error"]
    assert post(cl, "/api/riftbound/precons/nada/anadir", {"coleccion_id": mio}).status_code == 404
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [PRECON])
    assert post(cl, "/api/riftbound/precons/jinx-prueba/anadir", {"coleccion_id": magic}).status_code == 422   # colección de otro juego
    assert post(cl, "/api/riftbound/precons/jinx-prueba/anadir", {"coleccion_id": 999}).status_code == 404
    assert c.execute("SELECT * FROM copia ORDER BY 1,2,3").fetchall() == copia0
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes                                                  # Magic no cambia
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg")
    assert post(cl, "/api/riftbound/precons/jinx-prueba/anadir", {"coleccion_id": mio}).status_code == 422


def test_tengo_este_mazo_con_montar_lo_deja_en_mis_mazos_construido(cl, monkeypatch):
    """«Tengo este mazo» en un paso: suma las cartas, lo guarda en Mis mazos y lo marca construido; si algo falla, nada de nada."""
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [PRECON])
    c = db.conectar(cl.tmp / "f.db")
    mio = post(cl, "/api/colecciones", {"nombre": "Mía", "juego": "riftbound"}).json()["id"]
    url = "/api/riftbound/precons/jinx-prueba/anadir"
    # fallo (colección de otro juego / inexistente): ni copias ni mazo
    magic = post(cl, "/api/colecciones", {"nombre": "Magia", "juego": "mtg"}).json()["id"]
    assert post(cl, url, {"coleccion_id": magic, "montar": True}).status_code == 422
    assert post(cl, url, {"coleccion_id": 999, "montar": True}).status_code == 404
    assert c.execute("SELECT COUNT(*) FROM mazo WHERE juego='riftbound'").fetchone()[0] == 0
    r = post(cl, url, {"coleccion_id": mio, "montar": True})
    assert r.status_code == 200, r.text
    assert r.json()["mazo"] == "rb-jinx-prueba" and r.json()["copias"] == 56 and r.json()["precon"]["mazo"] == "rb-jinx-prueba" and r.json()["precon"]["montado"]
    f = cl.get("/api/mazos/rb-jinx-prueba").json()
    assert f["built"] and f["estado"] == "construido"
    # otra copia (sin montar) solo suma cartas; con montar de nuevo, el mismo mazo sigue construido
    assert "mazo" not in post(cl, url, {"coleccion_id": mio}).json()
    assert post(cl, url, {"coleccion_id": mio, "montar": True}).json()["mazo"] == "rb-jinx-prueba"
    assert c.execute("SELECT COUNT(*) FROM mazo WHERE juego='riftbound'").fetchone()[0] == 1
    # borrado: los precons no dejan lápida, así que vuelve a Mis mazos
    assert post(cl, "/api/mazos/rb-jinx-prueba/desmarcar", {}).status_code == 200
    assert post(cl, "/api/mazos/rb-jinx-prueba/borrar", {"confirmar": True}).status_code == 200
    assert post(cl, url, {"coleccion_id": mio, "montar": True}).json()["mazo"] == "rb-jinx-prueba"
    assert cl.get("/api/mazos/rb-jinx-prueba").json()["built"]


def test_mazo_de_riftbound_guardar_construir_y_no_mezclar_con_magic(cl, monkeypatch):
    """«Guardar como posible mazo» + «Marcar como construido» desde un precon: el mazo es de Riftbound (lista, ficha y disponibilidad
    por juego, runas ilimitadas) y sus copias dejan de estar libres para precons y generador; Magic no lo ve."""
    dos = dict(PRECON, mazo="Jinx Dos")
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [PRECON, dos])
    antes, mtg = cli.huella(cl.tmp / "f.db", ampliada=True), cl.get("/api/mazos").json()
    assert cl.get("/api/mazos?juego=riftbound").json()["mazos"] == [] and cl.get("/api/riftbound/precons/jinx-prueba").json()["mazo"] is None
    r = post(cl, "/api/riftbound/precons/jinx-prueba/guardar", {})
    assert r.status_code == 200, r.text
    f = r.json()
    assert (f["id"], f["juego"], f["f"], f["o"], f["estado"], f["built"], f["errores"]) == ("rb-jinx-prueba", "riftbound", "std", "precon", "construible", False, [])
    n = Counter()
    for x in f["lineas"]: n[x["zona"]] += x["n"]
    assert (n["leyenda"], n["mazo"], n["campos"], n["runas"]) == (1, 40, 3, 12)   # tengo 3 runas de cada y pide 6: ilimitadas
    assert f["ok"] == f["total"] == 56 and all(x["libres"] is None for x in f["lineas"] if x["zona"] == "runas")
    assert post(cl, "/api/riftbound/precons/jinx-prueba/guardar", {}).json()["id"] == "rb-jinx-prueba"   # una vez
    assert [m["id"] for m in cl.get("/api/mazos?juego=riftbound").json()["mazos"]] == ["rb-jinx-prueba"]
    assert cl.get("/api/riftbound/precons/jinx-prueba").json()["mazo"] == "rb-jinx-prueba"
    r = post(cl, "/api/mazos/rb-jinx-prueba/construido", {}).json()
    assert r["built"] and r["estado"] == "construido"
    # el otro precon y el generador ya no cuentan esas copias
    p2 = cl.get("/api/riftbound/precons/jinx-dos").json()
    assert p2["estado"] == "bloqueado" and {x["nombre"]: x["libres"] for x in p2["falta"]}["Jinx - Demolitionist"] == 0
    assert not post(cl, "/api/riftbound/generar", {}).json()["completo"]
    assert post(cl, "/api/riftbound/precons/jinx-dos/guardar", {}).status_code == 200
    r = post(cl, "/api/mazos/rb-jinx-dos/construido", {})
    assert r.status_code == 409 and r.json()["titulos"] == {"rb-jinx-dos": "Jinx Dos", "rb-jinx-prueba": "Jinx (Prueba)"}
    # Magic: ni sus listas, ni sus estados, ni la huella ven los mazos de Riftbound, aunque una clave coincida con un nombre de Magic
    c = db.conectar(cl.tmp / "f.db")
    with c: mz._insertar(c, "rb-choque", "otro", dict(t="Choque", rb=PRECON), "precon", juego="riftbound", cartas={"Sandworm": [4, 0]})
    with c: c.execute("UPDATE mazo SET construido=1 WHERE id='rb-choque'")
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes and cl.get("/api/mazos").json() == mtg
    assert cl.get("/api/carta?nombre=Sandworm").json()["en_uso"] == [] and "rb-choque" not in cl.get("/api/carta?nombre=Sandworm").json()["titulos"]
    assert cl.get("/api/mazos/rb-jinx-prueba").json().get("falta_precio") is None
    # desmarcar y borrar como en Magic
    assert not post(cl, "/api/mazos/rb-jinx-prueba/desmarcar", {}).json()["built"]
    assert post(cl, "/api/mazos/rb-jinx-prueba/borrar", {"confirmar": True}).status_code == 200
    assert cl.get("/api/riftbound/precons/jinx-prueba").json()["mazo"] is None
    # todo o nada y juego apagado
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [dict(PRECON, main40=PRECON["main40"] + [[1, "xyz-999-999"]])])
    r = post(cl, "/api/riftbound/precons/jinx-prueba/guardar", {})
    assert r.status_code == 422 and r.json()["sin_resolver"] == ["xyz-999-999"] and not c.execute("SELECT 1 FROM mazo WHERE id='rb-jinx-prueba'").fetchone()
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg")
    assert cl.get("/api/mazos?juego=riftbound").status_code == 422 and post(cl, "/api/riftbound/precons/jinx-prueba/guardar", {}).status_code == 422


def test_lista_de_mazos_con_imagen_de_leyenda_y_comandante(cl, monkeypatch):
    """img en /api/mazos: la Leyenda guardada (Riftbound) y el comandante ya en carta_scryfall (Magic Commander); sin red y respetando
    el interruptor de imágenes de cada juego. Un mazo sin imagen lleva img null."""
    from tests.test_riftbound import IMG
    U = "https://cards.scryfall.io/normal/front/a/b/ab.jpg?1"
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [PRECON])
    assert post(cl, "/api/riftbound/precons/jinx-prueba/guardar", {}).status_code == 200
    c = db.conectar(cl.tmp / "f.db")
    with c: n = c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.img',?) WHERE json_extract(datos,'$.name')='Muldrotha, the Gravetide'", (U,)).rowcount
    assert n
    def imgs(j=""): return {m["id"]: m["img"] for m in cl.get("/api/mazos" + j).json()["mazos"]}
    assert imgs("?juego=riftbound") == {"rb-jinx-prueba": None}   # Riftbound: imágenes apagadas por defecto
    monkeypatch.setenv("FORTUNA_IMAGENES_RIFTBOUND", "1")
    assert imgs("?juego=riftbound") == {"rb-jinx-prueba": IMG}
    m = imgs()
    assert m["demo-com-02"] == U and m["demo-com-01"] is None and m["demo-mod-01"] is None
    monkeypatch.setenv("FORTUNA_IMAGENES", "0")
    assert set(imgs().values()) == {None} and imgs("?juego=riftbound") == {"rb-jinx-prueba": None}


def test_ficha_de_mazo_con_foto_e_impresion_por_linea(cl, monkeypatch):
    """lineas[n] de /api/mazos/<id> lleva impresion_id e img (para la miniatura y la vista ampliada): en Magic, la impresión con foto ya
    guardada del set que enseña la fila y, de ellas, la que más copias tienes; sin foto guardada, sin img. Riftbound ya la traía.
    Con las imágenes del juego apagadas, ninguna."""
    from tests.test_riftbound import IMG
    U = "https://cards.scryfall.io/normal/front/a/b/{}.jpg"
    c = db.conectar(cl.tmp / "f.db")
    with c: c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.img',printf(?,collector)) WHERE set_code='fin' AND collector IN ('163','369','139')",
                      (U.replace("{}", "%s"),))
    li = cl.get("/api/mazos/demo-com-05").json()["lineas"]
    ifrit = li["Summon: G.F. Ifrit"]; gil = li["Gilgamesh, Master-at-Arms"]
    assert (ifrit["impresion_id"], ifrit["img"]) == ("csv:fin:163", U.format(163))   # 2 copias frente a 1
    assert gil["img"] == U.format(139) and "img" not in li["Laughing Mad"]   # Laughing Mad: sin foto guardada, la fila queda como antes
    assert cl.get("/api/cartas/ampliada", params={"impresion_id": gil["impresion_id"]}).json()["nombre"] == "Gilgamesh, Master-at-Arms"
    monkeypatch.setattr(rbm, "cargar", lambda ruta=None: [PRECON]); monkeypatch.setenv("FORTUNA_IMAGENES_RIFTBOUND", "1")
    assert post(cl, "/api/riftbound/precons/jinx-prueba/guardar", {}).status_code == 200
    rl = cl.get("/api/mazos/rb-jinx-prueba").json()["lineas"]
    assert {x["nombre"]: (x["impresion_id"], x["img"]) for x in rl}["Jinx - Demolitionist"] == ("rb:k2", IMG)
    monkeypatch.setenv("FORTUNA_IMAGENES", "0")
    assert not any("img" in x for x in cl.get("/api/mazos/demo-com-05").json()["lineas"].values())
    assert all(x["img"] is None for x in cl.get("/api/mazos/rb-jinx-prueba").json()["lineas"])


def test_guardar_la_propuesta_del_generador_como_posible_mazo(cl):
    """«Guardar como posible mazo» desde Generar: mazo de Riftbound origen 'generado' con las mismas zonas que la propuesta, una sola vez;
    sus copias cuentan en /api/colecciones (en_mazos) al construirlo; una propuesta incompleta no se guarda."""
    g = post(cl, "/api/riftbound/generar", {}).json()
    r = post(cl, "/api/riftbound/generar/guardar", {})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["id"].startswith("rbg-") and (f["juego"], f["o"], f["built"], f["errores"]) == ("riftbound", "generado", False, [])
    assert Counter({(x["zona"], x["nombre"]): x["n"] for x in f["lineas"]}) == Counter({(x["zona"], x["nombre"]): x["n"] for x in g["lineas"]})
    assert post(cl, "/api/riftbound/generar/guardar", {}).json()["id"] == f["id"]   # la misma propuesta, un mazo
    assert [m["id"] for m in cl.get("/api/mazos?juego=riftbound").json()["mazos"]] == [f["id"]]
    assert cl.get("/api/colecciones?juego=riftbound").json()["en_mazos"] == 0
    post(cl, f"/api/mazos/{f['id']}/construido", {})
    assert cl.get("/api/colecciones?juego=riftbound").json()["en_mazos"] == 44   # Leyenda + 40 + 3 campos; las runas no
    r = post(cl, "/api/riftbound/generar/guardar", {})   # ya no quedan libres: incompleta
    assert r.status_code == 409 and "propuesta completa" in r.json()["error"]


def test_guardar_propuesta_con_runas_sin_ficha_usa_la_runa_del_dominio(cl, monkeypatch):
    orig = rbm.generar_desde
    def sin_rid(c, img=True, todas=False, **k):
        r = orig(c, img, todas, **k)
        for x in r["lineas"]:
            if x["zona"] == "runas": x["rid"] = None   # como una runa que el generador inventa porque no está en tu colección
        return r
    monkeypatch.setattr(rbm, "generar_desde", sin_rid)
    f = post(cl, "/api/riftbound/generar/guardar", {}).json()
    assert sum(x["n"] for x in f["lineas"] if x["zona"] == "runas") == 12 and f["errores"] == []
