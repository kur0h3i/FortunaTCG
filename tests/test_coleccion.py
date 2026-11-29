"""Lógica de colecciones propias (coleccion.py): validación, solo lectura de GatheRs, auditoría y duplicadas."""
import json, sqlite3
import pytest
from fortuna import coleccion as col, db, inventario as inv
from fortuna.coleccion import ColeccionError
from tests.aux_coleccion import poner

SID = "0a1b2c3d-0000-4000-8000-000000000001"


@pytest.fixture
def c(tmp_path):
    c = db.conectar(tmp_path / "f.db")
    with c: c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (SID, "zzz", "7★", json.dumps({"name": "Sol Ring"}), db.ahora()))
    return c


def imp(c, n=0): return c.execute("SELECT gathers_id, nombre FROM impresion WHERE gathers_id LIKE 'csv:%' ORDER BY 1 LIMIT 1 OFFSET ?", (n,)).fetchone()


def err(codigo, fn, *a, **kw):
    with pytest.raises(ColeccionError) as e: fn(*a, **kw)
    assert e.value.codigo == codigo, e.value.msg
    return e.value


def auditoria(c): return [r[0] for r in c.execute("SELECT accion FROM auditoria ORDER BY id")]


def test_crear_renombrar_borrar_y_auditar(c):
    k = col.crear(c, "  Carpeta roja  ", ip="1.2.3.4")
    assert k["nombre"] == "Carpeta roja" and k["editable"]
    err(409, col.crear, c, "Carpeta roja")
    for malo in ("", "   ", "a" * 61, "tab\taquí", "x\x7f"): err(422, col.crear, c, malo)
    assert col.crear(c, "Lim-Dûl's «Vault» // 2")["nombre"] == "Lim-Dûl's «Vault» // 2"
    otra = col.crear(c, "Otra")
    err(409, col.renombrar, c, otra["id"], "Carpeta roja")
    assert col.renombrar(c, k["id"], "Carpeta azul")["nombre"] == "Carpeta azul"
    assert col.renombrar(c, k["id"], "Carpeta azul")["nombre"] == "Carpeta azul"   # el mismo nombre no choca consigo
    i, _ = imp(c); col.poner(c, k["id"], i, 3)
    e = err(409, col.borrar, c, k["id"]); assert e.extra == {"copias": 3}
    assert col.borrar(c, k["id"], confirmar=True)["copias"] == 3
    assert not c.execute("SELECT 1 FROM copia WHERE coleccion_id=?", (k["id"],)).fetchone()
    err(404, col.borrar, c, k["id"]); err(404, col.renombrar, c, 999, "x")
    assert col.borrar(c, otra["id"])["ok"]   # vacía: sin confirmar
    assert auditoria(c) == ["coleccion_creada", "coleccion_creada", "coleccion_creada", "coleccion_renombrada", "coleccion_renombrada",
                            "copia_fijada", "coleccion_borrada", "coleccion_borrada"]
    assert c.execute("SELECT ip FROM auditoria ORDER BY id LIMIT 1").fetchone()[0] == "1.2.3.4"


def test_maximo_de_colecciones(c, monkeypatch):
    monkeypatch.setattr(col, "MAX_COLECCIONES", 2)
    col.crear(c, "a"); col.crear(c, "b"); err(409, col.crear, c, "c")


def test_gathers_es_solo_lectura(c):
    i, _ = imp(c)
    with c: g = poner(c, "col-bro", i, 4)
    err(409, col.renombrar, c, g, "x"); err(409, col.borrar, c, g, True)
    err(409, col.poner, c, g, i, 1); err(409, col.quitar, c, g, i)
    assert c.execute("SELECT cantidad FROM copia WHERE coleccion_id=?", (g,)).fetchone()[0] == 4


def test_fijar_sumar_borrar_y_limites(c):
    k = col.crear(c, "C")["id"]; i, nombre = imp(c)
    f = col.poner(c, k, i, 2); g = col.poner(c, k, i, 1, "foil")
    assert (f["cantidad"], f["acabado"], f["nombre"], g["cantidad"]) == (2, "normal", nombre, 1) and inv.own(c)[nombre] == 3
    assert (col.poner(c, k, i, 3, modo="sumar")["cantidad"]) == 5
    for q in (-1, 10_001, "2", 2.0, True, None): err(422, col.poner, c, k, i, q)
    err(422, col.poner, c, k, i, 9_996, modo="sumar")   # 5 + 9 996 > 10 000: no cambia nada
    assert col.poner(c, k, i, 0, modo="sumar")["cantidad"] == 5
    assert col.poner(c, k, i, 2, modo="restar")["cantidad"] == 3
    assert col.poner(c, k, i, 9, modo="restar")["cantidad"] == 0 and inv.own(c)[nombre] == 1   # restar hasta 0 borra el lote
    col.poner(c, k, i, 5)
    err(422, col.poner, c, k, i, 1, modo="otro")
    for malo in (dict(acabado="holo"), dict(acabado="Foil"), dict(estado="XX"), dict(idioma="español"), dict(idioma="e1")):
        err(422, col.poner, c, k, i, 1, **malo)
    err(404, col.poner, c, k, "no-existe", 1)
    err(422, col.poner, c, k, i, 1, scryfall_id=SID)   # los dos a la vez
    assert col.poner(c, k, i, 0)["cantidad"] == 0   # fijar 0 borra el lote
    col.quitar(c, k, i, "foil"); assert nombre not in inv.own(c)
    assert not c.execute("SELECT 1 FROM copia WHERE coleccion_id=?", (k,)).fetchone()
    col.poner(c, k, i, 1); assert col.quitar(c, k, i) == {"ok": True}
    err(404, col.quitar, c, k, i)


def test_alta_por_scryfall_id_crea_la_impresion_una_vez(c):
    k = col.crear(c, "C")["id"]
    f = col.poner(c, k, scryfall_id=SID.upper(), cantidad=1)
    assert f["impresion_id"] == f"sf:{SID}" and (f["nombre"], f["set"], f["numero"]) == ("Sol Ring", "ZZZ", "7★")
    assert col.poner(c, k, scryfall_id=SID, cantidad=1, modo="sumar")["cantidad"] == 2
    assert c.execute("SELECT COUNT(*) FROM impresion WHERE scryfall_id=?", (SID,)).fetchone()[0] == 1
    err(422, col.poner, c, k, scryfall_id="no-uuid", cantidad=1)
    err(422, col.poner, c, k, scryfall_id="0a1b2c3d-0000-4000-8000-0000000000ff", cantidad=1)   # no está en la caché


def test_duplicadas_y_doble_recuento(c):
    k = col.crear(c, "C")["id"]; i, nombre = imp(c); j, _ = imp(c, 1)
    s, n = c.execute("SELECT set_code, collector FROM impresion WHERE gathers_id=?", (i,)).fetchone()
    with c:
        c.execute("INSERT INTO impresion(gathers_id,scryfall_id,set_code,collector,nombre) VALUES ('uuid-g',NULL,?,?,?)", (s, n, nombre))   # la misma impresión, vía GatheRs
        poner(c, "col-bro", "uuid-g", 1); poner(c, "col-bro", j, 1)
    col.poner(c, k, i, 2)
    l = col.listar(c)
    assert l["duplicadas"] == 1 and inv.own(c)[nombre] == 3   # copias físicas distintas: suman, y se avisa
    assert [(x["nombre"], x["origen"], x["editable"], x["filas"], x["copias"]) for x in l["colecciones"]] == [
        ("C", "propia", True, 1, 2), ("col-bro", "gathers", False, 2, 2)]


def test_listar_copias_con_filtros_y_paginas(c):
    k = col.crear(c, "C")["id"]; otra = col.crear(c, "D")["id"]
    for n in range(5): col.poner(c, k, imp(c, n)[0], 1, ("normal", "foil")[n % 2], "NM" if n == 4 else "", "es" if n == 3 else "")
    col.poner(c, otra, imp(c, 0)[0], 1)
    assert col.copias(c)["total"] == 6 and col.copias(c, k)["total"] == 5
    assert col.copias(c, k, acabado="foil")["total"] == 2 and col.copias(c, k, acabado="normal")["total"] == 3
    assert col.copias(c, k, estado="NM")["total"] == 1 and col.copias(c, k, idioma="es")["filas"][0]["acabado"] == "foil"
    p = col.copias(c, k, limite=2, desde=4); assert p["total"] == 5 and len(p["filas"]) == 1
    nombre = imp(c, 0)[1]
    assert {f["coleccion"] for f in col.copias(c, q=nombre.upper()[:5])["filas"]} >= {"C", "D"}
    s = imp(c, 0)[0].split(":")[1]
    assert all(f["set"] == s.upper() for f in col.copias(c, set_code=s.upper())["filas"])
    assert col.copias(c, q="%")["total"] == 0   # comodines de LIKE escapados


def test_propia_no_puede_llamarse_como_una_de_gathers(c):
    i, _ = imp(c)
    with c: poner(c, "col-bro", i, 4)
    assert "GatheRs" in err(409, col.crear, c, "col-bro").msg
    k = col.crear(c, "Mía")["id"]
    err(409, col.renombrar, c, k, "col-bro")
    assert {r[0] for r in c.execute("SELECT nombre FROM coleccion")} == {"col-bro", "Mía"}


def test_sumar_es_atomico_frente_a_una_lectura_vieja(c, monkeypatch):
    k = col.crear(c, "C")["id"]; i, _ = imp(c)
    col.poner(c, k, i, 5)
    real = col._fila; vieja = dict(real(c, k, i), cantidad=0)   # otra escritura sumó entre la lectura y el UPSERT
    llamadas = iter([vieja])
    monkeypatch.setattr(col, "_fila", lambda *a: next(llamadas, None) or real(*a))
    assert col.poner(c, k, i, 3, modo="sumar")["cantidad"] == 8


def test_sumar_que_rebasa_por_una_escritura_concurrente_da_422_sin_cambiar(c, monkeypatch):
    k = col.crear(c, "C")["id"]; i, _ = imp(c)
    col.poner(c, k, i, 9_999)
    real = col._fila; llamadas = iter([dict(real(c, k, i), cantidad=0)])
    monkeypatch.setattr(col, "_fila", lambda *a: next(llamadas, None) or real(*a))
    err(422, col.poner, c, k, i, 2, modo="sumar")
    assert real(c, k, i)["cantidad"] == 9_999


def test_coleccion_borrada_entre_la_comprobacion_y_el_insert_da_404(c, monkeypatch):
    k = col.crear(c, "C")["id"]; i, _ = imp(c)
    real = col._fila
    def borra_y_lee(cc, kk, ii, *lote):
        with cc: cc.execute("DELETE FROM coleccion WHERE id=?", (kk,))
        monkeypatch.setattr(col, "_fila", real); return real(cc, kk, ii, *lote)
    monkeypatch.setattr(col, "_fila", borra_y_lee)
    for modo in ("fijar", "sumar"):
        if modo == "sumar": k = col.crear(c, "D")["id"]; monkeypatch.setattr(col, "_fila", borra_y_lee)
        err(404, col.poner, c, k, i, 1, modo=modo)
    assert not c.execute("SELECT 1 FROM copia").fetchone()


def test_scryfall_en_cache_sin_nombre_da_422(c):
    sid = "0a1b2c3d-0000-4000-8000-000000000002"
    with c: c.execute("INSERT INTO carta_scryfall VALUES (?,?,?,?,?)", (sid, "zzz", "8", json.dumps({"s": "zzz"}), db.ahora()))
    k = col.crear(c, "C")["id"]
    assert "sin nombre" in err(422, col.poner, c, k, scryfall_id=sid, cantidad=1).msg
    assert not c.execute("SELECT 1 FROM impresion WHERE gathers_id=?", (f"sf:{sid}",)).fetchone()


def test_nm_y_lp_de_la_misma_impresion_son_dos_lotes(c):
    k = col.crear(c, "C")["id"]; i, nombre = imp(c)
    col.poner(c, k, i, 2, estado="NM"); col.poner(c, k, i, 1, estado="lp"); col.poner(c, k, i, 1, "etched", "LP", "JA")
    assert [(x["acabado"], x["estado"], x["idioma"], x["cantidad"]) for x in col.copias(c, k)["filas"]] == [
        ("etched", "LP", "ja", 1), ("normal", "LP", "", 1), ("normal", "NM", "", 2)]
    assert inv.own(c)[nombre] == 4   # para own() todos son la misma carta
    assert tuple(c.execute("SELECT cantidad, foil FROM fila_coleccion").fetchone()) == (3, 1)   # etched cuenta como foil solo en la vista
    col.quitar(c, k, i, estado="NM"); assert col.copias(c, k)["total"] == 2


def test_otro_juego_no_entra_en_magic_ni_cambia_la_huella(c, tmp_path):
    from fortuna import cli
    k = col.crear(c, "C")["id"]; i, _ = imp(c); col.poner(c, k, i, 2)
    antes = cli.huella(tmp_path / "f.db")
    with c:
        c.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id,clave) VALUES ('pk:swsh3-136','swsh3','136','Sol Ring','pokemon','swsh3-136','pk:x')")
        c.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego) VALUES ('rb:ogn-011',?,?,'Sol Ring','riftbound')", i.split(":")[1:])
        p = c.execute("INSERT INTO coleccion(nombre,creado,juego) VALUES ('Poké','x','pokemon')").lastrowid
        c.execute("INSERT INTO copia VALUES (?,'pk:swsh3-136','holo','','',5,'x','x')", (p,))
    assert cli.huella(tmp_path / "f.db") == antes   # el mismo nombre y set+número de otro juego no se cruza con Magic
    assert dict(((r[0], r[1]), r[2]) for r in c.execute("SELECT * FROM poseidas_juego")) == {("mtg", imp(c)[1]): 2, ("pokemon", "pk:x"): 5}
    assert inv.own(c, "pokemon") == {"pk:x": 5} and inv.own(c, "riftbound") == {} and inv.own(c) == {imp(c)[1]: 2}   # own() por juego
    with pytest.raises(sqlite3.IntegrityError), c: c.execute("INSERT INTO copia VALUES (?,'rb:ogn-011','normal','','',1,'x','x')", (k,))
    err(422, col.poner, c, k, "rb:ogn-011", 1)
    assert col.importar_csv(c, None, f"{','.join(col.CSV_CAB)}\nC,1,,,,,{i.split(':')[1]},{i.split(':')[2]},,,\n")["copias"] == 1   # set+número: el de Magic
