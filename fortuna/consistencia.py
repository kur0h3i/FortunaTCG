"""Consistencia de un mazo de Magic: maná tipo Karsten, mano inicial y mulligan, tierras a tiempo, legalidad y precio. Puro: sin red
ni BD. Recibe {nombre: copias} y los registros de carta_scryfall (name, tl, mc, cmc, pm, ot, lg). Es una ESTIMACIÓN: hipergeométrica
exacta con math.comb (no la tabla de Karsten, que además simula mulligans y por eso pide ~1 fuente más), empezando tú (lo más exigente)
y suponiendo que llevas las tierras a tiempo. Objetivo: 90 % de poder lanzar cada hechizo en el turno igual a su coste."""
import re
from math import comb

OBJETIVO, JUSTO = 0.90, 0.80
COLORES = "WUBRG"
NOMBRE_COLOR = dict(W="blanco", U="azul", B="negro", R="rojo", G="verde")
BASICAS = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G", "Wastes": ""}
BASICAS.update({"Snow-Covered " + k: v for k, v in BASICAS.items()})
TIPO_COLOR = {"plains": "W", "island": "U", "swamp": "B", "mountain": "R", "forest": "G"}
# Los formatos de Magic (de aquí salen precons.TAMANO, juegos/mtg.formatos y el «legal en» de la lista): nombre, tamaño mínimo (o
# exacto), copias máximas. Brawl es el de 60 cartas (Scryfall «standardbrawl»); Brawl, Commander y Oathbreaker llevan zona de mando.
FORMATOS = {"std": ("Standard", 60, False, 4), "mod": ("Modern", 60, False, 4), "pio": ("Pioneer", 60, False, 4), "pau": ("Pauper", 60, False, 4),
            "com": ("Commander", 100, True, 1), "bra": ("Brawl", 60, True, 1), "oat": ("Oathbreaker", 60, True, 1),
            "leg": ("Legacy", 60, False, 4), "vin": ("Vintage", 60, False, 4), "his": ("Historic", 60, False, 4), "tim": ("Timeless", 60, False, 4)}
MANDO = ("com", "bra", "oat")
_RE_SIMBOLO = re.compile(r"\{([WUBRG])\}")
# fetchlands y tierras que buscan: «search your library for a Plains or Island card», «… for a basic land card»
_RE_BUSCA = re.compile(r"search your library for an? ((?:basic )?(?:land|plains|island|swamp|mountain|forest)(?:(?:,| or|, or) (?:plains|island|swamp|mountain|forest))*) card")


def _tipo(c): return (c.get("tl") or "").split(" // ")[0].split("—")[0]
def _es_tierra(n, c): return n in BASICAS or "Land" in _tipo(c or {})


def _hiper(N, K, n, lo, hi=None) -> float:
    """P(lo ≤ X ≤ hi) con X = éxitos al robar n de N cartas con K éxitos."""
    n = min(n, N); hi = n if hi is None else hi
    return sum(comb(K, x) * comb(N - K, n - x) for x in range(max(0, lo), min(K, hi) + 1)) / comb(N, n) if N > 0 else 0.0


def p_lanzar(N, L, S, k, t, empiezas=True) -> float:
    """P(tener ≥ k fuentes del color | tienes ≥ t tierras) entre las 7+t−1 cartas vistas en el turno t (empezando tú): hipergeométrica
    multivariante con fuentes del color (S), otras tierras (L−S) y hechizos (N−L)."""
    n = min(N, 7 + t - (1 if empiezas else 0)); S = min(S, L); num = den = 0
    for l in range(t, min(L, n) + 1):
        for s in range(0, min(S, l) + 1):
            w = comb(S, s) * comb(L - S, l - s) * comb(N - L, n - l); den += w
            if s >= k: num += w
    return num / den if den else 0.0


def necesarias(N, L, k, t, objetivo=OBJETIVO):
    """Fuentes mínimas para llegar al objetivo; None si ni con todas las tierras del color se llega."""
    return next((S for S in range(L + 1) if p_lanzar(N, L, S, k, t) >= objetivo), None)


def p_mano(N, L) -> dict:
    """Mano de 7 con 2–5 tierras; quedarte tras un mulligan (London: robas 7 y pones 1 abajo, vale con 2–6 de 7); 3.ª y 4.ª tierra
    en su turno empezando tú (9 y 10 cartas vistas)."""
    p7 = _hiper(N, L, 7, 2, 5)
    return dict(p_mano7=p7, p_mulligan=p7 + (1 - p7) * _hiper(N, L, 7, 2, 6), p_tierra3=_hiper(N, L, 9, 3), p_tierra4=_hiper(N, L, 10, 4))


def colores_tierra(n, c, basicas_mazo) -> tuple:
    """(colores que da o puede buscar, tipo): básica / fetch / bi / tri / mono / incolora."""
    if n in BASICAS: return set(BASICAS[n]), "básica"
    pm = {x for x in (c.get("pm") or "") if x in COLORES}
    m = _RE_BUSCA.search((c.get("ot") or "").lower())
    if m and not pm:
        txt = m.group(1)
        busca = basicas_mazo if txt.endswith("land") else {v for k, v in TIPO_COLOR.items() if k in txt}
        return set(busca), "fetch"
    return pm, ("incolora", "mono", "bi")[len(pm)] if len(pm) < 3 else "tri"


def _verdicto(p): return "bien" if p >= OBJETIVO else "justo" if p >= JUSTO else "flojo"


def mana(jugadas, info, cmd=()) -> dict:
    """Fuentes por color frente a las necesarias según el coste más exigente de ese color (mc y cmc de cada hechizo)."""
    N = sum(q for n, q in jugadas.items() if n not in cmd)
    tierras = {n: q for n, q in jugadas.items() if n not in cmd and _es_tierra(n, info.get(n))}
    L = sum(tierras.values())
    basicas_mazo = {BASICAS[n] for n in tierras if BASICAS.get(n)}
    fuentes, tipos = dict.fromkeys(COLORES, 0), {}
    for n, q in tierras.items():
        cs, tipo = colores_tierra(n, info.get(n) or {}, basicas_mazo)
        tipos[tipo] = tipos.get(tipo, 0) + q
        for x in cs: fuentes[x] += q
    # hechizos de maná de coste ≤ 1 (Birds, Elves): media fuente, como Karsten
    # shortcut: se suman a las fuentes como si fueran tierras; modelarlas aparte si un mazo vive de ellas
    medias = dict.fromkeys(COLORES, 0)
    for n, q in jugadas.items():
        c = info.get(n)
        if c and n not in tierras and (c.get("cmc") or 0) <= 1 and c.get("pm"):
            for x in c["pm"]:
                if x in medias: medias[x] += q
    reqs = {}   # color -> {(k, t): [nombres]}
    for n, q in jugadas.items():
        c = info.get(n)
        if not c or n in tierras: continue
        # shortcut: los híbridos ({W/U}) y pirexianos no cuentan: se pagan de otra forma; contarlos si dan falsos «bien»
        sim = _RE_SIMBOLO.findall(c.get("mc") or "")
        for x in set(sim):
            # con {X}, X = 1 como mínimo: nadie lanza Mishra's Command en el turno 1
            t = int(c.get("cmc") or 0) + (c.get("mc") or "").count("{X}")
            k = sim.count(x); reqs.setdefault(x, {}).setdefault((k, max(1, k, t)), []).append(n)
    out = []
    for x in COLORES:
        if x not in reqs: continue
        S = min(L, fuentes[x] + medias[x] // 2)
        (k, t), nombres = min(reqs[x].items(), key=lambda kv: (p_lanzar(N, L, S, *kv[0]), -kv[0][0]))
        p = p_lanzar(N, L, S, k, t)
        out.append(dict(color=x, nombre=NOMBRE_COLOR[x], fuentes=S, tierras=fuentes[x], medias=medias[x] // 2, simbolos=k, turno=t,
                        carta=sorted(nombres)[0], cartas=len(nombres), necesarias=necesarias(N, L, k, t), p=round(p, 3), veredicto=_verdicto(p)))
    return dict(N=N, L=L, colores=out, tipos=tipos)


def legalidad(todas, info, formatos, n_jugadas) -> list:
    """Por formato: prohibidas (banned), no legales, sin datos (sin carta o sin ese formato en su caché, que es anterior), copias de más
    (una restringida de Vintage, más de 1) y si el tamaño encaja. Las básicas siempre valen."""
    out = []
    for f in formatos:
        nombre, minimo, exacto, maxc = FORMATOS[f]
        lg = lambda n: (info.get(n) or {}).get("lg", {}).get(f)
        no_bas = [n for n in todas if n not in BASICAS]
        prohibidas = sorted(n for n in no_bas if lg(n) == "banned")
        no_legales = sorted(n for n in no_bas if lg(n) not in (None, "legal", "restricted", "banned"))
        sin = sorted(n for n in no_bas if lg(n) is None)
        libres = lambda n: "any number of cards named" in ((info.get(n) or {}).get("ot") or "").lower()
        copias = sorted([n, q] for n, q in todas.items() if q > (1 if lg(n) == "restricted" else maxc) and n not in BASICAS and not libres(n))
        tam = n_jugadas == minimo if exacto else n_jugadas >= minimo
        out.append(dict(f=f, nombre=nombre, legal=tam and not (prohibidas or no_legales or sin or copias), tamano=tam, minimo=minimo, exacto=exacto,
                        max_copias=maxc, prohibidas=prohibidas, no_legales=no_legales, sin_datos=sin, copias=copias))
    return out


def precio(todas, precios) -> dict:
    """Precio orientativo (céntimos) de todas las cartas no básicas, con las copias sin precio aparte."""
    if precios is None: return None
    total = sum(q * precios[n] for n, q in todas.items() if n not in BASICAS and n in precios)
    return dict(total=total, sin_precio=sum(q for n, q in todas.items() if n not in BASICAS and n not in precios))


def analizar(jugadas, todas, info, formatos, precios=None, cmd=()) -> dict:
    """jugadas: {nombre: copias} de lo que se juega (comandante y principal); todas: con el banquillo; formatos: claves de FORMATOS a
    comprobar; precios: {nombre: céntimos} o None; cmd: nombres en la zona de mando (no se roban)."""
    jugadas = {n: q for n, q in jugadas.items() if q > 0}
    m = mana(jugadas, info, set(cmd))
    sin = sorted(n for n in jugadas if n not in info and n not in BASICAS)
    avisos = [f"{len(sin)} cartas sin datos de Scryfall: no cuentan sus colores ni si son tierra."] if sin else []
    return dict(**m, mano=({k: round(v, 3) for k, v in p_mano(m["N"], m["L"]).items()} if m["N"] >= 10 else None),
                legal=legalidad(todas, info, formatos, sum(jugadas.values())), precio=precio(todas, precios),
                sin_datos=sin[:20], avisos=avisos, objetivo=OBJETIVO)
