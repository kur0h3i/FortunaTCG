"""Poder (0–100) y bracket sugerido de un mazo de Magic. Puro: sin red ni BD. Recibe [(copias, registro de carta)] con la forma de
carta_scryfall (name, tl, cmc, ot, pm, er, gc) y, si los hay, los combos de 2 cartas de Commander Spellbook. Es una ESTIMACIÓN: el bracket
sigue la guía beta de Wizards (Game Changers con el dato de Scryfall, destrucción masiva de tierras, turnos extra, combos de 2 cartas) y
el poder es una suma de 7 partes con pesos fijos. Las regex de removal/drawer/ramp son copia de generador/tags.py (importarlo carga
cards_full.json y los CSV al importarse)."""
import math, re

PESOS = dict(acel=20, curva=15, inter=20, robo=15, tutor=10, calidad=10, gc=10)
NOMBRES = dict(acel="Aceleración", curva="Curva", inter="Interacción", robo="Robo y ventaja", tutor="Tutores", calidad="Calidad de cartas",
               gc="Game Changers y combos")
# objetivos por formato (Commander; Modern); los de 60 cartas usan los de Modern y el resto, los de Commander. Calibrados con 10+10 mazos de prueba (las
# regex cuentan de más: esos tienen 12-23 de interacción y 11-25 de robo) para que un mazo casual afinado quede en 40-55
OBJ = dict(com=dict(ramp=14, curva=(2.6, 4.2), inter=20, robo=20), mod=dict(ramp=8, curva=(2.0, 3.4), inter=16, robo=14))
SESENTA = ("std", "pio", "his", "tim", "leg", "vin", "pau", "bra", "oat")   # formatos de 60 cartas: objetivos de Modern; el resto («otro»), los de Commander
ETIQUETAS = ((80, "muy fuerte"), (60, "fuerte"), (35, "afinado"), (0, "casual"))
# tag de Commander Spellbook -> suelo de bracket (decisión nuestra, como TableCommander; revisable). O/C/E solo avisan; B es ilegal
TAG_BRACKET = {"R": 4, "S": 4, "P": 3}
TAG_NOMBRE = {"R": "Ruthless", "S": "Spicy", "P": "Powerful", "O": "Oddball", "C": "Core", "E": "Exhibition", "B": "Banned"}
# destrucción masiva de tierras que la regex no ve (encadenan, tapan o cambian el maná de las tierras)
MLD = {"Armageddon", "Ravages of War", "Catastrophe", "Ruination", "Sunder", "Jokulhaups", "Obliterate", "Decree of Annihilation", "Impending Disaster",
       "Wildfire", "Destructive Force", "Burning of Xinye", "Winter Orb", "Static Orb", "Rising Waters", "Blood Moon", "Magus of the Moon",
       "Back to Basics", "Hokori, Dust Drinker", "Contamination", "Infernal Darkness", "Epicenter", "Global Ruin", "Boom // Bust", "Death Cloud",
       "Tectonic Break", "Thoughts of Ruin", "Devastation", "Apocalypse", "Upheaval", "Keldon Firebombers", "Numot, the Devastator", "Armageddon Clock"}

_RE_MLD = re.compile(r"destroy all lands|destroy each land|each player sacrifices? (all|a) lands?|exile all lands|return all lands")
_RE_TUTOR = re.compile(r"search your library for (a|an|up to \w+) (?!basic land|land|plains|island|swamp|mountain|forest)[^.]*card")
_RE_REMOVAL = re.compile(r"deals \d+ damage to (any target|target creature|target creature or planeswalker)|destroy target|exile target (creature|nonland|artifact|permanent|nonland permanent)|target creature gets -\d+/-\d+|counter target|return target .* to its owner's hand|doesn't untap|stun counter|can't attack or block|deals damage equal to")
_RE_DRAW = re.compile(r"draw (a|two|three|four|x|that many|another) cards?|draw a card|then draw|cards? for each")
_RE_RAMP = re.compile(r"add \{|search your library for (a|up to two) basic land|treasure|powerstone")
_RE_BARRIDO = re.compile(r"destroy all (creatures|nonland permanents|other creatures|artifacts|enchantments)|exile all (creatures|nonland|other creatures)|all creatures get -|deals \d+ damage to each creature")
_RE_GRATIS = re.compile(r"rather than pay|without paying")


def _ot(c): return (c.get("ot") or "").lower()
def _tipo(c): return (c.get("tl") or "").split(" // ")[0].split("—")[0]
def _tierra(c): return "Land" in _tipo(c)
def _rango(er): return 0.2 if not er else max(0.0, min(1.0, 1 - math.log10(er) / 5))
def _lineal(x, lo, hi): return 1.0 if x <= lo else 0.0 if x >= hi else (hi - x) / (hi - lo)


def senales(c) -> dict:
    """Qué es cada carta, con las mismas reglas para el bracket y para el poder."""
    ot, tierra, nombre = _ot(c), _tierra(c), c.get("name", "")
    return dict(
        gc=bool(c.get("gc")), tierra=tierra,
        mld=bool(_RE_MLD.search(ot)) or nombre in MLD,
        turno="take an extra turn" in ot or "takes an extra turn" in ot,
        tutor=not tierra and bool(_RE_TUTOR.search(ot)),
        # aceleración rápida: no tierra ni criatura, coste ≤ 1 y da maná (Sol Ring fuera, como TableCommander)
        fast=not tierra and "Creature" not in _tipo(c) and (c.get("cmc") or 0) <= 1 and (bool(c.get("pm")) or "add {" in ot) and nombre != "Sol Ring",
        ramp=not tierra and (bool(c.get("pm")) or bool(_RE_RAMP.search(ot))),
        removal=not tierra and bool(_RE_REMOVAL.search(ot)),
        barrido=not tierra and bool(_RE_BARRIDO.search(ot)),
        robo=not tierra and bool(_RE_DRAW.search(ot)),
        gratis="counter target" in ot and bool(_RE_GRATIS.search(ot)))


def combos_en(nombres, combos) -> list:
    """combos: {nombre: [(otra, tag, id)]} -> los de 2 cartas que están enteros en el mazo, sin repetir."""
    out, vistos = [], set()
    for n in sorted(nombres):
        for otra, tag, id_ in combos.get(n, ()):
            if otra in nombres and id_ not in vistos: vistos.add(id_); out.append(dict(cartas=sorted([n, otra]), tag=tag, nombre=TAG_NOMBRE.get(tag, tag), id=id_))
    return out


def analizar(cartas, formato, combos=None, sin_datos=()) -> dict:
    """cartas: [(copias, registro)] de lo que se juega (comandante y principal; sin banquillo). combos: el índice de combos o None si no se
    han descargado. sin_datos: nombres sin registro de Scryfall. El bracket solo se sugiere en Commander (formato 'com')."""
    cs = [(q, c, senales(c)) for q, c in cartas if q > 0]
    def cuenta(k): return sum(q for q, _, s in cs if s[k])
    def nombres(k): return sorted({c["name"] for _, c, s in cs if s[k]})
    o = OBJ.get(formato) or OBJ["mod" if formato in SESENTA else "com"]; avisos = []
    jugables = [(q, c) for q, c, s in cs if not s["tierra"]]
    nq = sum(q for q, _ in jugables)
    media = sum(q * (c.get("cmc") or 0) for q, c in jugables) / nq if nq else None
    hallados = combos_en({c["name"] for _, c, _ in cs}, combos) if combos is not None else []
    rs = [x for x in hallados if x["tag"] in ("R", "S")]; pw = [x for x in hallados if x["tag"] == "P"]
    gc, tut, fast = nombres("gc"), cuenta("tutor"), cuenta("fast")
    p = dict(
        acel=min(1, cuenta("ramp") / o["ramp"]) * .6 + min(1, fast / 4) * .4,
        curva=_lineal(media, *o["curva"]) if media is not None else 0,
        inter=min(1, cuenta("removal") / o["inter"] + (.1 if cuenta("barrido") else 0)),
        robo=min(1, cuenta("robo") / o["robo"]),
        tutor=min(1, tut / 5),
        calidad=sum(q * _rango(c.get("er")) for q, c, s in cs if c.get("name")) / sum(q for q, _, _ in cs) if cs else 0,
        gc=min(1, .2 * len(gc) + .4 * len(rs) + .25 * len(pw)))
    partes = [dict(k=k, nombre=NOMBRES[k], peso=w, valor=round(p[k] * w, 1)) for k, w in PESOS.items()]
    poder = round(sum(x["valor"] for x in partes)) if cs else 0
    br, motivos = None, []
    if formato == "com" and cs:
        def suelo(b, regla, cs_):
            if cs_: motivos.append(dict(bracket=b, regla=regla, cartas=cs_))
            return b if cs_ else 2
        xt, gratis = nombres("turno"), nombres("gratis")
        fastn = nombres("fast")
        br = max(2,
                 suelo(4 if len(gc) >= 4 else 3, f"Game Changers ({len(gc)})", gc),
                 suelo(4, "Destrucción masiva de tierras", nombres("mld")),
                 suelo(4 if len(xt) >= 3 else 3, f"Turnos extra ({len(xt)})", xt if len(xt) >= 2 else []),
                 suelo(4 if fast >= 6 else 3, f"Aceleración rápida ({fast})", fastn if fast >= 4 else []),
                 suelo(3, "Contrahechizos gratis", gratis),
                 *(suelo(TAG_BRACKET[x["tag"]], "Combo " + x["nombre"], [" + ".join(x["cartas"])]) for x in rs + pw))
        motivos.sort(key=lambda m: -m["bracket"])
        if combos is None: avisos.append("Sin datos de combos: el bracket puede ser mayor.")
        if poder >= 70 and br == 2: avisos.append("Fuerte para Bracket 2: coméntalo en la mesa.")
        if poder < 30 and br == 4: avisos.append("Bracket 4 con poco poder: lo sube " + motivos[0]["regla"].lower() + ".")
        if any(x["tag"] == "B" for x in hallados): avisos.append("Lleva un combo con cartas prohibidas en Commander.")
    if sin_datos: avisos.append(f"{len(sin_datos)} cartas sin datos de Scryfall: el resultado puede subir.")
    return dict(poder=poder, etiqueta=next(e for u, e in ETIQUETAS if poder >= u), partes=partes, bracket=br, motivos=motivos,
                gc=gc, combos=hallados, avisos=avisos, sin_datos=sorted(sin_datos)[:20], con_combos=combos is not None,
                info=dict(tutores=tut, turnos=cuenta("turno"), fast=fast, media=None if media is None else round(media, 2)))
