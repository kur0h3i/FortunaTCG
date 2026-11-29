"""R0, Riftbound: reglas de construcción (validar) sobre cartas con la forma de Riftcodex pasadas por _carta, como en el catálogo."""
from fortuna.juegos import riftbound as rb
from tests.test_riftbound import carta


def rc(i, nombre, tipo, dom, st=None, **extra):
    x = carta(f"r{i}", f"ogn-{i:03d}-298", nombre, i, 9000 + i, classification=dict(type=tipo, supertype=st, rarity="Common", domain=dom), **extra)
    return rb._carta(x)["datos"]


LEY = rc(1, "Jinx - Loose Cannon", "Legend", ["Fury", "Chaos"])
CAMPEON = rc(2, "Jinx - Demolitionist", "Unit", ["Chaos"], "Champion")
UNIDADES = [rc(10 + k, f"Unidad {k}", "Unit", ["Fury" if k % 2 else "Chaos"]) for k in range(13)]
EQUIPO = rc(30, "Equipo", "Gear", ["Colorless"])
CAMPOS = [rc(40 + k, f"Campo {k}", "Battlefield", ["Colorless"]) for k in range(3)]
FURIA, CAOS = rc(50, "Fury Rune", "Rune", ["Fury"], "Basic"), rc(51, "Chaos Rune", "Rune", ["Chaos"], "Basic")


def mazo(**cambios):
    """1 Leyenda + 3 Campeón + 13×3 unidades + 1 equipo (43) + 3 campos + 6/6 runas: legal. cambios sustituye una parte."""
    partes = dict(ley=[(1, LEY)], campeon=[(3, CAMPEON)], unidades=[(3, u) for u in UNIDADES] + [(1, EQUIPO)],
                  campos=[(1, b) for b in CAMPOS], runas=[(6, FURIA), (6, CAOS)]) | cambios
    return [x for v in partes.values() for x in v]


def errores(**cambios): return rb.validar(mazo(**cambios))["errores"]


def test_carta_guarda_supertipo_tags_y_coste():
    d = rb._carta(carta("x", "ogn-002-298", "Jinx - Demolitionist", 2, 1, classification=dict(type="Unit", supertype="Champion", domain=["Chaos"]),
                        tags=["Jinx", 3, "Zaun"], attributes=dict(energy=5, might=4, power="x")))["datos"]
    assert (d["st"], d["tg"], d["en"], d["mi"], d["po"]) == ("Champion", ["Jinx", "Zaun"], 5, 4, None) and rb.VERSION_CATALOGO == "4"
    assert FURIA["st"] == "Basic" and FURIA["name"] in rb.basicas


def test_mazo_legal():
    assert rb.validar(mazo()) == dict(errores=[], avisos=[])
    assert errores(runas=[(8, FURIA), (4, CAOS)]) == [] and errores(runas=[(12, FURIA)]) == []   # cualquier reparto: las runas no tienen tope de copias


def test_una_leyenda():
    assert errores(ley=[]) == ["tiene que haber 1 Leyenda (hay 0)"]
    assert errores(ley=[(2, LEY)])[0] == "tiene que haber 1 Leyenda (hay 2)"


def test_campeon_con_el_nombre_de_la_leyenda_dentro_de_los_40():
    vi = rc(3, "Vi - Brawler", "Unit", ["Fury"], "Champion")
    assert errores(campeon=[(3, vi)]) == ["falta el Campeón elegido: una unidad Campeón con el nombre de la Leyenda (Jinx - Loose Cannon)"]
    assert errores(campeon=[(3, rc(4, "Jinx - Demolitionist", "Unit", ["Chaos"]))])[0].startswith("falta el Campeón")   # sin supertipo Champion
    assert errores(unidades=[(3, u) for u in UNIDADES[:12]]) == ["el mazo tiene 39 cartas: mínimo 40 (con el Campeón)"]   # 36 + 3 del Campeón


def test_doce_runas_de_los_dominios_de_la_leyenda():
    assert errores(runas=[(6, FURIA), (5, CAOS)]) == ["tiene que haber 12 runas (hay 11)"]
    mente = rc(52, "Mind Rune", "Rune", ["Mind"], "Basic")
    assert errores(runas=[(6, FURIA), (6, mente)]) == ["Mind Rune: de un dominio que no es de la Leyenda (Chaos, Fury)"]


def test_tres_campos_de_batalla_distintos():
    assert errores(campos=[(1, b) for b in CAMPOS[:2]]) == ["tiene que haber 3 campos de batalla con nombres distintos"]
    assert errores(campos=[(2, CAMPOS[0]), (1, CAMPOS[1])]) == ["tiene que haber 3 campos de batalla con nombres distintos"]


def test_tres_copias_y_las_variantes_cuentan_juntas():
    alt = rc(60, "Unidad 1 (Alternate Art)", "Unit", ["Fury"], alt=True)
    assert errores(unidades=[(3, u) for u in UNIDADES] + [(1, alt)]) == ["Unidad 1: 4 copias (máximo 3)"]
    assert errores(campeon=[(4, CAMPEON)]) == ["Jinx - Demolitionist: 4 copias (máximo 3)"]   # el Campeón también cuenta


def test_dominios_de_la_leyenda_o_incoloras():
    ajena = rc(61, "Ajena", "Spell", ["Mind", "Fury"])
    assert errores(unidades=[(3, u) for u in UNIDADES] + [(1, ajena)]) == ["Ajena: de un dominio que no es de la Leyenda (Chaos, Fury)"]


def test_sin_tipo_avisa():
    rara = dict(name="Rara", dom=[])
    assert rb.validar(mazo(unidades=[(3, u) for u in UNIDADES] + [(1, rara)]))["avisos"] == ["cartas sin tipo en el catálogo: Rara"]
