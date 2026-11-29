"""API de colecciones y copias: validación estricta, 404, 409 en GatheRs, límites y copias/fuente en /api/estado."""
import json
import pytest
from fortuna import db
from tests.test_api import J, cl, post, sincronizado  # noqa: F401  (fixture cl)

SID = "0a1b2c3d-0000-4000-8000-000000000001"


@pytest.fixture
def bd(cl):
    c = db.conectar(cl.tmp / "f.db")
    with c: c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (SID, "zzz", "1", json.dumps({"name": "Sol Ring"}), db.ahora()))
    yield c
    c.close()


def imp(bd): return bd.execute("SELECT gathers_id FROM impresion WHERE gathers_id LIKE 'csv:%' ORDER BY 1 LIMIT 1").fetchone()[0]


def test_crud_de_colecciones(cl, bd):
    r = post(cl, "/api/colecciones", {"nombre": " Carpeta "}); assert r.status_code == 201
    k = r.json()["id"]; assert r.json()["nombre"] == "Carpeta"
    assert post(cl, "/api/colecciones", {"nombre": "Carpeta"}).status_code == 409
    for malo in ({"nombre": ""}, {"nombre": "x" * 61}, {"nombre": "x" * 201}, {"nombre": "a\nb"}, {"nombre": "a", "extra": 1}, {}):
        assert post(cl, "/api/colecciones", malo).status_code == 422, malo
    assert post(cl, f"/api/colecciones/{k}/renombrar", {"nombre": "Carpeta roja"}).json()["nombre"] == "Carpeta roja"
    assert post(cl, "/api/colecciones/999/renombrar", {"nombre": "x"}).status_code == 404
    assert post(cl, f"/api/copias", {"coleccion_id": k, "impresion_id": imp(bd), "cantidad": 3, "acabado": "foil", "estado": "NM", "idioma": "es"}).status_code == 200
    r = post(cl, f"/api/colecciones/{k}/borrar"); assert r.status_code == 409 and r.json()["copias"] == 3
    assert post(cl, f"/api/colecciones/{k}/borrar", {"confirmar": True}).json() == {"ok": True, "copias": 3, "movidas": 0}
    r = cl.get("/api/colecciones").json(); assert (r["colecciones"], r["duplicadas"], r["total"]["copias"]) == ([], 0, 0)
    acciones = [r[0] for r in bd.execute("SELECT accion FROM auditoria WHERE ip IS NOT NULL ORDER BY id")]
    assert acciones == ["coleccion_creada", "coleccion_renombrada", "copia_fijada", "coleccion_borrada"]


def test_copias_validacion_estricta_y_limites(cl, bd):
    k = post(cl, "/api/colecciones", {"nombre": "C"}).json()["id"]; i = imp(bd)
    base = {"coleccion_id": k, "impresion_id": i}
    for q in ("2", 2.0, True, -1, 10_001, None):
        assert post(cl, "/api/copias", {**base, "cantidad": q}).status_code == 422, q
    assert post(cl, "/api/copias", {**base, "cantidad": 1, "modo": "otro"}).status_code == 422
    for malo in ({"acabado": "holo"}, {"estado": "nm"}, {"idioma": "ES"}, {"idioma": "e"}, {"foil": 1}):
        assert post(cl, "/api/copias", {**base, "cantidad": 1, **malo}).status_code == 422, malo
    assert post(cl, "/api/copias", {**base, "cantidad": 1, "x": 1}).status_code == 422
    assert post(cl, "/api/copias", {**base, "cantidad": 9_999}).json()["cantidad"] == 9_999
    assert post(cl, "/api/copias", {**base, "cantidad": 2, "modo": "sumar"}).status_code == 422   # 10 001: nada cambia
    assert post(cl, "/api/copias", {**base, "cantidad": 1, "modo": "sumar"}).json()["cantidad"] == 10_000
    assert post(cl, "/api/copias", {"coleccion_id": 999, "impresion_id": i, "cantidad": 1}).status_code == 404
    assert post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": "nada", "cantidad": 1}).status_code == 404
    assert post(cl, "/api/copias", {"coleccion_id": k, "cantidad": 1}).status_code == 422   # ni scryfall_id ni impresion_id
    assert post(cl, "/api/copias", {"coleccion_id": k, "scryfall_id": "0a1b2c3d-0000-4000-8000-0000000000ff", "cantidad": 1}).status_code == 422
    r = post(cl, "/api/copias", {"coleccion_id": k, "scryfall_id": SID, "cantidad": 2, "acabado": "etched"})
    assert r.status_code == 200 and (r.json()["impresion_id"], r.json()["nombre"], r.json()["cantidad"], r.json()["acabado"]) == (f"sf:{SID}", "Sol Ring", 2, "etched")
    assert post(cl, "/api/copias", {"coleccion_id": k, "scryfall_id": SID, "cantidad": 1, "acabado": "etched", "modo": "restar"}).json()["cantidad"] == 1
    assert post(cl, "/api/copias", {"coleccion_id": k, "scryfall_id": SID, "cantidad": 0, "acabado": "etched"}).json()["cantidad"] == 0   # 0 borra
    assert post(cl, "/api/copias/borrar", {"coleccion_id": k, "impresion_id": f"sf:{SID}"}).status_code == 404
    assert post(cl, "/api/copias/borrar", {"coleccion_id": k, "impresion_id": i, "estado": "NM"}).status_code == 404   # otro lote
    assert post(cl, "/api/copias/borrar", {"coleccion_id": k, "impresion_id": i}).json() == {"ok": True}
    assert cl.post("/api/copias", content=b"x", headers={"content-type": "text/csv"}).status_code == 415


def test_gathers_solo_lectura_y_estado(cl, bd):
    e = cl.get("/api/estado").json(); assert (e["copias"], e["fuente"]) == (0, None)
    sincronizado(cl)
    e = cl.get("/api/estado").json(); assert (e["copias"], e["fuente"]) == (794, "gathers")
    g = next(x for x in cl.get("/api/colecciones").json()["colecciones"] if x["origen"] == "gathers")
    assert not g["editable"]
    i = bd.execute("SELECT impresion_id FROM copia WHERE coleccion_id=? LIMIT 1", (g["id"],)).fetchone()[0]
    assert post(cl, f"/api/colecciones/{g['id']}/renombrar", {"nombre": "x"}).status_code == 409
    assert post(cl, f"/api/colecciones/{g['id']}/borrar", {"confirmar": True}).status_code == 409
    assert post(cl, "/api/copias", {"coleccion_id": g["id"], "impresion_id": i, "cantidad": 9}).status_code == 409
    assert post(cl, "/api/copias/borrar", {"coleccion_id": g["id"], "impresion_id": i}).status_code == 409
    k = post(cl, "/api/colecciones", {"nombre": "C"}).json()["id"]
    post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": i, "cantidad": 1})
    e = cl.get("/api/estado").json(); assert (e["copias"], e["fuente"]) == (795, "ambas")
    assert e["copias_juego"] == {"mtg": 795}   # el chip de cada juego cuenta solo las suyas
    assert cl.get("/api/colecciones").json()["duplicadas"] == 1


def test_listado_de_copias(cl, bd):
    sincronizado(cl)
    r = cl.get("/api/copias", params={"limite": 10}).json()
    foil = cl.get("/api/copias", params={"acabado": "foil"}).json()["total"]
    assert 418 < r["total"] <= 418 + foil and 0 < foil < 418 and len(r["filas"]) == 10 and not r["filas"][0]["editable"]   # normal y foil: dos lotes
    g = r["filas"][0]["coleccion_id"]
    assert cl.get("/api/copias", params={"coleccion": g}).json()["total"] < 418
    assert cl.get("/api/copias", params={"estado": "NM"}).json()["total"] == 0
    for malo in ({"limite": 201}, {"limite": 0}, {"desde": -1}, {"set": "a;b"}, {"q": "x" * 101}, {"coleccion": "x"}, {"acabado": "holo"}, {"idioma": "ES"}):
        assert cl.get("/api/copias", params=malo).status_code == 422, malo


def test_aviso_csv_doble_al_sincronizar(cl, caplog):
    from tests.test_inventario import junto
    assert cl.get("/api/estado").json()["aviso_csv_doble"] is None
    assert cl.post("/api/inventario/csv", content=junto().encode(), headers={"content-type": "text/csv"}).status_code == 200
    assert cl.get("/api/estado").json()["aviso_csv_doble"] is None   # solo csv: no hay doble recuento
    r = sincronizado(cl)
    assert "«csv» tiene 794 copias" in r["aviso"] and "«csv» tiene 794" in caplog.text
    e = cl.get("/api/estado").json()
    assert "dos veces" in e["aviso_csv_doble"] and e["copias"] == 2 * 794   # se avisa, pero se sigue contando igual


def test_ids_enormes_dan_422_y_no_500(cl):
    n = 2**63
    assert post(cl, f"/api/colecciones/{n}/renombrar", {"nombre": "x"}).status_code == 422
    assert post(cl, f"/api/colecciones/{n - 1}/renombrar", {"nombre": "x"}).status_code == 404   # el máximo sí se acepta
    assert post(cl, f"/api/colecciones/{n}/borrar").status_code == 422
    assert post(cl, "/api/copias", {"coleccion_id": n, "impresion_id": "x", "cantidad": 1}).status_code == 422
    assert post(cl, "/api/copias/borrar", {"coleccion_id": n, "impresion_id": "x"}).status_code == 422
    for ruta, params in (("/api/copias", {"coleccion": n}), ("/api/copias", {"desde": n}), ("/api/inventario", {"desde": n}),
                         ("/api/precons", {"desde": n}), (f"/api/precons/operaciones/{n}", {})):
        assert cl.get(ruta, params=params).status_code == 422, ruta
    assert post(cl, f"/api/precons/operaciones/{n}/deshacer").status_code == 422
    assert post(cl, f"/api/trabajos/{n}/cancelar").status_code == 422


def test_vista_ampliada_magic(cl, bd):
    """Ficha (campos que tenga Scryfall), lotes de esa carta y, en Magic, libres y en mazos (lo mismo que /api/carta)."""
    k = post(cl, "/api/colecciones", {"nombre": "C"}).json()["id"]; i = imp(bd)
    assert post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": i, "cantidad": 2, "acabado": "foil"}).status_code == 200
    z = cl.get("/api/cartas/ampliada", params={"impresion_id": i}).json()
    assert z["juego"] == "mtg" and z["impresion_id"] == i and z["lotes"][0]["impresion_id"] == i and z["lotes"][0]["editable"] is True
    assert sum(l["cantidad"] for l in z["lotes"] if l["coleccion_id"] == k) == 2 and all(isinstance(c, list) and len(c) == 2 for c in z["campos"])
    f = cl.get("/api/carta", params={"nombre": z["nombre"]}).json()
    assert z["mazos"]["libres"] == f["libres"] and z["mazos"]["tengo"] == f["tengo"] and len(z["mazos"]["en_uso"]) == len(f["en_uso"])
    for malo in ({}, {"impresion_id": ""}, {"impresion_id": "x" * 81}):
        assert cl.get("/api/cartas/ampliada", params=malo).status_code == 422, malo


def test_orden_natural_por_numero_y_set(cl, bd):
    """Número de coleccionista en orden natural (1, 2, 10; los sufijos después del número), en los dos sentidos, solo o tras el set."""
    nums = ["10", "2", "1", "10a", "10*", "10★", "TG03", "TG1", "SWSH020", "SWSH3", "x"]
    assert sorted(nums, key=db.orden_num) == ["1", "2", "10", "10*", "10a", "10★", "SWSH3", "SWSH020", "TG1", "TG03", "x"]
    k = post(cl, "/api/colecciones", {"nombre": "Orden"}).json()["id"]
    with bd:
        for s, n in (("bbb", "10"), ("bbb", "2"), ("aaa", "10a"), ("aaa", "1"), ("bbb", "1")):
            bd.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego) VALUES (?,?,?,?,'mtg')", (f"t:{s}:{n}", s, n, f"Carta {s} {n}"))
    for s, n in (("bbb", "10"), ("bbb", "2"), ("aaa", "10a"), ("aaa", "1"), ("bbb", "1")):
        assert post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": f"t:{s}:{n}", "cantidad": 1}).status_code == 200
    def orden(o): return [(x["set"], x["numero"]) for x in cl.get("/api/copias", params={"coleccion": k, "orden": o}).json()["filas"]]
    assert orden("numero") == [("AAA", "1"), ("BBB", "1"), ("BBB", "2"), ("BBB", "10"), ("AAA", "10a")]
    assert orden("numero_desc") == [("AAA", "10a"), ("BBB", "10"), ("BBB", "2"), ("AAA", "1"), ("BBB", "1")]
    assert orden("set") == [("AAA", "1"), ("AAA", "10a"), ("BBB", "1"), ("BBB", "2"), ("BBB", "10")]
    assert orden("set_desc") == [("BBB", "10"), ("BBB", "2"), ("BBB", "1"), ("AAA", "10a"), ("AAA", "1")]
    assert cl.get("/api/copias", params={"orden": "numero; DROP"}).status_code == 422


def test_paginas_de_copias_mas_alla_de_200(cl, bd):
    """La pantalla pide de 200 en 200 (desde=0, 200, 400…): juntas dan todos los lotes, sin repetir ni saltarse ninguno."""
    sincronizado(cl)
    tot = cl.get("/api/copias", params={"limite": 1}).json()["total"]; assert tot > 250
    assert cl.get("/api/copias", params={"limite": 250}).status_code == 422                       # el tope de la API sigue
    filas = []
    for d in range(0, tot, 200): filas += cl.get("/api/copias", params={"limite": 200, "desde": d}).json()["filas"]
    claves = [(x["coleccion_id"], x["impresion_id"], x["acabado"], x["estado"], x["idioma"]) for x in filas]
    assert len(claves) == tot == len(set(claves))


def test_en_mazos_y_libres_para_el_resumen_y_la_rejilla(cl, bd):
    """/api/colecciones da las copias en mazos construidos del juego (statline «N cartas · M libres · K en mazos») y /api/copias, en Magic,
    libres y en_mazos por lote (insignia «N libres» de la rejilla)."""
    sincronizado(cl)
    assert cl.get("/api/colecciones").json()["en_mazos"] == 0
    m = next(x for x in cl.get("/api/mazos").json()["mazos"] if x["estado"] == "construible")
    assert post(cl, f"/api/mazos/{m['id']}/construido", {}).status_code == 200
    inv = cl.get("/api/inventario", params={"limite": 1}).json()
    assert cl.get("/api/colecciones").json()["en_mazos"] == inv["en_uso"] > 0
    filas = cl.get("/api/copias", params={"limite": 200}).json()["filas"]
    usada = next(x for x in filas if x["en_mazos"])
    assert usada["libres"] >= 0 and all("libres" in x for x in filas)


def test_colecciones_y_totales_solo_del_juego_pedido(cl, bd, monkeypatch):
    """«Tus colecciones», «Todas» y las cifras del resumen: /api/colecciones?juego=X solo da las colecciones de X y sus totales."""
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,riftbound,pokemon")
    sincronizado(cl)
    k = {j: post(cl, "/api/colecciones", {"nombre": "Caja " + j, "juego": j}).json()["id"] for j in ("riftbound", "pokemon")}
    for j in ("mtg", "riftbound", "pokemon"):
        r = cl.get("/api/colecciones", params={"juego": j}).json()
        assert {x["juego"] for x in r["colecciones"]} == {j}
        assert r["total"]["copias"] == sum(x["copias"] for x in r["colecciones"])
    assert [x["id"] for x in cl.get("/api/colecciones?juego=pokemon").json()["colecciones"]] == [k["pokemon"]]
    assert cl.get("/api/colecciones?juego=pokemon").json()["total"]["copias"] == 0 and cl.get("/api/colecciones").json()["total"]["copias"] == 794
