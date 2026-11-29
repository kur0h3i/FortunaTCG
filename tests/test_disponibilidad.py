from collections import Counter
from fortuna import db, mazos as mz, inventario as inv
from fortuna.disponibilidad import Mazo, calcular, disputadas, ficha


def M(id, cartas, construido=False): return Mazo(id, cartas, construido)


def test_20_mazos_construibles_con_0_construidos(tmp_path):
    from tests.test_inventario import junto
    c = db.conectar(tmp_path / "f.db"); mz.importar_demo(c)
    inv.aplicar_csv(c, inv.parse_csv(junto()))
    own = inv.own(c)
    lista = [M(r["id"], mz.cartas_de(c, r["id"])) for r in c.execute("SELECT id FROM mazo")]
    res = calcular(own, lista)
    assert len(lista) == 20 and {e.estado for e in res.estados.values()} == {"construible"}
    assert res.libre["Traxos, Scourge of Kroog"] == own["Traxos, Scourge of Kroog"]


def test_casi_con_una_carta_distinta_aunque_sean_2_copias():
    own = Counter(A=1, B=5)
    a = M("a", {"A": 1, "B": 1}, True); b = M("b", {"A": 2, "B": 1})
    e = calcular(own, [a, b]).estados["b"]
    assert e.estado == "casi" and e.falta == [dict(nombre="A", necesito=2, libres=0, tengo=1, en_uso=[("a", 1)])]


def test_tres_casi_cuatro_bloqueado():
    own = Counter()
    assert calcular(own, [M("x", {"A": 1, "B": 1, "C": 1})]).estados["x"].estado == "casi"
    assert calcular(own, [M("x", {"A": 1, "B": 1, "C": 1, "D": 1})]).estados["x"].estado == "bloqueado"


def test_basicas_nunca_faltan_ni_cuentan():
    r = calcular(Counter(), [M("a", {"Island": 30}, True), M("b", {"Island": 30})])
    assert r.estados["b"].estado == "construible" and r.estados["a"].estado == "ok" and not r.usado


def test_carta_ausente_es_falta_con_libres_0():
    e = calcular(Counter(), [M("x", {"Z": 1})]).estados["x"]
    assert e.estado == "casi" and e.falta[0]["tengo"] == 0 and e.falta[0]["libres"] == 0


def test_conflicto_confirmado_ambos_inconsistentes_y_desmarcar():
    own = Counter(A=1)
    a, b = M("a", {"A": 1}), M("b", {"A": 1})
    r = calcular(own, [a, b]); a.construido = True
    r = calcular(own, [a, b])
    assert [d["nombre"] for d in disputadas(r, b)] == ["A"] and disputadas(r, b)[0]["en_uso"] == [("a", 1)]
    b.construido = True
    r = calcular(own, [a, b])
    assert r.estados["a"].estado == r.estados["b"].estado == "inconsistente"
    assert r.estados["a"].detalle[0]["usuarios"] == [("a", 1), ("b", 1)]
    b.construido = False
    r = calcular(own, [a, b])
    assert r.estados["a"].estado == "ok" and r.libre["A"] == 0 and r.estados["b"].estado == "casi"


def test_inventario_baja_inconsistente_sin_borrar_y_vuelve():
    a = M("a", {"A": 2}, True)
    assert calcular(Counter(A=2), [a]).estados["a"].estado == "ok"
    assert calcular(Counter(A=1), [a]).estados["a"].estado == "inconsistente"
    assert calcular(Counter(A=2), [a]).estados["a"].estado == "ok"


def test_ficha_nombre_no_impresion():
    own = Counter({"X": 2})
    r = calcular(own, [M("a", {"X": 1}, True)])
    f = ficha("X", own, r, {"FIN": 1, "FCA": 1})
    assert f["tengo"] == 2 and f["libres"] == 1 and f["en_uso"] == [("a", 1)]
    assert ficha("Island", own, r, {})["basica"]


def test_basicas_por_juego():
    """Cada juego pasa sus básicas (Riftbound: las runas): no se poseen y no cuentan; por defecto, las de Magic."""
    from fortuna.juegos import riftbound as rb
    m = M("r", {"Fury Rune": 6, "Mind Rune": 6, "Jinx": 1})
    res = calcular(Counter(Jinx=1), [m], rb.basicas)
    assert res.estados["r"].estado == "construible" and "Fury Rune" not in res.libre and disputadas(res, m, basicas=rb.basicas) == []
    assert calcular(Counter(Jinx=1), [m]).estados["r"].estado == "casi"                       # con las básicas de Magic, las runas faltan
    assert ficha("Mind Rune", Counter(), res, {}, rb.basicas)["basica"] is True
