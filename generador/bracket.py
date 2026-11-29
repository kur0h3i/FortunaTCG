"""Bracket de Commander (extraído de com_final.py). Puro: recibe registros de carta con la forma de cards_full (+ gc)."""
import re


def _ot(c): return c["ot"].lower()
def _es_tierra(c): return "Land" in c["tl"].split(" // ")[0].split("—")[0]


def bracket(cartas):
    """cartas: registros de las cartas del mazo (con comandante). Devuelve (br, flags). Bracket 2 = cero Game Changers,
    sin destrucción masiva de tierras y como mucho 1 turno extra (heurística, salvo gc que es de Scryfall). Los buscadores (tut) solo informan:
    desde el 21-10-2025 Wizards no los limita (los eficientes ya son Game Changers)."""
    gc = [c["name"] for c in cartas if c.get("gc")]
    xt = [c["name"] for c in cartas if "extra turn" in _ot(c)]
    mld = [c["name"] for c in cartas if re.search(r"destroy all lands|destroy each land|each player sacrifices? (all|a) lands?", _ot(c))]
    tut = [c["name"] for c in cartas if re.search(r"search your library for (a|an|up to \w+) (?!basic land|land|plains|island|swamp|mountain|forest)[^.]*card", _ot(c)) and not _es_tierra(c)]
    br = 2 if not gc and not mld and len(xt) <= 1 else 3
    return br, dict(gc=gc, xt=xt, mld=mld, tut=tut)
