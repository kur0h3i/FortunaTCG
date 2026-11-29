"""P1, Pokémon: lista en formato PTCG Live y reglas de construcción del reglamento (60 exactas, 4 por nombre salvo Energía Básica,
al menos 1 Básico, 1 ACE SPEC, 1 Radiante); la legalidad por formato es un dato por confirmar y solo avisa."""
import pytest
from fortuna.juegos import pokemon as pk

LISTA = """Pokémon: 12
4 Charmander SVI 26
3 Charmeleon SVI 27
3 Charizard ex OBF 125
1 Radiant Charizard CRZ 20
1 Pidgey MEW 16

Trainer: 36
4 Iono PAF 80
4 Ultra Ball SVI 196
4 Nest Ball SVI 181
4 Rare Candy SVI 191
4 Boss's Orders PAL 172
4 Professor's Research SVI 189
4 Super Rod PAL 188
4 Switch SVI 194
3 Arven SVI 166
1 Prime Catcher TEF 157

Energy: 12
12 Basic {R} Energy SVE 2

Total Cards: 60"""

FICHAS = {"Charmander": dict(cat="Pokemon", fase="Basic", reg="G"), "Charmeleon": dict(cat="Pokemon", fase="Stage1", reg="H"),
          "Charizard ex": dict(cat="Pokemon", fase="Stage2", reg="J"), "Radiant Charizard": dict(cat="Pokemon", fase="Basic", reg="K"),
          "Pidgey": dict(cat="Pokemon", fase="Basic", reg="I"), "Prime Catcher": dict(cat="Trainer", tt="Ace Spec", reg="H"),
          "Basic {R} Energy": dict(cat="Energy", et="Normal")}


def lineas(txt=LISTA, fichas=True, **cambios):
    """La lista con la ficha de cada carta (las de entrenador sin ficha concreta: Item, marca H); cambios = {nombre: copias}."""
    out = [dict(x, datos=FICHAS.get(x["nombre"], dict(cat="Trainer", tt="Item", reg="H")) if fichas else None) for x in pk.parse_ptcgl(txt)]
    return [dict(x, n=cambios.get(x["nombre"], x["n"])) for x in out if cambios.get(x["nombre"], 1)]


def errores(xs, formato=None): return pk.validar(xs, formato)["errores"]


def test_parse_ptcgl():
    xs = pk.parse_ptcgl(LISTA)
    assert xs[0] == dict(n=4, nombre="Charmander", set="SVI", num="26", sec="pokemon") and len(xs) == 16 and sum(x["n"] for x in xs) == 60
    assert xs[3]["nombre"] == "Radiant Charizard" and xs[-1] == dict(n=12, nombre="Basic {R} Energy", set="SVE", num="2", sec="energy")
    assert pk.parse_ptcgl("Entrenador: 4\n4 Iono\n2 Arceus VSTAR BRS 123\n1 Pikachu PR-SV 101") == [
        dict(n=4, nombre="Iono", set=None, num=None, sec="trainer"), dict(n=2, nombre="Arceus VSTAR", set="BRS", num="123", sec="trainer"),
        dict(n=1, nombre="Pikachu", set="PR-SV", num="101", sec="trainer")]
    for malo, linea in (("4 Iono PAF 80\nIono", 2), ("0 Iono", 1), ("99 Iono", 1)):
        with pytest.raises(pk.ListaInvalida, match=f"línea {linea}"): pk.parse_ptcgl(malo)
    with pytest.raises(pk.ListaInvalida): pk.parse_ptcgl("\nTotal Cards: 0\n")


def test_mazo_legal():
    assert pk.validar(lineas()) == dict(errores=[], avisos=[])


def test_sesenta_exactas():
    assert errores(lineas(Pidgey=0)) == ["el mazo tiene 59 cartas: tienen que ser exactamente 60"]
    assert errores(lineas(Pidgey=2)) == ["el mazo tiene 61 cartas: tienen que ser exactamente 60"]


def test_cuatro_copias_por_nombre_salvo_energia_basica():
    assert errores(lineas(Arven=5, Pidgey=0, **{"Prime Catcher": 0})) == ["Arven: 5 copias (máximo 4 por nombre, salvo Energía Básica)"]
    xs = lineas(Arven=0, **{"Prime Catcher": 0, "Basic {R} Energy": 16})
    assert errores(xs) == []                                                            # 16 Energías Básicas: sin límite
    dos = lineas(Pidgey=0, Charmander=3) + [dict(n=2, nombre="Charmander", set="MEW", num="4", datos=dict(cat="Pokemon", fase="Basic"))]
    assert errores(dos) == ["Charmander: 5 copias (máximo 4 por nombre, salvo Energía Básica)"]   # el nombre, no la edición ni la clave
    especial = lineas(**{"Basic {R} Energy": 7}) + [dict(n=5, nombre="Double Turbo Energy", datos=dict(cat="Energy", et="Special"))]
    assert errores(especial) == ["Double Turbo Energy: 5 copias (máximo 4 por nombre, salvo Energía Básica)"]
    sin_ficha = lineas(**{"Basic {R} Energy": 0}) + [dict(n=12, nombre="Energía Fuego", datos=None)]
    assert errores(sin_ficha) == []                                                     # sin ficha: por el nombre


def test_al_menos_un_basico():
    xs = [dict(x, datos=dict(x["datos"], fase="Stage1")) if (x["datos"] or {}).get("fase") == "Basic" else x for x in lineas()]
    assert errores(xs) == ["tiene que haber al menos 1 Pokémon Básico"]
    assert errores([dict(x, datos=dict(x["datos"], fase="Básico")) if x["nombre"] == "Pidgey" else x for x in xs]) == []   # ficha en español


def test_un_ace_spec_y_un_radiante():
    xs = lineas(Arven=2) + [dict(n=1, nombre="Master Ball", datos=dict(cat="Trainer", tt="ACE SPEC"))]
    assert errores(xs) == ["solo puede haber 1 carta ACE SPEC (hay 2)"]
    xs = lineas(Arven=2) + [dict(n=1, nombre="Greninja Radiante", datos=dict(cat="Pokemon", fase="Basic"))]
    assert errores(xs) == ["solo puede haber 1 Pokémon Radiante (hay 2)"]


def test_sin_ficha_avisa_y_no_bloquea():
    r = pk.validar(lineas(fichas=False))
    assert r["errores"] == [] and r["avisos"][0].startswith("16 cartas sin ficha de TCGdex")


def test_legalidad_por_formato_solo_avisa_y_es_dato_por_confirmar():
    assert pk.LEGALIDAD["std"]["estado"] == "por confirmar" and pk.LEGALIDAD["std"]["leido"]
    r = pk.validar(lineas(), "std")
    assert r["errores"] == [] and len(r["avisos"]) == 1 and "Charmander" in r["avisos"][0] and "por confirmar" in r["avisos"][0]
    assert pk.validar(lineas(), "exp") == dict(errores=[], avisos=[])                 # Expandido: no se comprueba


def test_ficha_guarda_tipo_de_entrenador_y_de_energia():
    d = pk._detalle(dict(id="sv05-140", name="Prime Catcher", category="Trainer", trainerType="Ace Spec"), "en")["datos"]
    assert (d["tt"], d["et"]) == ("Ace Spec", None)
    assert pk._detalle(dict(id="sve-2", name="Fire Energy", category="Energy", energyType="Normal"), "en")["datos"]["et"] == "Normal"
    assert {"Basic {R} Energy", "Fire Energy", "Energía Fuego"} <= pk.basicas
