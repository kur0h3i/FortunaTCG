"""Riftbound (J2): el catálogo entero de Riftcodex en local (impresion 'rb:<id de Riftcodex>' + carta_ext), así que buscar y dar de alta
funciona sin red; precios de TCGplayer vía tcgcsv, solo en USD (no hay EUR gratis verificado); imágenes del CDN de Riot apagadas por
defecto (FORTUNA_IMAGENES_RIFTBOUND=1 las enciende); y la colección de GatheRs entra con `pasar-a-propia --juego riftbound --csv`."""
import html, json, re, sqlite3, time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import httpx
from .. import coleccion as col, db, inventario as inv, precios as pr
from ..pasar import PasarError

clave, nombre, listo = "riftbound", "Riftbound", True
acabados = col.ACABADOS["riftbound"]
img_hosts, imagenes = ("https://cmsassets.rgpub.io",), False
filtros = False
mazos = precons = generador = True   # mazos propios (guardados desde un precon), precons y propuesta sin guardar (generador)
fuente = "tcgcsv"
DOMINIOS = ("Fury", "Calm", "Mind", "Body", "Chaos", "Order")
formatos = {"std": "Construido", "otro": "Otro"}
basicas = frozenset(d + " Rune" for d in DOMINIOS)   # las runas básicas: ilimitadas, vienen en cualquier caja

RIFTCODEX, TCGCSV = "https://api.riftcodex.com", "https://tcgcsv.com/tcgplayer/89"   # 89 = Riftbound en TCGplayer
CABECERAS = {"User-Agent": "Fortuna/0.1 (gestor personal de colecciones)", "Accept": "application/json"}
PAUSA = 1.0                       # s entre peticiones: como mucho 1 por segundo (Riftcodex no publica límites; tcgcsv pide no apretar)
TAM, PAGINAS_MAX = 100, 40        # ~1 451 cartas: 15 páginas de 100
VIGENCIA_CATALOGO = timedelta(days=7)
VERSION_CATALOGO = "4"            # sube cuando _carta guarda un campo nuevo: el catálogo de otra versión se vuelve a descargar (2: artista y texto; 3: nombre del set; 4: supertipo, tags y coste)
SUBTIPO = {"Normal": "normal", "Foil": "foil"}
IMG = "https://cmsassets.rgpub.io/"
# riftbound_id: set-número[sufijo]-total, p. ej. ogn-011-298, unl-229*-219, ogn-011a-298. NO es único (Yasuo y Yasuo (Metal) lo comparten)
_ID = re.compile(r"^([a-z0-9]{2,6})-([0-9]{1,4})([a-z*]{0,4})(?:-[0-9]{1,4})?$")
_NUM_CSV = re.compile(r"^[0-9A-Za-z*-]{1,10}$")   # CollectorNumber del CSV de GatheRs: «229*» es la firmada (Magic no admite «*»)
_CLAVE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")   # el id de Riftcodex: la clave interna
CLAVE_PASAR, NOMBRE_PASAR = "pasar_a_propia_riftbound", "Riftbound"


def moneda(): return "USD"


class NoDisponible(Exception): pass
class NoEncontrada(NoDisponible): pass   # HTTP 404: esa carta no está (no es que la fuente haya caído)


class Cliente:
    """GET de JSON con User-Agent propio, una pausa entre peticiones y sin seguir redirecciones (Pokémon lo reutiliza con otra pausa)."""
    pausa = PAUSA

    def __init__(self, transport=None, dormir=time.sleep):
        self._h = httpx.Client(headers=CABECERAS, timeout=20, transport=transport, follow_redirects=False); self._dormir = dormir

    def get(self, url, **params):
        self._dormir(self.pausa)
        try: r = self._h.get(url, params=params or None)
        except httpx.HTTPError as e: raise NoDisponible(f"{url}: {e}") from None
        if r.status_code == 404: raise NoEncontrada(f"{url}: HTTP 404")
        if r.status_code != 200: raise NoDisponible(f"{url}: HTTP {r.status_code}")
        try: return r.json()
        except ValueError: raise NoDisponible(f"{url}: la respuesta no es JSON") from None


def clave_propiedad(n):
    """El nombre sin el sufijo de variante entre paréntesis («Jinx (Signature)» -> «Jinx»): lo que cuenta para tener la carta."""
    return re.sub(r"\s*\([^()]*\)\s*$", "", n).strip() or n


def _txt(v, n=60): return v[:n] if isinstance(v, str) else None


def _reglas(v, n=1500):
    """Texto de reglas de Riftcodex (puede traer HTML, <br />, entidades y símbolos «:rb_might:») -> texto plano: sin etiquetas, <br> y
    </p> como salto de línea, «:rb_might:» como «[Might]» y «[Reaction]» tal cual. La pantalla lo pinta con textContent."""
    if not isinstance(v, str): return None
    v = re.sub(r"(?i)<br\s*/?>|</p\s*>", "\n", v)
    v = html.unescape(re.sub(r"<[^>]*>", "", v))
    v = re.sub(r":rb_([a-z0-9_]{1,30}):", lambda m: "[" + m[1].replace("_", " ").capitalize() + "]", v)
    v = "\n".join(" ".join(l.split()) for l in v.splitlines()).strip()
    return re.sub(r"\n{3,}", "\n\n", v)[:n] or None


def _carta(x):
    """Una carta de Riftcodex -> dict para impresion/carta_ext, o None si no tiene forma de carta (son datos de fuera)."""
    if not isinstance(x, dict): return None
    rid, nom = str(x.get("riftbound_id") or "").strip().lower(), x.get("name")
    if not isinstance(nom, str) or not 1 <= len(nom.strip()) <= 200: return None
    m, nom, tcg = _ID.fullmatch(rid), nom.strip(), str(x.get("tcgplayer_id") or "")
    tcg = int(tcg) if tcg.isdigit() and len(tcg) <= 10 else None
    k = str(x.get("id") or "")
    k = k if _CLAVE.fullmatch(k) else f"tcg{tcg}" if tcg else None
    cl, md, me, st, tx = (x.get(k) if isinstance(x.get(k), dict) else {} for k in ("classification", "metadata", "media", "set", "text"))
    s = str(st.get("set_id") or "").lower()
    s = s if inv._SET.match(s) else m[1] if m else None
    num = str(x.get("collector_number") if x.get("collector_number") is not None else "")
    num = num if inv._NUM.match(num) else m[2] + m[3] if m else None
    if not k or not s or not num: return None
    img = me.get("image_url")
    img = img if isinstance(img, str) and img.startswith(IMG) and len(img) < 300 and not any(ch in img for ch in "\"'<> ") else None
    dom = [d[:30] for d in cl["domain"] if isinstance(d, str)][:4] if isinstance(cl.get("domain"), list) else []
    at = x.get("attributes") if isinstance(x.get("attributes"), dict) else {}
    tg = [t[:40] for t in x["tags"] if isinstance(t, str)][:10] if isinstance(x.get("tags"), list) else []
    return dict(id=k, s=s, n=num, nombre=nom, tcg=tcg, clave=clave_propiedad(nom),
                datos=dict(name=nom, s=s, n=num, rid=rid if m else None, r=_txt(cl.get("rarity")), t=_txt(cl.get("type")), dom=dom, img=img,
                           alt=md.get("alternate_art") is True, sig=md.get("signature") is True,
                           a=_txt(me.get("artist"), 80), set_nombre=_txt(st.get("label"), 80), tx=_reglas(tx.get("rich") if isinstance(tx.get("rich"), str) else tx.get("plain")),
                           st=_txt(cl.get("supertype")), tg=tg, en=_coste(at.get("energy")), mi=_coste(at.get("might")), po=_coste(at.get("power"))))


def _coste(v): return v if type(v) is int and 0 <= v < 100 else None


MAZO_MIN, RUNAS, CAMPOS, COPIAS = 40, 12, 3, 3   # Deckbuilding Primer (playriftbound.com), leído el 28-11-2026


def _campeon(d) -> str:
    """El nombre de campeón de una carta: lo que va antes de « - » o «, » («Rumble - Mechanized Menace» -> Rumble). Los tags no se usan:
    pueden traer también la región (supuesto) y casarían campeones distintos."""
    return re.split(r"\s+[-–]\s+|,\s+", clave_propiedad(d.get("name") or ""))[0].casefold()


def validar(lineas) -> dict:
    """lineas: [(copias, datos de carta_ext)]. Reglas de construcción: 1 Leyenda; 40 cartas o más en el mazo, con el Campeón (unidad
    Champion con el nombre de la Leyenda); 12 runas; 3 campos de batalla de nombres distintos; 3 copias por carta (las variantes cuentan
    juntas); solo los dominios de la Leyenda o incoloras. Las runas no tienen límite de copias (solo suman 12). Aún no comprueba
    prohibidas ni cartas Signature (pendiente de leer las Core Rules). -> {errores, avisos}: sin errores, el mazo es legal."""
    err, avi, por = [], [], defaultdict(list)
    for n, d in lineas: por[d.get("t")].append((n, d))
    leyendas, campos, runas = por.pop("Legend", []), por.pop("Battlefield", []), por.pop("Rune", [])
    mazo = [x for v in por.values() for x in v]
    if (k := sum(n for n, _ in leyendas)) != 1: err.append(f"tiene que haber 1 Leyenda (hay {k})")
    ley = leyendas[0][1] if k == 1 else None
    dom = set(ley.get("dom") or []) if ley else set()
    if (total := sum(n for n, _ in mazo)) < MAZO_MIN: err.append(f"el mazo tiene {total} cartas: mínimo {MAZO_MIN} (con el Campeón)")
    if ley and not any("Champion" in (d.get("st") or "") and _campeon(d) == _campeon(ley) for _, d in mazo):
        err.append(f"falta el Campeón elegido: una unidad Campeón con el nombre de la Leyenda ({ley.get('name')})")
    if (r := sum(n for n, _ in runas)) != RUNAS: err.append(f"tiene que haber {RUNAS} runas (hay {r})")
    if sum(n for n, _ in campos) != CAMPOS or len({clave_propiedad(d.get("name") or "") for _, d in campos}) != CAMPOS:
        err.append(f"tiene que haber {CAMPOS} campos de batalla con nombres distintos")
    copias = Counter()
    for n, d in mazo: copias[clave_propiedad(d.get("name") or "")] += n
    err += [f"{x}: {q} copias (máximo {COPIAS})" for x, q in sorted(copias.items()) if q > COPIAS]
    if ley:
        fuera = sorted({d.get("name") or "?" for _, d in mazo + runas if set(d.get("dom") or []) - {"Colorless"} - dom})
        err += [f"{x}: de un dominio que no es de la Leyenda ({', '.join(sorted(dom))})" for x in fuera]
    if sin := sorted({d.get("name") or "?" for _, d in mazo if not d.get("t")}): avi.append(f"cartas sin tipo en el catálogo: {', '.join(sin)}")
    return dict(errores=err, avisos=avi)


def catalogo(c, cliente, forzar=False) -> dict:
    """Descarga el catálogo de Riftcodex (todas las páginas) y lo guarda; si tiene menos de 7 días, no pide nada. Sin red -> NoDisponible."""
    r = c.execute("SELECT valor FROM ajuste WHERE clave='catalogo_riftbound'").fetchone()
    v = c.execute("SELECT valor FROM ajuste WHERE clave='catalogo_riftbound_v'").fetchone()
    if not forzar and r and v and v[0] == VERSION_CATALOGO and datetime.fromisoformat(r[0]) > datetime.now(timezone.utc) - VIGENCIA_CATALOGO:
        return dict(cartas=None, descartadas=0)
    cartas, malas = {}, 0
    for pagina in range(1, PAGINAS_MAX + 1):
        r = cliente.get(RIFTCODEX + "/cards", page=pagina, size=TAM)
        items = r if isinstance(r, list) else next((r[k] for k in ("items", "data", "results") if isinstance(r.get(k), list)), []) if isinstance(r, dict) else []
        for x in items:
            y = _carta(x)
            if y: cartas[y["id"]] = y
            else: malas += 1
        if len(items) < TAM or isinstance(r, dict) and type(r.get("pages")) is int and pagina >= r["pages"]: break
    if not cartas: raise NoDisponible("Riftcodex no devolvió ninguna carta")
    t = db.ahora()
    with c:
        c.executemany("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id,tcgplayer_id,clave) VALUES (?,?,?,?,'riftbound',?,?,?) "
                      "ON CONFLICT(gathers_id) DO UPDATE SET set_code=excluded.set_code, collector=excluded.collector, nombre=excluded.nombre, "
                      "tcgplayer_id=excluded.tcgplayer_id, clave=excluded.clave",
                      [("rb:" + y["id"], y["s"], y["n"], y["nombre"], y["id"], y["tcg"], y["clave"]) for y in cartas.values()])
        c.executemany("INSERT OR REPLACE INTO carta_ext VALUES ('riftbound',?,?,?)",
                      [(y["id"], json.dumps(y["datos"], ensure_ascii=False), t) for y in cartas.values()])
        # lo que ya no está en el catálogo (p. ej. las 'rb:<riftbound_id>' de antes) y nada usa: fuera, o pasar() las vería como variantes
        c.execute("DELETE FROM impresion WHERE juego='riftbound' AND gathers_id NOT IN (SELECT value FROM json_each(?)) "
                  "AND gathers_id NOT IN (SELECT impresion_id FROM copia UNION SELECT impresion_id FROM compra "
                  "UNION SELECT impresion_id FROM deseo WHERE impresion_id IS NOT NULL)", (json.dumps(["rb:" + i for i in cartas]),))
        c.execute("DELETE FROM carta_ext WHERE juego='riftbound' AND ext_id NOT IN (SELECT ext_id FROM impresion WHERE juego='riftbound' AND ext_id IS NOT NULL)")
        c.execute("INSERT OR REPLACE INTO ajuste VALUES ('catalogo_riftbound', ?)", (t,))
        c.execute("INSERT OR REPLACE INTO ajuste VALUES ('catalogo_riftbound_v', ?)", (VERSION_CATALOGO,))
    return dict(cartas=len(cartas), descartadas=malas)


def buscar(c, cliente, q):
    """Nombres del catálogo local que contienen q (sin mayúsculas ni tildes), primero los que empiezan por q. No pide nada a la red."""
    n = db.sin_tildes(q.strip())
    nombres = [r[0] for r in c.execute("SELECT DISTINCT nombre FROM impresion WHERE juego='riftbound' AND sin_tildes(nombre) LIKE ? ESCAPE '\\'", (col.like(q),))]
    vacio = not c.execute("SELECT 1 FROM impresion WHERE juego='riftbound' LIMIT 1").fetchone()
    return dict(nombres=sorted(nombres, key=lambda x: (not db.sin_tildes(x).startswith(n), x.casefold()))[:20], fuente="local", sin_red=False,
                aviso="El catálogo de Riftbound está vacío: pulsa «Actualizar precios», que lo descarga de Riftcodex." if vacio else None)


def impresiones(c, cliente, nombre):
    """Las impresiones del catálogo con ese nombre exacto (sin mayúsculas ni tildes), con su variante. Las que Riftcodex repite (mismo
    riftbound_id, set, número y nombre, p. ej. VEN 61) salen una vez: la que tiene tcgplayer_id o, si ninguna, la primera."""
    n = db.sin_tildes(nombre.strip()); out = {}
    for g, s, num, nom, tcg, d in c.execute("SELECT i.gathers_id, i.set_code, i.collector, i.nombre, i.tcgplayer_id, e.datos FROM impresion i "
                                            "LEFT JOIN carta_ext e ON e.juego='riftbound' AND e.ext_id=i.ext_id WHERE i.juego='riftbound' "
                                            "ORDER BY i.set_code, CAST(i.collector AS INTEGER), i.collector, i.nombre, i.gathers_id"):
        if db.sin_tildes(nom) != n: continue
        d = json.loads(d) if d else {}
        k = (d["rid"], s, num, nom) if d.get("rid") else g
        if k in out and (out[k][1] or not tcg): continue   # ya está la buena; si no, la de tcgplayer_id ocupa su sitio
        variante = [v for k_, v in (("alt", "arte alternativo"), ("sig", "firmada")) if d.get(k_)]
        out[k] = (dict(scryfall_id=None, set=s.upper(), numero=num, nombre=" · ".join([nom] + variante), impresion_id=g, img=d.get("img")), tcg)
    return dict(impresiones=[x for x, _ in out.values()], sin_red=False)


def actualizar_precios(c, cliente, forzar=False) -> dict:
    """Catálogo (si tiene más de 7 días) y precio de mercado de TCGplayer (tcgcsv, USD) de todo el catálogo si tienes alguna copia: 1 petición de grupos y 1
    por grupo, como mucho cada 24 h. Si una fuente cae, se quedan el catálogo y los precios guardados, con su fecha, y se avisa."""
    aviso = None
    # el catálogo primero, antes del corte de «precios de hoy»: si es de otra VERSION_CATALOGO o tiene más de 7 días se baja aunque los
    # precios estén al día (si no, no pide nada)
    try: catalogo(c, cliente)
    except NoDisponible as e: aviso = f"Riftcodex no disponible ({e}): se usa el catálogo guardado"
    fecha = pr.ultima(c, clave)
    if not forzar and fecha and datetime.fromisoformat(fecha) > datetime.now(timezone.utc) - pr.VIGENCIA:
        return dict(al_dia=True, fecha=fecha, pedidas=0, aviso=aviso)
    tcg = {}
    # sin copias no se pide nada; con alguna, el precio de todo el catálogo: tcgcsv da el grupo entero igual (mismas peticiones), y así el
    # buscador enseña lo que cuesta una carta que no tienes
    hay = c.execute("SELECT 1 FROM copia p JOIN impresion i ON i.gathers_id=p.impresion_id WHERE i.juego='riftbound' LIMIT 1").fetchone()
    for imp, t in c.execute("SELECT gathers_id, tcgplayer_id FROM impresion WHERE juego='riftbound' AND tcgplayer_id IS NOT NULL") if hay else ():
        tcg.setdefault(t, []).append(imp)
    if not tcg: return dict(al_dia=True, fecha=fecha, pedidas=0, aviso=aviso)
    filas = {}
    try:
        grupos = cliente.get(TCGCSV + "/groups").get("results") or []
        for gid in [g["groupId"] for g in grupos if isinstance(g, dict) and type(g.get("groupId")) is int]:
            for p in cliente.get(f"{TCGCSV}/{gid}/prices").get("results") or []:
                if not isinstance(p, dict): continue
                a, v = SUBTIPO.get(p.get("subTypeName")), p.get("marketPrice")
                if a and p.get("productId") in tcg and type(v) in (int, float) and 0 <= v < 1_000_000:
                    for imp in tcg[p["productId"]]: filas[(imp, a)] = round(v * 100)
    except (NoDisponible, AttributeError, TypeError) as e:
        return dict(al_dia=False, fecha=fecha, pedidas=0, aviso=f"tcgcsv no disponible ({e}): se usan los precios guardados")
    t = db.ahora()
    with c:
        c.executemany("DELETE FROM precio WHERE impresion_id=? AND fuente=?", [(i, fuente) for l in tcg.values() for i in l])
        c.executemany("INSERT INTO precio VALUES (?,?,'USD',?,?,?)", [(i, a, v, fuente, t) for (i, a), v in filas.items()])
        c.execute("INSERT OR REPLACE INTO ajuste VALUES ('precios_riftbound', ?)", (t,))
        pr.guardar_diario(c)
    con_precio, mias = {i for i, _ in filas}, {r[0] for r in c.execute("SELECT impresion_id FROM copia")}
    tuyas = [set(l) for l in tcg.values() if mias & set(l)]   # el informe cuenta lo que tienes, como antes; el resto es para el buscador
    return dict(al_dia=True, fecha=t, pedidas=len(tuyas), no_encontradas=sum(1 for l in tuyas if not con_precio & l), aviso=aviso)


def _partir(num):
    """«011a» -> («11», «a»): el número sin ceros delante y el sufijo de variante (a, alt, *)."""
    m = re.fullmatch(r"0*([0-9]+)([a-z*]*)", num.lower())
    return (m[1], m[2]) if m else (num.lower(), "")


def _elegir(cand, suf):
    """Desempata las variantes con el mismo set y número. Con sufijo en el CSV: la de ese sufijo en el riftbound_id o, si no, «*» la
    firmada y «a»/«alt» la de arte alternativo. Sin sufijo: la base (sin sufijo, arte alternativo ni firma y, si aún hay varias, sin
    «(…)» en el nombre, como «Yasuo» frente a «Yasuo (Metal)», que comparten riftbound_id). Devuelve las que quedan."""
    if len(cand) <= 1: return cand
    if suf: r = [x for x in cand if x["suf"] == suf] or [x for x in cand if (x["sig"] if suf == "*" else x["alt"] and suf in ("a", "alt"))]
    else:
        base = [x for x in cand if not (x["suf"] or x["alt"] or x["sig"])]
        r = [x for x in base if clave_propiedad(x["nombre"]) == x["nombre"]] if len(base) > 1 else base
    # Riftcodex repite cartas (VEN): mismo riftbound_id (el nombre puede variar: «Akali - Rogue Assassin» / «Rogue Assassin»), una con
    # tcgplayer_id y otra sin él; vale la que lo tiene (si no, ambigua). Sin riftbound_id, el mismo nombre. Otro riftbound_id (OPP): ambigua
    if len(r) > 1 and len({x["rid"] or x["nombre"] for x in r}) == 1 and len(con := [x for x in r if x["tcg"]]) == 1: return con
    return r


def _candidatas(xs):
    return "; ".join(f"{x['nombre']} [{x['rid'] or 'sin riftbound_id'}, " + (f"tcgplayer {x['tcg']}" if x["tcg"] else "sin tcgplayer_id") + "]" for x in xs)


def _emparejar(c, filas):
    """[(set, número, normal, foil)] del CSV -> (Counter {(impresión, acabado): copias}, [filas sin emparejar o ambiguas, como «VEN 61 …»]),
    cruzando set + número con el catálogo (primero por el número del riftbound_id, luego por collector_number) y desempatando con
    _elegir. None si el catálogo está vacío."""
    por_id, por_num = {}, {}
    for g, s, num, nom, tcg, d in c.execute("SELECT i.gathers_id, i.set_code, i.collector, i.nombre, i.tcgplayer_id, e.datos FROM impresion i "
                                            "LEFT JOIN carta_ext e ON e.juego='riftbound' AND e.ext_id=i.ext_id WHERE i.juego='riftbound'"):
        d = json.loads(d) if d else {}
        m = _ID.fullmatch(d.get("rid") or "")
        x = dict(g=g, nombre=nom, rid=d.get("rid"), tcg=tcg, alt=d.get("alt") is True, sig=d.get("sig") is True, suf=m[3] if m else _partir(num)[1])
        if m: por_id.setdefault((s, _partir(m[2])[0]), []).append(x)
        por_num.setdefault((s, _partir(num)[0]), []).append(x)
    if not por_num: return None
    lotes, sin = Counter(), []
    for s, num, q, f in filas:
        n_, suf = _partir(num)
        cand = por_id.get((s, n_)) or por_num.get((s, n_)) or []
        elegida = _elegir(cand, suf)
        if len(elegida) != 1:
            sin.append(f"{s.upper()} {num}" + (f" (ambigua, el CSV no dice cuál: {_candidatas(elegida or cand)})" if cand else "")); continue
        for a, x in (("normal", q), ("foil", f)):
            if x: lotes[(elegida[0]["g"], a)] += x
    return lotes, sin


def pasar(c, texto, nombre=NOMBRE_PASAR, simular=False) -> dict:
    """La colección de Riftbound de GatheRs (su CSV: Set,CollectorNumber,Quantity,FoilQuantity,Provider) pasa a una colección propia de
    Riftbound, cruzando set + número con el catálogo (primero por el número del riftbound_id, luego por collector_number) y desempatando
    las variantes con _elegir; si aun así hay varias (p. ej. reimpresiones de OPP con el mismo número y otro total en el riftbound_id), no
    se adivina: la fila sale como ambigua con sus candidatas. Todo o nada: una fila sin emparejar (o ambigua) aborta sin cambiar nada. Lo hecho queda en ajuste para --revertir."""
    if c.execute("SELECT 1 FROM ajuste WHERE clave=?", (CLAVE_PASAR,)).fetchone(): raise PasarError("Riftbound ya se pasó; usa --revertir --juego riftbound antes de repetirlo")
    try: filas = inv.parse_csv(texto, _NUM_CSV)
    except inv.CsvInvalido as e: raise PasarError(f"CSV de GatheRs: {e}") from None
    try: n = col._nombre(nombre); col._libre(c, n)
    except col.ColeccionError as e: raise PasarError(e.msg) from None
    emp = _emparejar(c, filas)
    if emp is None: raise PasarError("el catálogo de Riftbound está vacío: python -m fortuna.cli riftbound-catalogo")
    lotes, sin = emp
    informe = dict(simulado=simular, coleccion=n, filas=len(filas), normal=sum(f[2] for f in filas), foil=sum(f[3] for f in filas),
                   lotes=len(lotes), sin_emparejar=sin)
    if simular: return informe
    if sin: raise PasarError(f"{len(sin)} filas sin emparejar con el catálogo (no se ha cambiado nada): {' | '.join(sin[:30])}")
    if any(q > col.MAX_CANT for q in lotes.values()): raise PasarError(f"un lote pasa de {col.MAX_CANT} copias (no se ha cambiado nada)")
    t = db.ahora()
    with c:
        k = c.execute("INSERT INTO coleccion(nombre,origen,creado,juego) VALUES (?,'propia',?,'riftbound')", (n, t)).lastrowid
        c.executemany("INSERT INTO copia VALUES (?,?,?,'','',?,?,?)", [(k, i, a, q, t, t) for (i, a), q in sorted(lotes.items())])
        c.execute("INSERT INTO ajuste VALUES (?,?)", (CLAVE_PASAR, json.dumps(dict(fecha=t, coleccion=k))))
        db.auditar(c, "cli", "pasar_a_propia_riftbound", f"{k} «{n}»: {len(lotes)} lotes, {informe['normal']}+{informe['foil']} copias")
    hay = dict(c.execute("SELECT acabado, SUM(cantidad) FROM copia WHERE coleccion_id=? GROUP BY 1", (k,)).fetchall())
    return dict(informe, id=k, en_fortuna=dict(normal=hay.get("normal", 0), foil=hay.get("foil", 0)))   # la comprobación: igual que normal y foil


def importar(c, texto, k, modo="anadir", simular=False, ip=None) -> dict:
    """El CSV de colección de Riftbound (Set,CollectorNumber,Quantity,FoilQuantity,Provider, p. ej. Provider=RiftboundSQLite) en la
    colección propia k (fila de coleccion, ya validada): Quantity entra como normal y FoilQuantity como foil, emparejando como pasar().
    Lo que no está en el catálogo (o es ambiguo) no aborta: sale en no_encontradas. anadir suma; reemplazar vacía antes la colección.
    simular: solo el informe, sin tocar nada. Lo demás, todo o nada en una transacción, con auditoría."""
    try: filas = inv.parse_csv(texto, _NUM_CSV)
    except inv.CsvInvalido as e: raise col._mal(e.linea, e.msg) from None
    emp = _emparejar(c, filas)
    if emp is None: raise col._mal(0, "el catálogo de Riftbound está vacío: pulsa «Actualizar precios», que lo descarga")
    lotes, sin = emp
    antes = {(i, a): q for i, a, q in c.execute("SELECT impresion_id, acabado, cantidad FROM copia WHERE coleccion_id=? AND estado='' AND idioma=''", (k["id"],))}
    hay = c.execute("SELECT COALESCE(SUM(cantidad),0) FROM copia WHERE coleccion_id=?", (k["id"],)).fetchone()[0]
    normal, foil = sum(f[2] for f in filas), sum(f[3] for f in filas)
    informe = dict(simulado=simular, modo=modo, coleccion=k["nombre"], filas=len(filas), normal=normal, foil=foil, total=normal + foil,
                   lotes=len(lotes), copias=sum(lotes.values()), no_encontradas=sin, quitadas=hay if modo == "reemplazar" else 0)
    if any(q + (0 if modo == "reemplazar" else antes.get(x, 0)) > col.MAX_CANT for x, q in lotes.items()):
        raise col._mal(0, f"como mucho {col.MAX_CANT} copias por lote")
    if simular: return informe
    if not lotes: raise col._mal(0, "ninguna fila está en el catálogo de Riftbound")
    t = db.ahora()
    try:
        with c:
            if modo == "reemplazar": c.execute("DELETE FROM copia WHERE coleccion_id=?", (k["id"],))
            c.executemany("INSERT INTO copia VALUES (?,?,?,'','',?,?,?) ON CONFLICT(coleccion_id,impresion_id,acabado,estado,idioma) DO UPDATE SET "
                          "cantidad=cantidad+excluded.cantidad, cambiado=excluded.cambiado", [(k["id"], i, a, q, t, t) for (i, a), q in sorted(lotes.items())])
            db.auditar(c, ip, "copias_importadas", f"riftbound {modo}: {len(lotes)} lotes, {informe['copias']} copias en {k['id']}"
                       + (f"; {len(sin)} no encontradas" if sin else ""))
    except sqlite3.IntegrityError as e: raise col.ColeccionError(422, f"no se aplica: {e}; no se ha cambiado nada", linea=0) from None
    return informe


def revertir(c, clave_pasar=CLAVE_PASAR, juego="riftbound") -> dict:
    """Borra la colección que creó pasar() con sus copias (también lo editado en ella desde entonces); sus compras se quedan sin colección.
    Pokémon lo reutiliza con su clave."""
    r = c.execute("SELECT valor FROM ajuste WHERE clave=?", (clave_pasar,)).fetchone()
    if not r: raise PasarError(f"no hay nada de {juego} que revertir")
    e = json.loads(r[0]); k = e["coleccion"]
    # los id sin AUTOINCREMENT se reutilizan: si se borró y se creó otra con su id, esa no es la de pasar() (creado == fecha)
    es = (k, juego, e["fecha"])
    with c:
        copias = c.execute("SELECT COALESCE(SUM(p.cantidad),0) FROM copia p JOIN coleccion k ON k.id=p.coleccion_id "
                           "WHERE k.id=? AND k.juego=? AND k.creado=?", es).fetchone()[0]
        c.execute("DELETE FROM coleccion WHERE id=? AND juego=? AND creado=?", es)
        c.execute("DELETE FROM ajuste WHERE clave=?", (clave_pasar,))
        db.auditar(c, "cli", clave_pasar + "_revertido", f"{k}: {copias} copias")
    return dict(coleccion=k, copias_borradas=copias)
