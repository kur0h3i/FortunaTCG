"""Pokémon (J3): cartas de TCGdex (BD con licencia MIT; textos en español y, si no hay, en inglés) guardadas en local según se buscan
(impresion 'pk:<id>' + carta_ext), así que sin red se busca y se da de alta lo ya visto. Precios en la misma ficha de TCGdex: Cardmarket
en EUR y TCGplayer en USD, cada uno en su moneda (nunca se suman ni se copia uno en otro). La red es la de riftbound.Cliente (solo GET);
este módulo no importa httpx. Una colección propia entra con `pasar-a-propia --juego pokemon --csv` (no hay nada que traer de GatheRs).
Apagado por defecto: FORTUNA_JUEGOS=mtg,pokemon lo enciende."""
import csv, hashlib, io, json, re
from collections import Counter
from datetime import datetime, timezone
from .. import coleccion as col, db, precios as pr
from ..pasar import PasarError
from . import riftbound as rb

clave, nombre, listo = "pokemon", "Pokémon", True
acabados = col.ACABADOS["pokemon"]
img_hosts, imagenes = ("https://assets.tcgdex.net",), True
mazos = precons = filtros = False
generador = False                 # Pokémon solo como colección (decisión de diseño); el generador experimental (pokemon_mazos.generar) queda hecho pero apagado
fuente = "tcgdex"
formatos = {"std": "Estándar", "exp": "Expandido", "otro": "Otro"}
# Energía Básica: sin límite de copias y no cuenta en disponibilidad. Nombres en inglés (PTCGL, también «Basic {R} Energy») y en español
# (fichas de TCGdex en es). shortcut: los nombres en español son supuestos, confirmarlos con una ficha real de TCGdex
_TIPOS_EN, _SIMBOLOS = ("Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Fairy"), "GRWLPFDMY"
basicas = frozenset([f"{t} Energy" for t in _TIPOS_EN] + [f"Basic {t} Energy" for t in _TIPOS_EN] + [f"Basic {{{s}}} Energy" for s in _SIMBOLOS]
                    + [f"Energía {t}" for t in ("Planta", "Fuego", "Agua", "Rayo", "Psíquica", "Lucha", "Oscura", "Metálica", "Hada")])

TCGDEX, IDIOMAS = "https://api.tcgdex.net/v2", ("es", "en")
MAX_NOMBRES, MIN_LOCAL = 20, 5
MAX_POR_VEZ = 120                 # fichas por «Actualizar precios» (~1 min a 2/s); lo que quede, en la siguiente pulsación
MAX_RED_PASAR = 300               # fichas desconocidas que se piden en una importación
_ID = re.compile(r"^[A-Za-z0-9.-]{1,20}-[A-Za-z0-9.!]{1,15}$")   # id de TCGdex, p. ej. swsh3-136, sv03.5-001
_IMG = re.compile(r"^https://assets\.tcgdex\.net/[A-Za-z0-9/._-]{1,200}$")


def cardmarket(var) -> dict:
    """Acabado de Fortuna -> campo de Cardmarket en TCGdex, según los `variants` de la carta: «trend» es la carta tal cual (la normal, o la
    holo si es solo holo) y «trend-holo» el foil que tenga (el reverse o, si no hay reverse, la holo). Con normal, holo y reverse la holo
    se queda sin precio en EUR: Cardmarket no tiene un campo suyo (limitación conocida)."""
    n, h, r = (var.get(k) is True for k in ("normal", "holo", "reverse"))
    return {a: k for a, k, si in (("normal", "trend", n), ("holo", "trend", h and not n), ("holo", "trend-holo", h and n and not r),
                                  ("reverse", "trend-holo", r)) if si}


TCGPLAYER = {"normal": "normal", "holo": "holofoil", "reverse": "reverse-holofoil"}
CLAVE_PASAR, NOMBRE_PASAR = "pasar_a_propia_pokemon", "Pokémon"


def moneda(): return pr.moneda()   # FORTUNA_MONEDA, como Magic: EUR (Cardmarket) o USD (TCGplayer)


class Cliente(rb.Cliente):
    pausa = 0.5                   # como mucho 2 peticiones por segundo (TCGdex no publica límites: «sé considerado»)


def _txt(v, n=60): return v.strip()[:n] if isinstance(v, str) and v.strip() else None


def _breve(x, lang):
    """Una carta (breve o completa) de TCGdex -> dict para impresion/carta_ext, o None si no tiene forma de carta (son datos de fuera)."""
    if not isinstance(x, dict): return None
    i, nom = x.get("id"), _txt(x.get("name"), 200)
    if not isinstance(i, str) or not _ID.fullmatch(i) or not nom: return None
    s, num = i.rsplit("-", 1)
    loc, img = x.get("localId"), x.get("image")
    img = img + "/low.webp" if isinstance(img, str) and _IMG.fullmatch(img) else None
    return dict(id=i, s=s.lower(), n=loc if isinstance(loc, str) and re.fullmatch(r"[A-Za-z0-9.!]{1,15}", loc) else num, nombre=nom,
                datos=dict(name=nom, lang=lang, img=img))


def clave_propiedad(d):
    """Entrenador y Energía: el nombre. Pokémon: nombre + huella de PS y ataques, porque dos «Pikachu» de sets distintos no son la misma
    carta (multijuego-3 §2). Los ataques van en el idioma de la ficha: la misma carta en es y en en da claves distintas (supuesto)."""
    if db.sin_tildes(d.get("cat") or "") != "pokemon": return d["name"]
    h = hashlib.sha1(json.dumps([d.get("hp"), d.get("atq")], ensure_ascii=False).encode()).hexdigest()[:8]
    return f"{d['name']} #{h}"


def _detalle(x, lang):
    """Ficha completa -> _breve con categoría, PS, ataques, tipos, rareza…, y su clave de propiedad; o None."""
    y = _breve(x, lang)
    if not y: return None
    st, var = (x.get(k) if isinstance(x.get(k), dict) else {} for k in ("set", "variants"))
    atq = [[_txt(a.get("name")), a.get("damage") if type(a.get("damage")) in (int, str) else None]
           for a in x["attacks"] if isinstance(a, dict)][:6] if isinstance(x.get("attacks"), list) else []
    y["datos"] |= dict(cat=_txt(x.get("category"), 20), hp=x.get("hp") if type(x.get("hp")) is int else None, atq=atq,
                       tipos=[t[:20] for t in x["types"] if isinstance(t, str)][:3] if isinstance(x.get("types"), list) else [],
                       fase=_txt(x.get("stage"), 30), r=_txt(x.get("rarity"), 40), reg=_txt(x.get("regulationMark"), 3),
                       set_nombre=_txt(st.get("name"), 80), variantes=[k[:20] for k, v in var.items() if v is True][:6],
                       tt=_txt(x.get("trainerType"), 30), et=_txt(x.get("energyType"), 20),   # para validar(): ACE SPEC y Energía Básica
                       evo=_txt(x.get("evolveFrom"), 200))   # para el generador: la fase anterior (las fichas de antes no lo tienen)
    y["clave"], y["precios"] = clave_propiedad(y["datos"]), _precios(x)
    return y


def _centimos(v): return round(v * 100) if type(v) in (int, float) and 0 < v < 1_000_000 else None   # 0 = sin dato, nunca 0 €


def _precios(x) -> dict:
    """{(acabado, moneda): céntimos} de `pricing`. Si la carta no está en un mercado, ese bloque falta y esa moneda queda sin precio."""
    p = x.get("pricing") if isinstance(x.get("pricing"), dict) else {}
    cm, tp, out = p.get("cardmarket"), p.get("tcgplayer"), {}
    var = x.get("variants") if isinstance(x.get("variants"), dict) else {}
    if isinstance(cm, dict) and cm.get("unit", "EUR") == "EUR":
        out |= {(a, "EUR"): v for a, k in cardmarket(var).items() if (v := _centimos(cm.get(k))) is not None}
    if isinstance(tp, dict) and tp.get("unit", "USD") == "USD":
        out |= {(a, "USD"): v for a, k in TCGPLAYER.items() if isinstance(tp.get(k), dict) and (v := _centimos(tp[k].get("marketPrice"))) is not None}
    return out


def _guardar(c, cartas, pisar=True):
    """Guarda cartas en impresion + carta_ext (sin transacción propia). pisar=False (las de inglés): no cambia una que ya esté guardada."""
    t = db.ahora()
    imp = [("pk:" + y["id"], y["s"], y["n"], y["nombre"], y["id"], y.get("clave")) for y in cartas]
    ext = [(y["id"], json.dumps(y["datos"], ensure_ascii=False), t) for y in cartas]
    if pisar:
        c.executemany("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id,clave) VALUES (?,?,?,?,'pokemon',?,?) "
                      "ON CONFLICT(gathers_id) DO UPDATE SET nombre=excluded.nombre, clave=COALESCE(excluded.clave, impresion.clave)", imp)
        c.executemany("INSERT INTO carta_ext VALUES ('pokemon',?,?,?) ON CONFLICT(juego, ext_id) DO UPDATE SET "
                      "datos=json_patch(carta_ext.datos, excluded.datos), obtenido=excluded.obtenido", ext)
    else:
        c.executemany("INSERT OR IGNORE INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id,clave) VALUES (?,?,?,?,'pokemon',?,?)", imp)
        c.executemany("INSERT OR IGNORE INTO carta_ext VALUES ('pokemon',?,?,?)", ext)


def _remoto(c, cliente, filtro):
    """/cards?name=filtro en español y, si no sale nada, en inglés; lo que llega se guarda. Sin red -> rb.NoDisponible."""
    for lang in IDIOMAS:
        r = cliente.get(f"{TCGDEX}/{lang}/cards", name=filtro, **{"pagination:itemsPerPage": 250})
        cartas = [y for x in (r if isinstance(r, list) else []) if (y := _breve(x, lang))]
        if cartas:
            with c: _guardar(c, cartas, pisar=lang == "es")
            return


def _nombres(c, q):
    n = db.sin_tildes(q.strip())
    nombres = [r[0] for r in c.execute("SELECT DISTINCT nombre FROM impresion WHERE juego='pokemon' AND sin_tildes(nombre) LIKE ? ESCAPE '\\'", (col.like(q),))]
    return sorted(nombres, key=lambda x: (not db.sin_tildes(x).startswith(n), x.casefold()))[:MAX_NOMBRES]


def buscar(c, cliente, q):
    """{nombres<=20, fuente, sin_red}: primero lo guardado; si salen menos de 5, TCGdex (es y, si no, en). Sin red, lo guardado."""
    nombres, fuente_, sin_red = _nombres(c, q), "local", False
    if len(nombres) < MIN_LOCAL:
        try: _remoto(c, cliente, q.strip()); nombres, fuente_ = _nombres(c, q), "local+tcgdex"
        except rb.NoDisponible: sin_red = True
    return dict(nombres=nombres, fuente=fuente_, sin_red=sin_red, aviso=None)


def impresiones(c, cliente, nombre):
    """Las impresiones con ese nombre exacto (sin mayúsculas ni tildes), con el nombre del set y la rareza si ya se conocen."""
    sin_red, n = False, db.sin_tildes(nombre.strip())
    # eq: de TCGdex distingue mayúsculas (eq:pikachu no da nada): se pide con la grafía guardada, que es la de TCGdex
    r = c.execute("SELECT nombre FROM impresion WHERE juego='pokemon' AND sin_tildes(nombre)=? LIMIT 1", (n,)).fetchone()
    try: _remoto(c, cliente, "eq:" + (r[0] if r else nombre.strip()))
    except rb.NoDisponible: sin_red = True
    out = []
    for g, s, num, nom, d in c.execute("SELECT i.gathers_id, i.set_code, i.collector, i.nombre, e.datos FROM impresion i LEFT JOIN carta_ext e "
                                       "ON e.juego='pokemon' AND e.ext_id=i.ext_id WHERE i.juego='pokemon' ORDER BY i.set_code, i.collector"):
        if db.sin_tildes(nom) != n: continue
        d = json.loads(d) if d else {}
        out.append(dict(scryfall_id=None, set=s.upper(), numero=num, nombre=" · ".join(x for x in (nom, d.get("set_nombre"), d.get("r")) if x),
                        impresion_id=g, img=d.get("img")))
    return dict(impresiones=out, sin_red=sin_red)


def preparar(c, cliente, nombre, set_=None, numero=None, impresion_id=None):
    """Para abrir la vista ampliada desde el buscador global: la impresión (la pedida o, por nombre, la primera de impresiones()) y, si
    aún no tiene precio, su ficha con precios de TCGdex (1 petición). Sin red, la vista se abre con lo guardado. {impresion_id, sin_red}."""
    sin_red = False
    if not impresion_id:
        r = impresiones(c, cliente, nombre); sin_red = r["sin_red"]
        impresion_id = next((x["impresion_id"] for x in r["impresiones"] if not set_ or (x["set"] == set_.upper() and x["numero"] == numero)),
                            next((x["impresion_id"] for x in r["impresiones"]), None))
        if not impresion_id: return dict(impresion_id=None, sin_red=sin_red)
    f = c.execute("SELECT i.ext_id, COALESCE(json_extract(e.datos,'$.lang'),'es') FROM impresion i LEFT JOIN carta_ext e ON e.juego='pokemon' AND e.ext_id=i.ext_id "
                  "WHERE i.gathers_id=? AND i.juego='pokemon'", (impresion_id,)).fetchone()
    if not f: raise col.ColeccionError(404, "carta desconocida")
    if f[0] and not c.execute("SELECT 1 FROM precio WHERE impresion_id=?", (impresion_id,)).fetchone():
        try: y = _ficha(cliente, f[0], f[1])
        except rb.NoDisponible: y, sin_red = None, True   # NoEncontrada también: se abre con lo guardado
        if y:
            t = db.ahora()
            with c:
                _guardar(c, [y])
                c.execute("DELETE FROM precio WHERE impresion_id=? AND fuente=?", (impresion_id, fuente))
                c.executemany("INSERT INTO precio VALUES (?,?,?,?,?,?)", [(impresion_id, a, m, v, fuente, t) for (a, m), v in y["precios"].items()])
    return dict(impresion_id=impresion_id, sin_red=sin_red)


def _ficha(cliente, ext_id, lang="es"):
    """La ficha completa en su idioma (o en el otro si en ese no está), o None si no tiene forma de carta. NoEncontrada si no está."""
    for l in dict.fromkeys((lang, *IDIOMAS)):
        try: y = _detalle(cliente.get(f"{TCGDEX}/{l}/cards/{ext_id}"), l)
        except rb.NoEncontrada: continue
        return y if y and y["id"] == ext_id else None
    raise rb.NoEncontrada(ext_id)


def actualizar_precios(c, cliente, forzar=False) -> dict:
    """Ficha y precios (Cardmarket EUR + TCGplayer USD) de lo que tiene copias, 1 petición por carta, como mucho cada 24 h y hasta
    MAX_POR_VEZ cada vez (primero las de precio más viejo). Si TCGdex cae, se quedan los guardados, con su fecha, y se avisa."""
    fecha = pr.ultima(c, clave)
    if not forzar and fecha and datetime.fromisoformat(fecha) > datetime.now(timezone.utc) - pr.VIGENCIA:
        return dict(al_dia=True, fecha=fecha, pedidas=0, aviso=None)
    viejo = (datetime.now(timezone.utc) - pr.VIGENCIA).isoformat()
    pedir = [r[:3] for r in c.execute(
        "SELECT i.gathers_id, i.ext_id, COALESCE(json_extract(e.datos,'$.lang'),'es'), "
        "(SELECT MAX(fecha) FROM precio WHERE impresion_id=i.gathers_id AND fuente='tcgdex') f FROM impresion i "
        "LEFT JOIN carta_ext e ON e.juego='pokemon' AND e.ext_id=i.ext_id WHERE i.juego='pokemon' AND i.ext_id IS NOT NULL "
        "AND i.gathers_id IN (SELECT impresion_id FROM copia) ORDER BY f IS NOT NULL, f, i.gathers_id")
             if forzar or r[3] is None or datetime.fromisoformat(r[3]) <= datetime.fromisoformat(viejo)]   # las de menos de 24 h no se repiten
    if not pedir: return dict(al_dia=True, fecha=fecha, pedidas=0, aviso=None)
    hechas, nf, aviso = {}, 0, None
    for imp, ext, lang in pedir[:MAX_POR_VEZ]:
        try: y = _ficha(cliente, ext, lang)
        except rb.NoEncontrada: nf += 1; continue
        except rb.NoDisponible as e: aviso = f"TCGdex no disponible ({e}): se usan los precios guardados"; break
        if y: hechas[imp] = y
        else: nf += 1
    pendientes = len(pedir) - len(hechas) - nf
    if not hechas: return dict(al_dia=False, fecha=fecha, pedidas=0, no_encontradas=nf, pendientes=pendientes, aviso=aviso)
    t = db.ahora()
    with c:
        _guardar(c, list(hechas.values()))
        c.executemany("DELETE FROM precio WHERE impresion_id=? AND fuente=?", [(i, fuente) for i in hechas])
        c.executemany("INSERT INTO precio VALUES (?,?,?,?,?,?)", [(i, a, m, v, fuente, t) for i, y in hechas.items() for (a, m), v in y["precios"].items()])
        if not pendientes: c.execute("INSERT OR REPLACE INTO ajuste VALUES ('precios_pokemon', ?)", (t,))   # con pendientes, el botón sigue pidiendo
        pr.guardar_diario(c)
    return dict(al_dia=not pendientes, fecha=t, pedidas=len(hechas), no_encontradas=nf, pendientes=pendientes,
                aviso=aviso or (f"quedan {pendientes} cartas por actualizar: vuelve a pulsar «Actualizar precios»" if pendientes else None))


def pasar(c, texto, nombre=NOMBRE_PASAR, simular=False, cliente=None) -> dict:
    """Un CSV propio (columnas ext_id y cantidad; acabado, estado e idioma opcionales) pasa a una colección propia de Pokémon. Las cartas
    que Fortuna no tiene guardadas se piden a TCGdex (hasta MAX_RED_PASAR). Todo o nada: una fila mala o una carta que no se encuentra
    aborta sin cambiar nada (lo pedido a TCGdex sí queda en la caché). Lo hecho queda en ajuste para --revertir."""
    if c.execute("SELECT 1 FROM ajuste WHERE clave=?", (CLAVE_PASAR,)).fetchone(): raise PasarError("Pokémon ya se pasó; usa --revertir --juego pokemon antes de repetirlo")
    lector = csv.DictReader(io.StringIO(texto.removeprefix("﻿")))
    cab = [x.strip() for x in lector.fieldnames or []]
    if not {"ext_id", "cantidad"} <= set(cab): raise PasarError("CSV: la cabecera debe tener ext_id y cantidad (y, si quieres, acabado, estado e idioma)")
    lector.fieldnames, filas = cab, []
    try:
        for f in lector:
            n = lector.line_num
            g = lambda k: (f.get(k) or "").strip()
            if len(filas) == col.CSV_MAX_FILAS: raise PasarError(f"CSV: más de {col.CSV_MAX_FILAS} filas")
            if not _ID.fullmatch(g("ext_id")): raise PasarError(f"CSV, línea {n}: ext_id no es un id de TCGdex (p. ej. swsh3-136)")
            if not re.fullmatch(r"[0-9]{1,5}", g("cantidad")) or not 1 <= int(g("cantidad")) <= col.MAX_CANT:
                raise PasarError(f"CSV, línea {n}: cantidad debe ser un entero entre 1 y {col.MAX_CANT}")
            try: lote = col.lote(g("acabado") or "normal", g("estado"), g("idioma"), clave)
            except col.ColeccionError as e: raise PasarError(f"CSV, línea {n}: {e.msg}") from None
            filas.append((g("ext_id"), int(g("cantidad")), lote))
    except csv.Error as e: raise PasarError(f"CSV mal formado ({e})") from None
    if not filas: raise PasarError("CSV: no tiene filas")
    try: n = col._nombre(nombre); col._libre(c, n)
    except col.ColeccionError as e: raise PasarError(e.msg) from None
    conocidas = {r[0] for r in c.execute("SELECT ext_id FROM impresion WHERE juego='pokemon' AND ext_id IS NOT NULL")}
    faltan = sorted({x for x, _, _ in filas} - conocidas)
    if len(faltan) > MAX_RED_PASAR: raise PasarError(f"{len(faltan)} cartas que Fortuna no conoce (máximo {MAX_RED_PASAR}): importa por partes")
    sin, nuevas = [], []
    for x in faltan:
        try: y = _ficha(cliente or (cliente := Cliente()), x)
        except rb.NoEncontrada: y = None
        except rb.NoDisponible as e: raise PasarError(f"TCGdex no disponible ({e}): no se ha cambiado nada") from None
        if y: nuevas.append(y)
        else: sin.append(x)
    if nuevas:
        with c: _guardar(c, nuevas)
    lotes = Counter()
    for x, q, (a, e, i) in filas:
        if x not in sin: lotes[("pk:" + x, a, e, i)] += q
    informe = dict(simulado=simular, coleccion=n, filas=len(filas), copias=sum(q for _, q, _ in filas), lotes=len(lotes), sin_emparejar=sin)
    if simular: return informe
    if sin: raise PasarError(f"{len(sin)} cartas que no están en TCGdex (no se ha cambiado nada): {', '.join(sin[:30])}")
    if any(q > col.MAX_CANT for q in lotes.values()): raise PasarError(f"un lote pasa de {col.MAX_CANT} copias (no se ha cambiado nada)")
    t = db.ahora()
    with c:
        k = c.execute("INSERT INTO coleccion(nombre,origen,creado,juego) VALUES (?,'propia',?,'pokemon')", (n, t)).lastrowid
        c.executemany("INSERT INTO copia VALUES (?,?,?,?,?,?,?,?)", [(k, i, a, e, idi, q, t, t) for (i, a, e, idi), q in sorted(lotes.items())])
        c.execute("INSERT INTO ajuste VALUES (?,?)", (CLAVE_PASAR, json.dumps(dict(fecha=t, coleccion=k))))
        db.auditar(c, "cli", CLAVE_PASAR, f"{k} «{n}»: {len(lotes)} lotes, {informe['copias']} copias")
    return dict(informe, id=k, en_fortuna=c.execute("SELECT COALESCE(SUM(cantidad),0) FROM copia WHERE coleccion_id=?", (k,)).fetchone()[0])


def revertir(c) -> dict: return rb.revertir(c, CLAVE_PASAR, clave)


# --- Mazos (P1): lista en formato PTCG Live y reglas de construcción del reglamento (p. 22-26) ---
MAZO, COPIAS = 60, 4
# Dato con fecha, no regla: la rotación cambia cada año. Estándar 2026-27 = marca H en adelante (Bulbapedia, «2026-27 Standard format»),
# POR CONFIRMAR con las Tournament Rules de Play! Pokémon (JustInBasil dice «I o posterior»). Por eso validar() solo avisa.
LEGALIDAD = {"std": dict(marca_minima="H", desde="2026-04-10", leido="2026-11-28", estado="por confirmar",
                         fuente="Bulbapedia, 2026-27 Standard format"),
             "exp": dict(marca_minima=None, leido="2026-11-28", estado="por confirmar",
                         fuente="Bulbapedia: sin rotación, de Negro y Blanco en adelante y con prohibidas (no se comprueba)")}
_LINEA = re.compile(r"^([0-9]{1,2})\s+(.+?)(?:\s+([A-Z][A-Z0-9]{1,5}(?:-[A-Z0-9]{1,4})?)\s+([A-Za-z0-9]{1,6}))?$")
_SECCION = re.compile(r"^(pok[eé]mon|trainer|entrenador|energy|energ[ií]a)\s*:\s*[0-9]{1,3}$", re.I)
_TOTAL = re.compile(r"^total cards\s*:\s*[0-9]{1,3}$", re.I)
SECCIONES = {"pokemon": "pokemon", "trainer": "trainer", "entrenador": "trainer", "energy": "energy", "energia": "energy"}
_BASICAS = {db.sin_tildes(n) for n in basicas}
ACE_SPEC = ("ace spec", "as tactico")   # trainerType de TCGdex en inglés y (supuesto) en español


class ListaInvalida(ValueError): pass


def parse_ptcgl(txt) -> list:
    """«4 Charmander SVI 26» (PTCG Live / Limitless) -> [{n, nombre, set, num, sec}]: set y número son opcionales («4 Iono») y las
    cabeceras «Pokémon: 12» marcan la sección. Todo o nada: una línea que no se entiende -> ListaInvalida con su número."""
    if len(txt) > 20_000: raise ListaInvalida("la lista pasa de 20 000 caracteres")
    out, sec = [], None
    for i, l in enumerate(txt.splitlines(), 1):
        l = l.strip()
        if not l or _TOTAL.match(l): continue
        if m := _SECCION.match(l):
            sec = SECCIONES[db.sin_tildes(m[1])]; continue
        m = _LINEA.match(l)
        if not m or not 1 <= int(m[1]) <= MAZO or len(m[2]) > 100: raise ListaInvalida(f"línea {i}: se esperaba «4 Charmander SVI 26»")
        out.append(dict(n=int(m[1]), nombre=m[2], set=m[3], num=m[4], sec=sec))
    if not out: raise ListaInvalida("la lista no tiene cartas")
    return out


def _energia_basica(x):
    d = x.get("datos") or {}
    if d.get("et"): return db.sin_tildes(d["et"]) == "normal" and db.sin_tildes(d.get("cat") or "") in ("energy", "energia")
    return db.sin_tildes(x["nombre"]) in _BASICAS


def validar(lineas, formato=None) -> dict:
    """lineas: las de parse_ptcgl, cada una con `datos` (su ficha de carta_ext) si se conoce. Reglas: 60 cartas exactas; 4 copias por
    nombre (el nombre mostrado, no la clave de propiedad: dos «Pikachu» distintos cuentan juntos) salvo Energía Básica; al menos 1
    Pokémon Básico; 1 ACE SPEC; 1 Radiante. Sin ficha no se sabe si es Básico o ACE SPEC: se avisa, no se bloquea. Con formato, la marca
    de regulación según LEGALIDAD (por confirmar: solo aviso). -> {errores, avisos}."""
    err, avi = [], []
    if (t := sum(x["n"] for x in lineas)) != MAZO: err.append(f"el mazo tiene {t} cartas: tienen que ser exactamente {MAZO}")
    copias, nombres = Counter(), {}
    for x in lineas:
        if _energia_basica(x): continue
        k = db.sin_tildes(x["nombre"]); copias[k] += x["n"]; nombres.setdefault(k, x["nombre"])
    err += [f"{nombres[k]}: {q} copias (máximo {COPIAS} por nombre, salvo Energía Básica)" for k, q in sorted(copias.items()) if q > COPIAS]
    sin = [x["nombre"] for x in lineas if not x.get("datos")]
    if not any(db.sin_tildes((x.get("datos") or {}).get("fase") or "") in ("basic", "basico") for x in lineas) and not sin:
        err.append("tiene que haber al menos 1 Pokémon Básico")
    if (k := sum(x["n"] for x in lineas if db.sin_tildes((x.get("datos") or {}).get("tt") or "") in ACE_SPEC)) > 1:
        err.append(f"solo puede haber 1 carta ACE SPEC (hay {k})")
    if (k := sum(x["n"] for x in lineas if re.search(r"(?i)^radiant\s|\sradiante$", x["nombre"]))) > 1:
        err.append(f"solo puede haber 1 Pokémon Radiante (hay {k})")
    if sin: avi.append(f"{len(sin)} cartas sin ficha de TCGdex (no se comprueba si son Básicas ni ACE SPEC): {', '.join(sin[:10])}")
    leg = LEGALIDAD.get(formato) or {}
    if m := leg.get("marca_minima"):
        fuera = sorted({x["nombre"] for x in lineas if (r := (x.get("datos") or {}).get("reg")) and r < m and not _energia_basica(x)})
        if fuera: avi.append(f"marca anterior a {m}, fuera de {formatos[formato]} según {leg['fuente']} ({leg['leido']}, {leg['estado']}): {', '.join(fuera)}")
    return dict(errores=err, avisos=avi)
