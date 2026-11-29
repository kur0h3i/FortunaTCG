import sys
from fortuna import db, mazos
from fortuna.mazos import validar_mazo, BAS


def test_import_20_mazos_e_idempotente(tmp_path):
    c = db.conectar(tmp_path / "f.db")
    assert mazos.importar_demo(c) == 20
    assert mazos.importar_demo(c) == 0
    q = lambda f: c.execute("SELECT COUNT(*) FROM mazo WHERE formato=?", (f,)).fetchone()[0]
    assert (q("mod"), q("com")) == (10, 10)
    for r in c.execute("SELECT id,formato FROM mazo"):
        n = sum(mazos.cartas_de(c, r["id"]).values())
        assert n == (60 if r["formato"] == "mod" else 100), r["id"]
    com = c.execute("SELECT COUNT(*) FROM mazo_carta WHERE es_comandante=1").fetchone()[0]
    assert com == 10


def test_validar_mazo_detecta_problemas():
    info = {"X": {"ci": "U", "lg": {"mod": "banned"}}}
    probs, _ = validar_mazo("t", "Modern", "5 X\n55 Island", info, {"X": 1})
    tipos = {p[1] for p in probs}
    assert {"NO TIENES suficientes", "copias", "no legal mod"} <= tipos
    assert BAS == {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}   # Wastes: básica de los mazos incoloros de Generar


def test_validar_mazo_tamano_minimo_y_restringidas():
    info = {"X": {"ci": "U", "lg": {"vin": "restricted", "leg": "banned"}}, "Y": {"ci": "U", "lg": {}}}   # Y: caché sin estos formatos, no se marca
    assert validar_mazo("t", "Vintage", "1 X\n1 Y\n60 Island", info, {"X": 9, "Y": 9})[0] == []
    probs = {p[1] for p in validar_mazo("t", "Vintage", "2 X\n58 Island", info, {"X": 9})[0]}
    assert probs == {"restringida"}
    assert {p[1] for p in validar_mazo("t", "Legacy", "1 X\n50 Island", info, {"X": 9})[0]} == {"tamaño", "no legal leg"}
