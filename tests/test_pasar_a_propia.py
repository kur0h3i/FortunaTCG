"""cli pasar-a-propia: simular no cambia nada; el corte deja la huella igual (salvo el origen), trae deseos, compras y
timeadded de una copia de storage.db, renombra la Precons de GatheRs (borrando una propia vacía), pasa las operaciones a
'interno' (se deshacen sin red); --revertir lo deshace; un nombre que choca aborta sin tocar nada."""
import json
import pytest
from fortuna import cli, coleccion as col, db, inventario as inv, pasar
from tests.gathers_falso import storage_db
from tests.test_api import post
from tests.test_operaciones import bd, conf, montar, prev


@pytest.fixture
def cl(tmp_path):
    c = montar(tmp_path); p = prev(c).json(); assert conf(c, p["token"]).status_code == 200
    assert post(c, "/api/sincronizar").status_code == 200
    c.op = p["id"]; yield c; c.__exit__(None, None, None)


def gdb(cl):
    filas = cl.gf.filas; u1, u2 = filas["col-bro"][0]["id"], filas["col-fin"][0]["id"]
    ruta = cl.tmp / "storage.db"
    storage_db(ruta, cl.gf, quiero={u1: 2, u2: 1},
               compras=[("col-bro", u1, 2, 1, 1.5, 12.3, "2025-03-04 10:00:00"), ("col-fin", u2, 1, 0, 0.99, None, "2025-05-06"),
                        ("col-bro", "no-la-conozco", 1, 0, 1.0, None, "2025-01-01"),
                        ("col-vnd", "rift", 1, 0, 9.0, None, "2025-01-01")])   # Riftbound: no se pasa
    return str(ruta)


def foto(cl):
    h = cli.huella(cl.tmp / "f.db", ampliada=True); h.pop("escrituras"); return h


def test_simular_corte_y_revertir(cl):
    c = bd(cl); vacia = col.crear(c, "Precons")["id"]                                         # una «Precons» propia vacía (de antes)
    antes, ruta = foto(cl), gdb(cl)
    s = pasar.pasar(c, gathers_db=ruta, simular=True)
    assert foto(cl) == antes and s["simulado"] and s["deseos"] == 3 and s["compras"] == 3 and s["coste"] == 2 * 150 + 1230 + 99
    assert s["sin_emparejar"] == ["no-la-conozco"] and s["precons_vacia_borrada"] and s["escrituras"] == 1
    assert {k["nombre"]: k["nuevo"] for k in s["colecciones"]}["col-precons"] == "Precons"
    r = pasar.pasar(c, gathers_db=ruta, moneda="EUR")
    d = foto(cl)
    assert {k: d[k] for k in ("own", "estados", "lotes")} == {k: antes[k] for k in ("own", "estados", "lotes")}
    assert d["copias"] == {("Precons" if k == "col-precons" else k): v for k, v in antes["copias"].items()}         # solo cambia el nombre de Precons
    assert d["deseos"] == [2, 3] and d["compras"] == [["EUR", 3, 2 * 150 + 1230 + 99]]
    assert c.execute("SELECT COUNT(*) FROM coleccion WHERE origen='gathers'").fetchone()[0] == 0 and not c.execute("SELECT 1 FROM coleccion WHERE id=?", (vacia,)).fetchone()
    assert c.execute("SELECT creado FROM coleccion WHERE nombre='col-bro'").fetchone()[0].startswith("2025-01")    # timeadded más antiguo
    assert {x["nota"] for x in c.execute("SELECT nota FROM deseo")} == {"de GatheRs: col-bro", "de GatheRs: col-fin"}
    assert json.loads(c.execute("SELECT plan FROM escritura").fetchone()[0])["destino"] == "interno"
    with pytest.raises(pasar.PasarError, match="revertir"): pasar.pasar(c)
    r = post(cl, "/api/sincronizar"); assert r.status_code == 502 and "pasar-a-propia" in r.json()["error"] and foto(cl)["own"] == antes["own"]
    # vuelta atrás: todo como antes (la Precons propia vacía se recrea, sin cartas)
    v = pasar.revertir(c); assert (v["deseos"], v["compras"], v["escrituras"]) == (2, 3, 1)
    d = foto(cl); assert {k: d[k] for k in d if k != "copias"} == {k: antes[k] for k in antes if k != "copias"}
    assert c.execute("SELECT COUNT(*) FROM coleccion WHERE origen='gathers'").fetchone()[0] == 5
    assert json.loads(c.execute("SELECT plan FROM escritura").fetchone()[0])["destino"] == "gathers"
    with pytest.raises(pasar.PasarError): pasar.revertir(c)


def test_tras_el_corte_se_deshace_sin_red(cl):
    pasar.pasar(bd(cl)); cl.app.state.escritura = False                                     # sin GatheRs: destino interno
    n = sum(inv.own(bd(cl)).values())
    r = post(cl, f"/api/precons/operaciones/{cl.op}/deshacer"); assert r.status_code == 200, r.text
    assert sum(inv.own(bd(cl)).values()) == n - 100
    assert not any(e[1].endswith("/delete") for e in cl.gf.escrituras)                          # GatheRs no se tocó


def test_un_nombre_que_choca_aborta(cl, tmp_path):
    c = bd(cl)
    with c: k = c.execute("INSERT INTO coleccion(nombre,origen,creado) VALUES ('col-bro','propia','x')").lastrowid   # (col.crear no lo deja hacer)
    col.poner(c, k, impresion_id=cl.gf.filas["col-bro"][0]["id"], cantidad=1)
    antes = foto(cl)
    with pytest.raises(pasar.PasarError, match="col-bro"): pasar.pasar(c)
    assert foto(cl) == antes and not c.execute("SELECT 1 FROM ajuste WHERE clave='pasar_a_propia'").fetchone()
    with pytest.raises(pasar.PasarError, match="riftbound"): pasar.pasar(c, juego="riftbound")


def test_cli(cl, capsys):
    ruta = str(cl.tmp / "f.db")
    assert cli.pasar_a_propia(["--simular"], ruta) == 0 and json.loads(capsys.readouterr().out)["sin_gathers_db"]
    assert cli.pasar_a_propia(["--gathers-db", str(cl.tmp / "no.db")], ruta) == 1
    assert cli.pasar_a_propia(["--moneda", "gbp"], ruta) == 1 and "abortado" in capsys.readouterr().err
    assert cli.pasar_a_propia([], ruta) == 0 and cli.pasar_a_propia(["--revertir"], ruta) == 0


def test_revertir_no_borra_lo_nuevo_con_un_id_reutilizado(cl):
    from fortuna import compras as cp, deseos as ds
    c = bd(cl); pasar.pasar(c, gathers_db=gdb(cl))
    d = c.execute("SELECT MAX(id) FROM deseo").fetchone()[0]; k = c.execute("SELECT MAX(id) FROM compra").fetchone()[0]
    ds.borrar(c, d); cp.borrar(c, k)                                                           # se borra lo último traído de GatheRs...
    u = cl.gf.filas["col-bro"][0]["id"]; kid = c.execute("SELECT id FROM coleccion WHERE nombre='col-bro'").fetchone()[0]
    assert ds.anadir(c, "Carta Nueva")["id"] == d                                               # ...y lo nuevo toma el mismo id
    col.poner(c, kid, impresion_id=u, cantidad=1, modo="sumar", precio_unidad=500, moneda="EUR")
    assert c.execute("SELECT MAX(id) FROM compra").fetchone()[0] == k
    pasar.revertir(c)
    assert [tuple(r) for r in c.execute("SELECT nombre FROM deseo")] == [("Carta Nueva",)]
    assert [tuple(r) for r in c.execute("SELECT id, precio_unidad, origen FROM compra")] == [(k, 500, "alta")]
