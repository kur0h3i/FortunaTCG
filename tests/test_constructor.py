"""Constructor de mazos: planes (origen 'manual') de Magic y Riftbound sin exigir tener las cartas; validación no bloqueante y sin tocar
los demás mazos ni la colección."""
import sqlite3
from fortuna import cli, db, migraciones
from tests.test_api import cl as cl_mtg, post, sincronizado   # noqa: F401 (fixture)
from tests.test_riftbound_mazos import cl as cl_rb, CAMPOS, LEY, LEY2, UNIDADES   # noqa: F401 (fixture)

cl = cl_mtg


def cambios(cl, id_, *xs):
    r = post(cl, f"/api/mazos/{id_}/cartas", {"cambios": [dict(zona=z, ref=n, copias=q) for z, n, q in xs]}); assert r.status_code == 200, r.text
    return r.json()


def test_magic_crear_editar_validar_y_construir(cl):
    sincronizado(cl)
    antes = {k: v for k, v in cli.huella(cl.tmp / "f.db").items() if k not in ("mazos", "estados")}
    r = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "  Mi   Commander ", "formato": "com"}); assert r.status_code == 201, r.text
    d = r.json(); i = d["id"]
    assert d["o"] == "manual" and d["t"] == "Mi Commander" and d["guardado"] and d["lineas_plan"] == [] and "falta el comandante" in d["errores"]
    assert any(m["id"] == i for m in cl.get("/api/mazos").json()["mazos"])   # sale en Posibles: guardado y sin construir
    d = cambios(cl, i, ("cmd", "Quistis Trepe", 1), ("main", "Island", 30), ("main", "Rinoa Heartilly", 2), ("main", "Carta Inventada", 1))
    z = {(x["zona"], x["nombre"]): x for x in d["lineas_plan"]}
    assert z[("cmd", "Quistis Trepe")]["n"] == 1 and z[("main", "Island")]["basica"] and d["c"] == "WUG" and d["cmd"] == "Quistis Trepe"
    e = " | ".join(d["errores"]); a = " | ".join(d["avisos"])
    assert "tiene 34 cartas" in e and "Rinoa Heartilly: 2 copias" in e and "Rinoa Heartilly: fuera de la identidad de color de Quistis Trepe" in e
    assert "Carta Inventada" in a and d["bracket"] is None   # sin datos: aviso, no error; un plan no inventa bracket
    assert {x["nombre"] for x in d["falta"]} >= {"Carta Inventada"} and d["estado"] in ("casi", "bloqueado")   # «Te faltan», sin bloquear el guardado
    # mover entre zonas (quitar de una y poner en otra, todo o nada) y quitar
    d = cambios(cl, i, ("main", "Rinoa Heartilly", 0), ("side", "Rinoa Heartilly", 1), ("main", "Carta Inventada", 0))
    assert {(x["zona"], x["nombre"], x["n"]) for x in d["lineas_plan"]} == {("cmd", "Quistis Trepe", 1), ("main", "Island", 30), ("side", "Rinoa Heartilly", 1)}
    assert d["txt"] == "Commander\n1 Quistis Trepe\n\nDeck\n30 Island\n\nSideboard\n1 Rinoa Heartilly"
    assert post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="nada", ref="X", copias=1)]}).status_code == 422
    assert post(cl, f"/api/mazos/{i}/renombrar", {"nombre": "Quistis"}).json()["t"] == "Quistis"
    # duplicar: otro plan igual, el original no cambia
    dup = post(cl, f"/api/mazos/{i}/duplicar", {}); assert dup.status_code == 201
    assert dup.json()["t"] == "Quistis (copia)" and dup.json()["txt"] == d["txt"] and dup.json()["id"] != i
    # construir con lo existente; construido no se edita; desmarcado sí
    if cl.get(f"/api/mazos/{i}").json()["estado"] != "construible":
        cambios(cl, i, ("side", "Rinoa Heartilly", 0))
    assert post(cl, f"/api/mazos/{i}/construido", {"confirmar": True}).json()["built"]
    assert post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="main", ref="Island", copias=1)]}).status_code == 409
    post(cl, f"/api/mazos/{i}/desmarcar", {})
    assert post(cl, f"/api/mazos/{i}/borrar", {"confirmar": True}).status_code == 200
    assert {k: v for k, v in cli.huella(cl.tmp / "f.db").items() if k not in ("mazos", "estados")} == antes   # la colección no se toca


def test_magic_importar_texto_y_no_editar_otros_mazos(cl):
    i = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "Modern", "formato": "mod"}).json()["id"]
    r = post(cl, f"/api/mazos/{i}/importar", {"texto": "Deck\n4x quistis trepe (FIN) 75\n20 Island\nbasura\n\nSideboard:\n2 Rinoa Heartilly *F*\n// nota"}).json()
    assert r["importadas"] == 26 and r["no_entendidas"] == []
    assert {(x["zona"], x["nombre"], x["n"]) for x in r["lineas_plan"]} == {("main", "Quistis Trepe", 4), ("main", "Island", 20), ("side", "Rinoa Heartilly", 2)}
    assert any("tiene 24 cartas" in e for e in r["errores"])
    r = post(cl, f"/api/mazos/{i}/importar", {"texto": "1 Island", "reemplazar": True}).json()
    assert [(x["nombre"], x["n"]) for x in r["lineas_plan"]] == [("Island", 1)]
    # un mazo que no es plan: no se edita (se duplica como plan editable), pero sí se renombra guardando el nombre de origen
    assert post(cl, "/api/mazos/demo-mod-01/cartas", {"cambios": [dict(zona="main", ref="Island", copias=1)]}).status_code == 409
    t0 = cl.get("/api/mazos/demo-mod-01").json()["t"]
    r = post(cl, "/api/mazos/demo-mod-01/renombrar", {"nombre": "  Mi Modern "}).json(); assert (r["t"], r["origen_t"]) == ("Mi Modern", t0)
    assert post(cl, "/api/mazos/demo-mod-01/renombrar", {"nombre": "Otro"}).json()["origen_t"] == t0   # el de origen no se pisa
    assert post(cl, "/api/mazos/demo-mod-01/renombrar", {"nombre": t0}).json()["origen_t"] is None     # vuelve a su nombre: nada que recordar
    assert post(cl, "/api/mazos/demo-mod-01/renombrar", {"nombre": " "}).status_code == 422
    assert db.conectar(cl.tmp / "f.db").execute("SELECT COUNT(*) FROM auditoria WHERE accion='mazo_renombrado' AND detalle LIKE 'demo-mod-01:%'").fetchone()[0] == 3
    d = post(cl, "/api/mazos/demo-mod-01/duplicar", {}).json()
    assert d["o"] == "manual" and sum(x["n"] for x in d["lineas_plan"]) == cl.get("/api/mazos/demo-mod-01").json()["total"]
    assert post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "x", "formato": "exp"}).status_code == 422   # de Pokémon, no de Magic
    assert post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": " ", "formato": "mod"}).status_code == 422
    assert post(cl, "/api/mazos/nada/cartas", {"cambios": [dict(zona="main", ref="Island", copias=1)]}).status_code == 404


def test_magic_buscador_del_catalogo(cl):
    cl.app.state.scryfall.autocompletar = lambda q: ["Quistis Trepe", "Quistis, Otra"]   # el catálogo completo: lo que sugiere Scryfall
    r = cl.get("/api/constructor/cartas", params={"juego": "mtg", "q": "quistis"}).json()
    assert [x["nombre"] for x in r["cartas"]] == ["Quistis Trepe"] and r["cartas"][0]["ci"] == "U" and r["sugeridas"] == ["Quistis, Otra"]
    rojas = cl.get("/api/constructor/cartas", params={"juego": "mtg", "color": "R", "tipo": "Creature", "coste": 2}).json()["cartas"]
    assert rojas and all("R" in x["ci"] and "Creature" in x["t"] and x["en"] == 2 for x in rojas)
    assert cl.get("/api/constructor/cartas", params={"juego": "pokemon"}).status_code == 422


def test_riftbound_leyenda_zonas_validacion_e_importar(cl_rb):
    cl = cl_rb
    ls = cl.get("/api/constructor/cartas", params={"juego": "riftbound", "tipo": "Legend"}).json()["cartas"]
    assert {x["nombre"] for x in ls} == {"Jinx - Loose Cannon", "Vi - Brawler"} and ls[0]["dom"]
    assert post(cl, "/api/mazos/nuevo", {"juego": "riftbound", "nombre": "Jinx", "formato": "std", "leyenda": UNIDADES[0]["riftbound_id"]}).status_code == 422
    d = post(cl, "/api/mazos/nuevo", {"juego": "riftbound", "nombre": "Jinx", "formato": "std", "leyenda": LEY["riftbound_id"]}).json()
    i = d["id"]
    assert d["leyenda"] == "Jinx - Loose Cannon" and sum(x["n"] for x in d["lineas"] if x["zona"] == "runas") == 12   # 6 y 6 de sus dominios
    assert any("mínimo 40" in e for e in d["errores"]) and d["o"] == "manual"
    d = cambios(cl, i, ("mazo", UNIDADES[0]["riftbound_id"], 3), ("campos", CAMPOS[0]["riftbound_id"], 1))
    assert {(x["zona"], x["nombre"], x["n"]) for x in d["lineas"] if x["zona"] in ("mazo", "campos")} == {("mazo", "Unidad 0", 3), ("campos", "Campo 0", 1)}
    d = cambios(cl, i, ("mazo", UNIDADES[0]["riftbound_id"], 4))
    assert any("Unidad 0: 4 copias" in e for e in d["errores"])   # se guarda igual: el aviso no bloquea
    # la Leyenda se cambia, no se quita
    assert cambios(cl, i, ("leyenda", LEY2["riftbound_id"], 1))["leyenda"] == "Vi - Brawler"
    assert post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="leyenda", ref=LEY2["riftbound_id"], copias=0)]}).status_code == 422
    assert post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="mazo", ref="xyz-1", copias=1)]}).status_code == 422
    # exportar e importar: la zona sale del tipo; lo que no está en el catálogo se devuelve
    txt = cl.get(f"/api/mazos/{i}").json()["txt"]
    assert txt.startswith("Legend\n1 Vi - Brawler\n\nMain Deck\n4 Unidad 0")
    r = post(cl, f"/api/mazos/{i}/importar", {"texto": "1 Jinx - Loose Cannon\n3 unidad 1\n1 Campo 2\n2 No Existe", "reemplazar": True}).json()
    assert r["leyenda"] == "Jinx - Loose Cannon" and r["no_entendidas"] == ["2 No Existe"]
    assert {(x["zona"], x["nombre"], x["n"]) for x in r["lineas"]} == {("leyenda", "Jinx - Loose Cannon", 1), ("mazo", "Unidad 1", 3), ("campos", "Campo 2", 1)}
    dup = post(cl, f"/api/mazos/{i}/duplicar", {"nombre": "Otra"}).json()
    assert dup["t"] == "Otra" and dup["juego"] == "riftbound" and len(dup["lineas"]) == len(r["lineas"])


def test_migracion_v3_a_v4_conserva_todo_y_admite_manual(tmp_path):
    c = db.conectar(tmp_path / "f.db"); from fortuna import mazos; mazos.importar_demo(c)
    c.execute("UPDATE mazo SET construido=1 WHERE id='demo-mod-02'"); c.execute("INSERT INTO tachada VALUES ('demo-mod-01','Sandworm')"); c.commit()
    # vuelta a un CHECK de v3 sin 'manual', como una BD que aún no ha migrado
    esquema = migraciones.SCHEMA.read_text(encoding="utf-8").replace(",'manual')", ")")
    c.execute("PRAGMA foreign_keys=OFF"); c.execute("BEGIN"); migraciones._reconstruir(c, "mazo", esquema); c.execute("PRAGMA user_version=3"); c.execute("COMMIT")
    c.execute("PRAGMA foreign_keys=ON")
    try: c.execute("INSERT INTO mazo(id,titulo,registro,origen,creado) VALUES ('x','x','{}','manual','t')"); assert False
    except sqlite3.IntegrityError: pass
    antes = (c.execute("SELECT COUNT(*) FROM mazo_carta").fetchone()[0], c.execute("SELECT COUNT(*) FROM tachada").fetchone()[0])
    c.close()
    c = db.conectar(tmp_path / "f.db")
    assert c.execute("PRAGMA user_version").fetchone()[0] == 4 and (tmp_path / "f.v3.bak").exists()
    assert (c.execute("SELECT COUNT(*) FROM mazo_carta").fetchone()[0], c.execute("SELECT COUNT(*) FROM tachada").fetchone()[0]) == antes
    assert c.execute("SELECT construido FROM mazo WHERE id='demo-mod-02'").fetchone()[0] == 1
    assert c.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='deseo_mazo_borrado'").fetchone()
    with c: c.execute("INSERT INTO mazo(id,titulo,registro,origen,creado) VALUES ('x','x','{}','manual','t')")


def test_mazo_de_otro_formato_sale_en_el_filtro_si_sus_cartas_son_legales(cl):
    """Un mazo «otro» (p. ej. un precon de Standard) de 60 cartas legales en Modern sale como legal en Modern; con una carta no legal, no."""
    i = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "Std", "formato": "otro"}).json()["id"]
    r = post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="main", ref="Quistis Trepe", copias=4), dict(zona="main", ref="Rinoa Heartilly", copias=4),
                                                       dict(zona="main", ref="Mountain", copias=52)]}); assert r.status_code == 200, r.text
    c = db.conectar(cl.tmp / "f.db")
    def lg(n, v):
        with c: c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.lg.mod',?) WHERE json_extract(datos,'$.name')=?", (v, n))
    fila = lambda: next(m for m in cl.get("/api/mazos").json()["mazos"] if m["id"] == i)
    lg("Quistis Trepe", "legal"); lg("Rinoa Heartilly", "legal")
    d = fila(); assert d["f"] == "otro" and "mod" in d["legal"] and "com" not in d["legal"]
    lg("Rinoa Heartilly", "not_legal")
    assert "mod" not in fila()["legal"]
    assert c.execute("SELECT formato FROM mazo WHERE id=?", (i,)).fetchone()[0] == "otro"   # el formato guardado no cambia


def test_formatos_de_magic_sin_tocar_el_esquema(cl):
    """Un plan de Legacy (o Vintage, Brawl...) se guarda con la columna «otro» y registro['formato_real']; lo conservan editar y duplicar,
    y validación, legalidad y poder son los de su formato (Legacy: 60 o más; Vintage: una restringida, 1 copia)."""
    assert list(cl.get("/api/juegos").json()["juegos"][0]["formatos"]) == ["std", "pio", "his", "tim", "mod", "leg", "vin", "pau", "bra", "com", "oat", "otro"]
    i = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "Leg", "formato": "leg"}).json()["id"]
    c = db.conectar(cl.tmp / "f.db")
    with c: c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.lg.leg','legal','$.lg.vin','restricted') WHERE json_extract(datos,'$.name')='Quistis Trepe'")
    d = cambios(cl, i, ("main", "Quistis Trepe", 4), ("main", "Mountain", 57))
    assert (d["f"], d["fmt"]) == ("otro", "leg") and not any("cartas" in e for e in d["errores"])   # 61: Legacy pide 60 como mínimo
    assert d["consistencia"]["legal"][0]["f"] == "leg" and d["consistencia"]["legal"][0]["tamano"]
    assert tuple(c.execute("SELECT formato, json_extract(registro,'$.formato_real') FROM mazo WHERE id=?", (i,)).fetchone()) == ("otro", "leg")
    v = post(cl, f"/api/mazos/{i}/duplicar", {}).json(); assert v["fmt"] == "leg"
    w = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "Vin", "formato": "vin"}).json()["id"]
    d = cambios(cl, w, ("main", "Quistis Trepe", 2), ("main", "Mountain", 58))
    assert any("restringida en Vintage" in e for e in d["errores"]) and d["consistencia"]["legal"][0]["copias"] == [["Quistis Trepe", 2]]
    assert next(m for m in cl.get("/api/mazos").json()["mazos"] if m["id"] == i)["fmt"] == "leg"
