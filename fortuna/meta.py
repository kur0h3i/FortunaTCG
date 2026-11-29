"""Metajuego de los formatos de 60 cartas (Modern, Standard, Pioneer, Legacy, Pauper, Vintage) y TIER estimado de un mazo.

Datos (solo cuando lo pide el usuario, «Actualizar meta»): las listas de torneo de los últimos 60 días de fbettega/MTG_decklistcache
(GPL-3; listas públicas de MTGO, Melee y Topdeck) y las reglas de arquetipo de Badaro/MTGOFormatData (MIT). Se clasifica cada lista con
las reglas, se agregan cuota, partidas (con Standings) y lista media por arquetipo y la presencia de cada carta, y se guarda un resumen
compacto meta_<formato>.json junto a la BD (como combos.json): las listas no se guardan. Fichero temporal + os.replace: si algo falla,
sigue el anterior.

La parte de cálculo (cumple, etiqueta, resumir, jaccard, parecido, indice, tier_arquetipo, tier) es pura: sin red ni BD. Todo es una
ESTIMACIÓN y la regla del tier es nuestra (constantes de abajo)."""
import json, os, re, shutil, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote
import httpx
from . import db
from .consistencia import BASICAS

FORMATOS = {"mod": "Modern", "std": "Standard", "pio": "Pioneer", "leg": "Legacy", "pau": "Pauper", "vin": "Vintage"}
CACHE, REGLAS, RAMA = "fbettega/MTG_decklistcache", "Badaro/MTGOFormatData", "main"
CREDITOS = dict(listas=f"https://github.com/{CACHE}", reglas=f"https://github.com/{REGLAS}",
                licencia_reglas="Reglas de arquetipo: MIT, Copyright (c) 2021-2026 MTGOFormatData Project Team")
CABECERAS = {"User-Agent": "Fortuna/0.1 (gestor personal de mazos)"}
VENTANA = 60                     # días
TOPE_FICHERO, TOPE_TOTAL = 30_000_000, 400_000_000
FUENTES = ("MTGO", "MTGmelee", "Topdeck", "CardsRealm")   # Manatrader no publica desde 2024-10
_RE_FECHA = re.compile(r"^Tournaments/([^/]+)/(\d{4})/(\d\d)/(\d\d)/([^/]+\.json)$")
_COMA = re.compile(r",\s*([\]}])")
_NO = re.compile(r"pre-?modern|commander|brawl|oathbreaker|cube|draft|sealed")

# ---- regla del tier (ajustable; se aplica al leer, sin volver a descargar) ----
# Winrate SOBRE LA MEDIA del meta, no sobre 50 %: las clasificaciones publicadas (MTGO solo da el top 32) suben la media a ~54 %
T1_CUOTA, T1_WR = 0.05, 0.02     # tier 1 del arquetipo: cuota ≥ 5 % y winrate ≥ media + 2 puntos con ≥ MIN_PARTIDAS
T2_CUOTA, T2_WR = 0.02, 0.02     # tier 2: cuota ≥ 2 % o winrate ≥ media + 2 puntos con ≥ MIN_PARTIDAS; el resto del meta, tier 3
MIN_PARTIDAS = 200
MIN_MAZOS = 3                    # arquetipos con menos listas no se guardan (su lista media no dice nada)
PARECIDO_MIN = 0.60              # tiers 1–3 por arquetipo solo si el mazo se le parece al menos esto
INDICE_T3, INDICE_T4 = 60, 40    # sin arquetipo claro: índice de meta ≥ 60 → T3, ≥ 40 → T4
MANO_MIN, MANO_T6 = 0.75, 0.50   # mano de 7 jugable: por debajo de MANO_MIN baja un escalón; de MANO_T6, no funciona (T6)
PODER_T4 = 35                    # poder (poder.py) mínimo para T4 («afinado»)
DESCRIPCION = {1: "lo más top: alto winrate en torneos internacionales", 2: "jugable fuerte en torneos grandes", 3: "jugable en torneos locales",
               4: "bien constituido para jugar con amigos", 5: "jugable", 6: "flojo o no funciona"}
COLOR_NOMBRE = {"W": "Mono White", "U": "Mono Blue", "B": "Mono Black", "R": "Mono Red", "G": "Mono Green", "WU": "Azorius", "UB": "Dimir",
                "BR": "Rakdos", "RG": "Gruul", "WG": "Selesnya", "WB": "Orzhov", "UR": "Izzet", "BG": "Golgari", "WR": "Boros", "UG": "Simic",
                "WUB": "Esper", "UBR": "Grixis", "BRG": "Jund", "WRG": "Naya", "WUG": "Bant", "WBG": "Abzan", "WUR": "Jeskai", "UBG": "Sultai",
                "WBR": "Mardu", "URG": "Temur"}
_cache = {}


class MetaError(Exception): pass


# ---------------- clasificación (puro) ----------------
_ZONAS = {"": lambda m, s: m | s, "mainboard": lambda m, s: m, "sideboard": lambda m, s: s, "mainorsideboard": lambda m, s: m | s}
_CUANTOS = (("doesnotcontain", lambda n, k: n == 0), ("twoormorein", lambda n, k: n >= 2), ("oneormorein", lambda n, k: n >= 1), ("in", lambda n, k: n == k))


def cumple(cond, main, side) -> bool:
    """Una condición de MTGOFormatData sobre los conjuntos de nombres del main y del banquillo. Tipo desconocido: ValueError."""
    t, cs = str(cond.get("Type", "")).lower(), cond.get("Cards") or []
    for pre, f in _CUANTOS:
        if t.startswith(pre) and t[len(pre):] in _ZONAS and (pre == "doesnotcontain" or t[len(pre):]):
            z = _ZONAS[t[len(pre):]](main, side); return f(sum(c in z for c in cs), len(cs))
    raise ValueError(f"tipo de condición desconocido: {cond.get('Type')}")


def validas(reglas) -> tuple:
    """(reglas cuyas condiciones conocemos, nombres de las que no): una regla nueva de MTGOFormatData no tumba la descarga."""
    ok, malas = [], []
    for r in reglas:
        try:
            for x in [r, *(r.get("Variants") or [])]:
                for cond in x.get("Conditions") or []: cumple(cond, set(), set())
            ok.append(r)
        except (ValueError, AttributeError, TypeError): malas.append(str(r.get("Name") if isinstance(r, dict) else r))
    return ok, malas


def colores(main, mapa) -> str:
    """Colores del mazo (WUBRG) por sus hechizos del main; sin hechizos con color, por sus tierras. mapa: nombre -> ('WU', es_tierra)."""
    # shortcut: no replica a MTGOArchetypeParser (que mira también tierras y banquillo); el nombre de color puede no coincidir en mazos raros
    no_t = {x for n in main if n in mapa and not mapa[n][1] for x in mapa[n][0]}
    cs = no_t or {x for n in main if n in mapa for x in mapa[n][0]}
    return "".join(x for x in "WUBRG" if x in cs)


def _nombre(r, cols):
    n = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(r["Name"]))   # «DomainZoo» -> «Domain Zoo»
    return n if not r.get("IncludeColorInName") or not cols else (COLOR_NOMBRE.get(cols) or f"{len(cols)}c") + " " + n


def etiqueta(main, side, reglas, fallbacks, mapa) -> tuple:
    """(arquetipo, cómo): 'regla' si cumple exactamente una (y su variante, si la hay), 'fallback' si no cumple ninguna y comparte ≥ 10 %
    de las cartas comunes de un fallback, (None, 'conflicto') si cumple varias, (None, 'sin') si nada."""
    m, s = set(main), set(side)
    hits = [r for r in reglas if all(cumple(c, m, s) for c in r.get("Conditions") or [])]
    if len(hits) > 1: return None, "conflicto"
    cols = colores(main, mapa)
    if hits:
        r = hits[0]; v = next((v for v in r.get("Variants") or [] if all(cumple(c, m, s) for c in v.get("Conditions") or [])), None)
        return _nombre(v or r, cols), "regla"
    best, bp = None, 0.1
    for f in fallbacks:
        cc = f.get("CommonCards") or []
        p = sum(c in m for c in cc) / len(cc) if cc else 0
        if p >= bp: best, bp = f, p
    return (_nombre(best, cols), "fallback") if best else (None, "sin")


# ---------------- resumen (puro) ----------------
def _lista(xs) -> dict:
    out = {}
    for x in xs or []:
        try: n, q = x["CardName"], int(x["Count"])
        except (KeyError, TypeError, ValueError): continue
        if isinstance(n, str) and 0 < len(n) <= 200 and 0 < q <= 250: out[n] = out.get(n, 0) + q
    return out


def _sin_basicas(d): return {n: q for n, q in d.items() if n not in BASICAS}


def _percentil(xs, p): xs = sorted(xs); return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else 0


def resumir(torneos, reglas, fallbacks, mapa, formato, desde, hasta) -> dict:
    """torneos: [(fuente, json del torneo)]. Devuelve el resumen que se guarda (sin listas: solo agregados)."""
    reglas, malas = validas(reglas)
    arq, cartas, unicas, vistos = {}, {}, [], set()
    n = rep = sin = conf = 0; fuentes, fechas = {}, []
    for fuente, t in torneos:
        st = {}
        for x in t.get("Standings") or []:
            try: st[str(x["Player"]).lower()] = (int(x.get("Wins") or 0), int(x.get("Losses") or 0), int(x.get("Draws") or 0))
            except (KeyError, TypeError, ValueError): pass
        fecha = str((t.get("Tournament") or {}).get("Date", ""))[:10]
        for d in t.get("Decks") or []:
            if not isinstance(d, dict): continue
            main, side = _lista(d.get("Mainboard")), _lista(d.get("Sideboard"))
            if sum(main.values()) < 40: continue   # listas vacías o a medias
            n += 1; fuentes[fuente] = fuentes.get(fuente, 0) + 1; fechas.append(fecha)
            jug = str(d.get("Player") or "").lower()
            clave = (jug, tuple(sorted(main.items())))
            nueva = not jug or clave not in vistos; vistos.add(clave); rep += not nueva
            nombre, como = etiqueta(main, side, reglas, fallbacks, mapa)
            if nueva:
                nb = _sin_basicas(main); unicas.append(nb)
                for c, q in nb.items(): e = cartas.setdefault(c, [0, 0]); e[0] += 1; e[1] += q
            if nombre is None: sin += como == "sin"; conf += como == "conflicto"; continue
            a = arq.setdefault(nombre, dict(nombre=nombre, n=0, unicos=0, wins=0, losses=0, draws=0, fallback=como == "fallback", fuentes={}, suma={}))
            a["n"] += 1; a["unicos"] += nueva; a["fuentes"][fuente] = a["fuentes"].get(fuente, 0) + 1
            w, l, dr = st.get(jug, (0, 0, 0)); a["wins"] += w; a["losses"] += l; a["draws"] += dr
            for c, q in _sin_basicas(main).items(): a["suma"][c] = a["suma"].get(c, 0) + q
    total = len(unicas) or 1
    w, l = sum(a["wins"] for a in arq.values()), sum(a["losses"] for a in arq.values())
    pres = {c: round(k / total, 4) for c, (k, _) in cartas.items()}
    # índice de meta: media de la presencia de las cartas (ponderada por copias); se normaliza con el p90 de las propias listas del meta
    crudos = [indice_crudo(u, pres) for u in unicas]
    out = []
    for a in sorted(arq.values(), key=lambda a: -a["unicos"]):
        if a["unicos"] < MIN_MAZOS: continue
        cen = {c: round(s / a["n"], 2) for c, s in a["suma"].items() if s / a["n"] >= 0.1}
        out.append(dict(nombre=a["nombre"], n=a["n"], unicos=a["unicos"], cuota=round(a["unicos"] / total, 4), wins=a["wins"], losses=a["losses"],
                        draws=a["draws"], fallback=a["fallback"], fuentes=a["fuentes"], centroide=dict(sorted(cen.items(), key=lambda x: -x[1]))))
    top = sorted(((c, p, round(cartas[c][1] / cartas[c][0], 2)) for c, p in pres.items() if p >= 0.002), key=lambda x: -x[1])[:1500]
    return dict(version=1, formato=formato, nombre=FORMATOS.get(formato, formato), fecha_datos=max(fechas, default=None), descargado=db.ahora(),
                ventana=dict(desde=str(desde), hasta=str(hasta), dias=VENTANA), fuentes=fuentes, n_mazos=n, n_unicos=len(unicas), repetidas=rep,
                sin_clasificar=sin, conflictos=conf, wr_medio=round(w / (w + l), 4) if w + l else None, reglas_ignoradas=malas, arquetipos=out, cartas=[list(x) for x in top],
                ref=dict(p50=round(_percentil(crudos, .5), 4), p90=round(_percentil(crudos, .9), 4)), creditos=CREDITOS)


# ---------------- parecido e índice (puro) ----------------
def jaccard(a, b) -> float:
    """Jaccard ponderado por copias: Σmin/Σmax (las básicas se quitan antes)."""
    ks = set(a) | set(b); den = sum(max(a.get(k, 0), b.get(k, 0)) for k in ks)
    return sum(min(a.get(k, 0), b.get(k, 0)) for k in ks) / den if den else 0.0


def tier_arquetipo(a, media=0.5) -> int:
    """Tier de un arquetipo del meta (definición nuestra). Un fallback («Aggro», «GenericMidrange») es una pila de mazos: como mucho T3."""
    p = a["wins"] + a["losses"]; wr = a["wins"] / p if p >= MIN_PARTIDAS else None
    if a.get("fallback"): return 3
    if a["cuota"] >= T1_CUOTA and wr is not None and wr >= media + T1_WR: return 1
    if a["cuota"] >= T2_CUOTA or (wr is not None and wr >= media + T2_WR): return 2
    return 3


def arquetipos(resumen) -> list:
    """Los arquetipos del resumen con su tier y su winrate (None sin bastantes partidas) calculados con las constantes actuales."""
    out = []
    for a in resumen.get("arquetipos", []):
        p = a["wins"] + a["losses"]
        out.append(dict({k: v for k, v in a.items() if k != "centroide"}, partidas=p + a["draws"], wr=round(a["wins"] / p, 3) if p >= MIN_PARTIDAS else None,
                        wr_bruto=round(a["wins"] / p, 3) if p else None, tier=tier_arquetipo(a, resumen.get("wr_medio") or 0.5)))
    return out


def parecido(main, resumen, top=3) -> list:
    """Los `top` arquetipos más parecidos al main (sin básicas), con lo que falta y sobra frente a la lista media del mejor."""
    m = _sin_basicas(main); info = {a["nombre"]: a for a in arquetipos(resumen)}
    sims = sorted(((jaccard(m, a["centroide"]), a) for a in resumen.get("arquetipos", [])), key=lambda x: -x[0])[:top]
    out = []
    for i, (s, a) in enumerate(sims):
        r = dict(info[a["nombre"]], sim=round(s, 3))
        if i == 0:
            cen = a["centroide"]
            r["faltan"] = sorted(([c, round(q - m.get(c, 0), 1)] for c, q in cen.items() if q - m.get(c, 0) >= 0.5), key=lambda x: -x[1])[:10]
            r["sobran"] = sorted(([c, round(q - cen.get(c, 0), 1)] for c, q in m.items() if q - cen.get(c, 0) >= 0.5), key=lambda x: -x[1])[:10]
        out.append(r)
    return out


def indice_crudo(main, pres) -> float:
    nb = _sin_basicas(main); q = sum(nb.values())
    return sum(k * pres.get(c, 0) for c, k in nb.items()) / q if q else 0.0


def indice(main, resumen) -> dict:
    """Índice de meta 0–100: media (por copias) de la presencia de las cartas no básicas en las listas recientes; 100 = el p90 de las
    propias listas del meta. Con la tabla de cartas: presencia, copias medias y si sube o baja la media."""
    pres = {c: (p, q) for c, p, q in resumen.get("cartas", [])}
    nb = _sin_basicas(main); cr = indice_crudo(main, {c: p for c, (p, _) in pres.items()}); ref = resumen.get("ref", {}).get("p90") or 1
    cartas = sorted((dict(nombre=c, copias=k, presencia=pres.get(c, (0, 0))[0], copias_meta=pres.get(c, (0, 0))[1],
                          efecto="sube" if pres.get(c, (0, 0))[0] > cr else "baja") for c, k in nb.items()), key=lambda x: (-x["presencia"], x["nombre"]))
    return dict(indice=round(min(100, 100 * cr / ref)), crudo=round(cr, 4), ref=ref, cartas=cartas)


# ---------------- tier del mazo (puro) ----------------
def tier(cons, poder, mejor=None, idx=None, con_meta=False) -> dict:
    """cons: salida de consistencia.analizar (con su legalidad del formato del mazo); poder: 0–100 de poder.analizar; mejor: el arquetipo
    más parecido (parecido()[0]) o None; idx: índice de meta 0–100 o None; con_meta: hay resumen del meta de este formato.
    Tiers 4–6 por constitución (sin meta); 1–3 solo con meta y un arquetipo al que se parezca ≥ PARECIDO_MIN; sin arquetipo claro, el
    índice de meta lo deja como mucho en T3/T4. Consistencia floja o mano mala: baja un escalón. Devuelve {tier, pasos, intrinseco}."""
    pasos = []; L = (cons.get("legal") or [{}])[0]; mano = (cons.get("mano") or {}).get("p_mano7", 0)
    flojos = [x["nombre"] for x in cons.get("colores", []) if x["veredicto"] == "flojo"]
    no_bien = [x["nombre"] for x in cons.get("colores", []) if x["veredicto"] != "bien"]
    ilegal = L and (L.get("prohibidas") or L.get("no_legales") or L.get("copias"))
    if L and not L.get("tamano"): pasos.append(f"Incompleto: {cons.get('N', 0)} cartas, necesita {L['minimo']} → Tier 6."); t = 6
    elif ilegal: pasos.append(f"No es legal en {L['nombre']} (prohibidas, no legales o copias de más) → Tier 6."); t = 6
    elif mano < MANO_T6:
        pasos.append(f"No funciona: mano de 7 jugable (2 a 5 tierras) solo el {round(100 * mano)} % de las veces, menos del {round(100 * MANO_T6)} % → Tier 6."); t = 6
    elif not no_bien and mano >= MANO_MIN and poder >= PODER_T4:
        pasos.append(f"Bien construido: maná «bien» en todos sus colores, mano de 7 jugable {round(100 * mano)} %, legal y poder {poder} ≥ {PODER_T4} → Tier 4."); t = 4
    else:
        por = ([f"maná justo o flojo en {', '.join(no_bien)}"] if no_bien else []) + ([f"mano de 7 jugable {round(100 * mano)} % < {round(100 * MANO_MIN)} %"] if mano < MANO_MIN else []) \
            + ([f"poder {poder} < {PODER_T4}"] if poder < PODER_T4 else [])
        pasos.append("Jugable, pero no llega a Tier 4 (" + "; ".join(por) + ") → Tier 5."); t = 5
    intr = t
    if not con_meta:
        pasos.append("Tiers 1–3 requieren datos del meta: Actualizar meta.")
        return dict(tier=t, intrinseco=intr, pasos=pasos, via="constitucion")
    if t == 6: return dict(tier=6, intrinseco=intr, pasos=pasos, via="constitucion")
    base, via = None, "constitucion"
    if mejor and mejor["sim"] >= PARECIDO_MIN:
        base, via = mejor["tier"], "arquetipo"
        pasos.append(f"Se parece {round(100 * mejor['sim'])} % a {mejor['nombre']} (T{mejor['tier']}): ≥ {round(100 * PARECIDO_MIN)} % → parte de Tier {base}.")
    else:
        if mejor: pasos.append(f"El arquetipo más parecido, {mejor['nombre']}, solo se parece {round(100 * mejor['sim'])} % (< {round(100 * PARECIDO_MIN)} %): sin arquetipo claro.")
        if idx is not None and idx >= INDICE_T4:
            base, via = (3 if idx >= INDICE_T3 else 4), "indice"
            pasos.append(f"Índice de meta {idx}/100 (≥ {INDICE_T3 if base == 3 else INDICE_T4}): sus cartas se juegan en el meta → como mucho Tier {base}.")
        elif idx is not None: pasos.append(f"Índice de meta {idx}/100 (< {INDICE_T4}): pocas cartas del meta; se queda en su constitución.")
    if base is not None:
        if flojos or mano < MANO_MIN:
            base += 1; pasos.append("Consistencia " + (f"floja en {', '.join(flojos)}" if flojos else f"con mano de 7 jugable {round(100 * mano)} %") + f" → baja un escalón (Tier {base}).")
        if base < t: t = base
        else: pasos.append(f"Su constitución ya da Tier {t}: se queda en Tier {t}."); via = "constitucion"
    return dict(tier=t, intrinseco=intr, pasos=pasos, via=via)


# ---------------- fichero y descarga ----------------
def ruta_de(c, formato) -> Path | None:
    """meta_<formato>.json en la carpeta de la BD (None con una BD en memoria o un formato sin datos)."""
    f = next((r[2] for r in c.execute("PRAGMA database_list") if r[1] == "main"), "")
    return Path(f).parent / f"meta_{formato}.json" if f and formato in FORMATOS else None


def leer(ruta) -> dict | None:
    if ruta is None: return None
    try: m = ruta.stat().st_mtime_ns
    except OSError: return None
    if _cache.get(ruta, (None,))[0] != m:
        try: _cache[ruta] = (m, json.loads(ruta.read_text(encoding="utf-8")))
        except (OSError, ValueError): return None
    return _cache[ruta][1]


def estado(ruta) -> dict | None:
    d = leer(ruta)
    if d is None: return None
    viejo = d.get("fecha_datos") and (date.today() - date.fromisoformat(d["fecha_datos"])).days > 14
    return dict({k: d.get(k) for k in ("formato", "nombre", "fecha_datos", "descargado", "ventana", "fuentes", "n_mazos", "n_unicos", "repetidas",
                                        "sin_clasificar", "conflictos", "wr_medio", "creditos")}, viejo=bool(viejo), arquetipos=arquetipos(d)[:40])


def guardar(ruta: Path, resumen: dict):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(resumen, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, ruta)


def _listar_api(cl, repo) -> list:
    r = cl.get(f"https://api.github.com/repos/{repo}/git/trees/{RAMA}?recursive=1", headers={"Accept": "application/vnd.github+json"})
    if r.status_code != 200: raise MetaError(f"la API de GitHub respondió {r.status_code}")
    d = r.json()
    if d.get("truncated"): raise MetaError("la API de GitHub devolvió la lista de ficheros cortada")
    return [x["path"] for x in d.get("tree", []) if x.get("type") == "blob" and isinstance(x.get("path"), str)]


def _listar_git(repo) -> list:
    """Plan B sin API: clon sin ficheros (solo el árbol) y la lista de rutas; --name-only no descarga los ficheros."""
    with tempfile.TemporaryDirectory() as d:
        try:
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout", f"https://github.com/{repo}", d],
                           check=True, capture_output=True, timeout=240)
            r = subprocess.run(["git", "-C", d, "ls-tree", "-r", "--name-only", "HEAD"], check=True, capture_output=True, text=True, timeout=60)
        except (subprocess.SubprocessError, OSError) as e: raise MetaError(f"git no pudo listar {repo} ({type(e).__name__})")
        return r.stdout.splitlines()


def listar(cl, repo, usar_git=True) -> list:
    """Rutas del repo: API de GitHub (una petición) y, si falla y hay git, el clon sin ficheros. Si nada vale, MetaError legible."""
    try: return _listar_api(cl, repo)
    except (MetaError, httpx.HTTPError, ValueError) as e: fallo = str(e) if isinstance(e, MetaError) else type(e).__name__
    if usar_git and shutil.which("git"): return _listar_git(repo)
    raise MetaError(f"no se pudo obtener la lista de ficheros de github.com/{repo}: {fallo}, y este servidor no tiene git. "
                    "Comprueba que el servidor de Fortuna tiene salida a api.github.com y raw.githubusercontent.com (o instala git en la imagen).")


def _bajar(cl, repo, ruta):
    url = f"https://raw.githubusercontent.com/{repo}/{RAMA}/{quote(ruta)}"
    with cl.stream("GET", url) as r:
        if r.status_code != 200: raise MetaError(f"raw.githubusercontent.com respondió {r.status_code} para {ruta}")
        buf = bytearray()
        for b in r.iter_bytes():
            buf += b
            if len(buf) > TOPE_FICHERO: raise MetaError(f"{ruta} es demasiado grande")
    if repo != REGLAS: return json.loads(buf)
    # las reglas se escriben a mano (las lee un parser de C# tolerante): BOM y comas finales «[a, b,]»
    return json.loads(_COMA.sub(r"\1", buf.decode("utf-8-sig")))


def candidatos(rutas, formato, hoy) -> list:
    """(fuente, ruta) de las listas del formato en la ventana, por la fecha y el nombre del fichero."""
    clave, desde = FORMATOS[formato].lower(), (hoy - timedelta(days=VENTANA)).isoformat()
    out = []
    for p in rutas:
        m = _RE_FECHA.match(p)
        if not m or m.group(1) not in FUENTES or f"{m.group(2)}-{m.group(3)}-{m.group(4)}" < desde: continue
        nombre = m.group(5).lower()
        if clave in nombre and not _NO.search(nombre): out.append((m.group(1), p))
    return out


def descargar(formato, ruta: Path, transport=None, hoy=None, usar_git=True, hilos=8) -> dict:
    """Descarga listas y reglas, resume y guarda. MetaError con un mensaje claro si algo falla (y el fichero anterior se conserva)."""
    if formato not in FORMATOS: raise MetaError("formato sin datos de meta")
    hoy = hoy or date.today(); nf = FORMATOS[formato]
    try:
        with httpx.Client(headers=CABECERAS, timeout=60, transport=transport, follow_redirects=True) as cl:
            listas = candidatos(listar(cl, CACHE, usar_git), formato, hoy)
            if not listas: raise MetaError(f"no hay listas de {nf} de los últimos {VENTANA} días en {CACHE}")
            reglas_r = [p for p in listar(cl, REGLAS, usar_git) if p.startswith(f"Formats/{nf}/") and p.endswith(".json")]
            arq_r = [p for p in reglas_r if "/Archetypes/" in p]; fb_r = [p for p in reglas_r if "/Fallbacks/" in p]
            if not arq_r: raise MetaError(f"MTGOFormatData no tiene reglas de arquetipo de {nf}")
            with ThreadPoolExecutor(hilos) as ex:
                reglas = list(ex.map(lambda p: _bajar(cl, REGLAS, p), arq_r)); fallbacks = list(ex.map(lambda p: _bajar(cl, REGLAS, p), fb_r))
                col = _bajar(cl, REGLAS, "Formats/card_colors.json")
                over = _bajar(cl, REGLAS, f"Formats/{nf}/color_overrides.json") if f"Formats/{nf}/color_overrides.json" in reglas_r else {}
                def una(fp):
                    try: t = _bajar(cl, CACHE, fp[1])
                    except (MetaError, ValueError): return None   # un fichero roto no tumba el resto
                    fm = str((t.get("Tournament") or {}).get("Formats") or nf) if isinstance(t, dict) else ""
                    return (fp[0], t) if fm.lower() == nf.lower() else None
                torneos = [x for x in ex.map(una, listas) if x]
    except httpx.HTTPError as e:
        raise MetaError(f"no se pudo descargar de GitHub: el servidor de Fortuna no tiene salida a raw.githubusercontent.com ({type(e).__name__})")
    except ValueError as e: raise MetaError(f"una regla de MTGOFormatData no se pudo leer ({type(e).__name__})")
    if not torneos: raise MetaError(f"ninguna de las {len(listas)} listas de {nf} se pudo leer: se conserva el anterior")
    mapa = {}
    for d in (col, over):
        for zona in ("Lands", "NonLands"):
            for x in (d or {}).get(zona) or []:
                if isinstance(x, dict) and isinstance(x.get("Name"), str): mapa[x["Name"]] = (str(x.get("Color") or ""), zona == "Lands")
    r = resumir(torneos, [x for x in reglas if isinstance(x, dict)], [x for x in fallbacks if isinstance(x, dict)], mapa, formato, hoy - timedelta(days=VENTANA), hoy)
    if not r["arquetipos"]: raise MetaError("las listas no encajan en ningún arquetipo: se conserva el anterior")
    r["ficheros"] = dict(candidatos=len(listas), leidos=len(torneos))
    guardar(ruta, r)
    return estado(ruta)
