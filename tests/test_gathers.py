import json, httpx, pytest
from fortuna import db, inventario as inv
from fortuna.gathers import Gathers, GathersInvalido, GathersNoResponde
from tests.gathers_falso import Falso, MAGIC, uid


def cli(f, **kw): return Gathers("http://gathers.test", transport=f.transporte(), **kw)


@pytest.fixture
def con(tmp_path): return db.conectar(tmp_path / "f.db")


def test_679_copias_y_497_impresiones_como_el_csv(con):
    f = Falso(); r = inv.sincronizar_gathers(con, cli(f), MAGIC)
    assert r["copias"] == 794 and r["aviso"] is None
    assert con.execute("SELECT COUNT(DISTINCT impresion_id) FROM fila_coleccion").fetchone()[0] == 418
    own_g = inv.own(con)
    from tests.test_inventario import junto
    con2 = db.conectar(":memory:"); inv.aplicar_csv(con2, inv.parse_csv(junto()))
    assert own_g == inv.own(con2)


def test_paginacion_limit_2_y_count_que_no_cuadra():
    f = Falso(); g = cli(f, limite=2)
    n = len(f.filas["col-bro"]); assert n == 59
    assert len(g.filas("col-bro")) == 59
    pags = [p for p in f.peticiones if "/col-bro/list" in p]
    assert len(pags) == 30  # ceil((59+1)/2): la última página (1 fila) corta el bucle
    with pytest.raises(GathersInvalido):
        cli(Falso(count_extra=1)).filas("col-bro")


def test_want_ignorado_foil_sumado_y_foil_sin_quantity(con):
    f = Falso()
    f.filas["col-bro"] += [dict(id=uid("zzz", "1"), quantity=0, foilQuantity=1, wantQuantity=5, collectionId="col-bro", provider="p", timeAdded="x"),
                           dict(id=uid("zzz", "2"), quantity=0, foilQuantity=0, wantQuantity=5, collectionId="col-bro", provider="p", timeAdded="x")]
    for i, n in ((1, "Carta Z"), (2, "Carta W")):
        f.cartas[uid("zzz", str(i))] = dict(id=uid("zzz", str(i)), name=n, setCode="ZZZ", collectorNumber=str(i), cardIdentifiers={})
    r = inv.sincronizar_gathers(con, cli(f), MAGIC)
    assert r["copias"] == 795  # el foil-solo cuenta 1; want=5 no suma nada
    assert inv.own(con)["Carta Z"] == 1 and "Carta W" not in inv.own(con)
    assert "provisional" in r["aviso"]


def test_riftbound_excluida_por_juego_y_por_lista(con):
    f = Falso()
    r = inv.sincronizar_gathers(con, cli(f), MAGIC + ["col-vnd"])
    assert r["copias"] == 794 and "excluida" in r["aviso"] and not any("col-vnd/list" in p for p in f.peticiones)


def test_uuid_sin_resolver_se_avisa(con):
    f = Falso()
    f.filas["col-bro"].append(dict(id=uid("nada", "1"), quantity=2, foilQuantity=0, wantQuantity=0, collectionId="col-bro", provider="p", timeAdded="x"))
    r = inv.sincronizar_gathers(con, cli(f), MAGIC)
    assert r["copias"] == 794 and "sin resolver" in r["aviso"]


def test_respuesta_invalida_no_aplica_nada(con):
    inv.sincronizar_gathers(con, cli(Falso()), MAGIC)
    f = Falso(); f.filas["col-fin"][3]["quantity"] = -4
    with pytest.raises(GathersInvalido):
        inv.sincronizar_gathers(con, cli(f), MAGIC)
    assert sum(inv.own(con).values()) == 794
    assert con.execute("SELECT estado FROM sincronizacion ORDER BY id DESC LIMIT 1").fetchone()[0] == "error"


def test_timeout_y_vacio_conservan_la_buena(con):
    inv.sincronizar_gathers(con, cli(Falso()), MAGIC)
    f = Falso(); f.caido = True
    with pytest.raises(GathersNoResponde):
        inv.sincronizar_gathers(con, cli(f), MAGIC)
    vacio = Falso()
    for k in MAGIC: vacio.filas[k] = []
    with pytest.raises(inv.SincronizacionInvalida):
        inv.sincronizar_gathers(con, cli(vacio), MAGIC)
    assert sum(inv.own(con).values()) == 794


def test_coleccion_inexistente(con):
    with pytest.raises(GathersInvalido):
        inv.sincronizar_gathers(con, cli(Falso()), ["no-existe"])


def test_juego_desconocido_en_la_lista_se_incluye_con_aviso(con):
    f = Falso(); f.lista[0]["provider"] = "SQLiteRaro"   # no dice magic, pero está en la lista fija
    r = inv.sincronizar_gathers(con, cli(f), MAGIC)
    assert r["copias"] == 794 and "no se reconoce" in r["aviso"]


def test_sincronizacion_vacia_deja_una_sola_fila_de_error(con):
    vacio = Falso()
    for k in MAGIC: vacio.filas[k] = []
    with pytest.raises(inv.SincronizacionInvalida):
        inv.sincronizar_gathers(con, cli(vacio), MAGIC)
    assert con.execute("SELECT COUNT(*) FROM sincronizacion WHERE estado='error'").fetchone()[0] == 1


def test_ids_se_envian_como_parametro_repetido(con):
    f = Falso(); inv.sincronizar_gathers(con, cli(f), MAGIC)
    urls = [u for u in f.peticiones if "/api/mtg/cards" in u]
    assert urls and all("ids=" in u and "%2C" not in u and "," not in u.split("ids=", 1)[1] for u in urls)
    assert any(u.count("ids=") > 1 for u in urls)


def _propia(con):
    from tests.aux_coleccion import poner
    i = con.execute("SELECT gathers_id FROM impresion WHERE gathers_id LIKE 'csv:%' LIMIT 1").fetchone()[0]
    with con: poner(con, "Carpeta", i, 3, 1, origen="propia")
    return i


def test_sincronizar_no_toca_lo_propio_ni_el_csv(con):
    i = _propia(con)
    from tests.test_inventario import junto
    inv.aplicar_csv(con, inv.parse_csv(junto()))
    r = inv.sincronizar_gathers(con, cli(Falso()), MAGIC)
    assert r["copias"] == 794
    assert con.execute("SELECT cantidad, foil FROM fila_coleccion WHERE coleccion_id='Carpeta' AND impresion_id=?", (i,)).fetchone()[:] == (3, 1)
    assert sum(inv.own(con).values()) == 794 * 2 + 4   # GatheRs + CSV + Carpeta: copias físicas distintas
    inv.aplicar_csv(con, inv.parse_csv(junto()))         # reimportar el CSV solo reemplaza la colección 'csv'
    assert sum(inv.own(con).values()) == 794 * 2 + 4


def test_coleccion_que_sale_de_la_lista_pierde_sus_copias(con):
    _propia(con)
    inv.sincronizar_gathers(con, cli(Falso()), MAGIC)
    inv.sincronizar_gathers(con, cli(Falso()), MAGIC[:1])
    q = dict(con.execute("SELECT coleccion_id, SUM(cantidad+foil) FROM fila_coleccion GROUP BY 1").fetchall())
    assert set(q) == {MAGIC[0], "Carpeta"} and q["Carpeta"] == 4


def test_fallo_de_gathers_no_toca_nada(con):
    _propia(con); inv.sincronizar_gathers(con, cli(Falso()), MAGIC)
    antes = sorted(map(tuple, con.execute("SELECT * FROM copia")))
    f = Falso(); f.caido = True
    with pytest.raises(GathersNoResponde): inv.sincronizar_gathers(con, cli(f), MAGIC)
    assert sorted(map(tuple, con.execute("SELECT * FROM copia"))) == antes


def test_id_repetido_en_la_lista_no_duplica_copias(con):
    r = inv.sincronizar_gathers(con, cli(Falso()), MAGIC + MAGIC[:1])
    assert r["copias"] == 794 and sum(inv.own(con).values()) == 794
