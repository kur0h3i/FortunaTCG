"""Buscador global de cartas (Magic, Pokémon y Riftbound): por nombre en cualquier idioma del que haya datos, sin tildes, mayúsculas ni
puntuación. Busca en lo que Fortuna ya tiene (caché de Scryfall, impresiones de cada juego) y, si se han descargado, en los nombres
traducidos de nombres_<juego>.json junto a la BD (se sustituye entero, como combos.json; sin tocar el esquema):
- Magic: AtomicCards de MTGJSON (todas las cartas, en inglés, con su foreignData: de, es, fr, it, ja, ko, pt, ru, zhs, zht…).
- Pokémon: la lista de cartas de TCGdex en es, en, fr, de, it y pt, emparejadas por id (las de sets internacionales comparten id).
  Japonés, coreano y chino no: en TCGdex son otros sets con otros ids y no se pueden emparejar con una lista.
- Riftbound: Riftcodex solo trae inglés; no hay nada que descargar.
Solo GET (combos.py hace lo mismo con su fichero); la descarga solo ocurre cuando el usuario pulsa «Descargar»."""
import gzip, json, os, re, tempfile, zlib
from pathlib import Path
import httpx
from . import db, precios as pr, scryfall as sf

ATOMIC = "https://mtgjson.com/api/v5/AtomicCards.json.gz"
CABECERAS = {"User-Agent": "Fortuna/0.1 (gestor personal de mazos)"}
TOPE = 300_000_000            # bytes comprimidos
TCGDEX_IDIOMAS = ("es", "en", "fr", "de", "it", "pt")   # es primero: es el nombre que guarda pokemon.py
DESCARGABLE = {"mtg": "MTGJSON (AtomicCards, ~30 MB comprimido)", "pokemon": "TCGdex (6 listas de cartas, ~15 MB)"}
IDIOMA_MTGJSON = {"German": "de", "Spanish": "es", "French": "fr", "Italian": "it", "Japanese": "ja", "Korean": "ko", "Portuguese (Brazil)": "pt",
                  "Russian": "ru", "Chinese Simplified": "zhs", "Chinese Traditional": "zht"}
MIN_LOCAL, MAX_LIMITE = 5, 50
_cache = {}


class NombresError(Exception): pass


def normalizar(s) -> str:
    """«Lim-Dûl's Vault» -> «lim dul s vault»: sin tildes ni mayúsculas (db.sin_tildes) y la puntuación como espacio. Kana y CJK se quedan."""
    return " ".join(re.sub(r"[\W_]+", " ", db.sin_tildes(s)).split())


def ruta_de(c, juego) -> Path | None:
    f = next((r[2] for r in c.execute("PRAGMA database_list") if r[1] == "main"), "")
    return Path(f).parent / f"nombres_{juego}.json" if f else None


# ---------- descarga ----------
def _miembros(fp, clave):
    """Recorre los pares (nombre, valor) del objeto `clave` de un JSON enorme sin cargarlo entero (como combos._variantes con un array)."""
    dec, buf, pos, dentro = json.JSONDecoder(), "", 0, False
    while True:
        trozo = fp.read(1 << 20)
        buf = buf[pos:] + (trozo or ""); pos = 0
        if not dentro:
            i = buf.find(f'"{clave}"')
            j = buf.find("{", i) if i >= 0 else -1
            if j < 0:
                if not trozo: raise NombresError(f"el fichero no tiene «{clave}»")
                if i < 0: buf = buf[-20:]
                continue
            dentro, pos = True, j + 1
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,": pos += 1
            if pos < len(buf) and buf[pos] == "}": return
            try:
                k, p = dec.raw_decode(buf, pos)
                while p < len(buf) and buf[p] in " \t\r\n:": p += 1
                v, fin = dec.raw_decode(buf, p)
            except json.JSONDecodeError:
                if not trozo: raise NombresError("fichero cortado o mal formado")
                break
            pos = fin; yield k, v


def extraer_mtg(fp) -> dict:
    """AtomicCards (texto) -> {nombre en inglés: {t: tipo, n: {idioma: [nombres]}}}."""
    out = {}
    for nombre, caras in _miembros(fp, "data"):
        if not isinstance(nombre, str) or not 0 < len(nombre) <= 200 or not isinstance(caras, list) or not caras or not isinstance(caras[0], dict): continue
        n = {}
        for f in caras[0].get("foreignData") or []:
            l = IDIOMA_MTGJSON.get(f.get("language")) if isinstance(f, dict) else None
            if l and isinstance(f.get("name"), str) and 0 < len(f["name"]) <= 200 and f["name"] not in n.get(l, []): n.setdefault(l, []).append(f["name"])
        t = caras[0].get("type")
        out[nombre] = dict(t=t[:120] if isinstance(t, str) else None, n=n)
    return out


def _descargar_mtg(transport=None) -> dict:
    try:
        with tempfile.TemporaryFile() as tmp:
            with httpx.Client(headers=CABECERAS, timeout=120, transport=transport, follow_redirects=True) as cl, cl.stream("GET", ATOMIC) as r:
                if r.status_code != 200: raise NombresError(f"MTGJSON respondió {r.status_code}")
                n = 0
                for b in r.iter_raw():
                    n += len(b)
                    if n > TOPE: raise NombresError("el fichero de MTGJSON es demasiado grande")
                    tmp.write(b)
            tmp.seek(0)
            with gzip.open(tmp, "rt", encoding="utf-8") as fp: return extraer_mtg(fp)
    except httpx.HTTPError as e:
        raise NombresError(f"no se pudo descargar de MTGJSON: el servidor de Fortuna no tiene salida a mtgjson.com ({type(e).__name__})")
    except (OSError, EOFError, zlib.error, UnicodeDecodeError) as e:
        raise NombresError(f"el fichero de MTGJSON no se pudo leer ({type(e).__name__})")


LOCALES = ("AtomicCards.json.gz", "AtomicCards.json")   # copiados a mano junto a la BD cuando la red del servidor bloquea mtgjson.com
AYUDA_LOCAL = "Si tu red bloquea mtgjson.com, descarga AtomicCards.json.gz desde otro dispositivo y cópialo a la carpeta de datos (junto a la BD)."


def _local_mtg(carpeta):
    """(nombre del fichero, cartas) del AtomicCards copiado a mano en la carpeta de la BD, o None si no hay. NombresError si no se lee."""
    for n in LOCALES:
        f = carpeta / n
        if not f.is_file(): continue
        try:
            with (gzip.open(f, "rt", encoding="utf-8") if n.endswith(".gz") else open(f, encoding="utf-8")) as fp: return n, extraer_mtg(fp)
        except (OSError, EOFError, zlib.error, UnicodeDecodeError) as e:
            raise NombresError(f"{n} (en la carpeta de datos) no se pudo leer ({type(e).__name__})") from None
    return None


def _descargar_pokemon(cliente) -> dict:
    """Las listas de TCGdex por idioma, emparejadas por id. El nombre principal es el de es (o el de en): el que guarda pokemon.py."""
    from .juegos import pokemon as pk, riftbound as rb
    por_id, fallos = {}, []
    for l in TCGDEX_IDIOMAS:
        try: r = cliente.get(f"{pk.TCGDEX}/{l}/cards")
        except rb.NoDisponible as e: fallos.append(f"{l}: {e}"); continue
        for x in r if isinstance(r, list) else []:
            if y := pk._breve(x, l): por_id.setdefault(y["id"], {})[l] = (y["nombre"], y["datos"]["img"])
    if fallos and not por_id: raise NombresError("TCGdex no disponible: " + "; ".join(fallos[:2]))
    out = {}
    for ls in por_id.values():
        principal = (ls.get("es") or ls.get("en") or next(iter(ls.values())))[0]
        e = out.setdefault(principal, dict(t=None, n={}, img=None))
        for l, (nom, img) in ls.items():
            e["img"] = e["img"] or img
            if nom != principal and nom not in e["n"].get(l, []): e["n"].setdefault(l, []).append(nom)
    return out


def descargar(c, juego, transport=None, cliente=None) -> dict:
    """Descarga y guarda nombres_<juego>.json (fichero temporal + os.replace: si falla, sigue el anterior). NombresError si no se puede."""
    ruta = ruta_de(c, juego)
    if juego not in DESCARGABLE: raise NombresError("los datos de este juego solo traen nombres en inglés: no hay nada que descargar")
    if ruta is None: raise NombresError("la BD está en memoria: no hay dónde guardar los nombres")
    fuente = DESCARGABLE[juego]
    if juego == "mtg":
        try: cartas = _descargar_mtg(transport)
        except NombresError as e:   # sin salida a mtgjson.com (o fichero roto): el AtomicCards copiado a mano, si lo hay
            local = _local_mtg(ruta.parent)
            if not local: raise NombresError(f"{e}. {AYUDA_LOCAL}") from None
            fuente, cartas = f"MTGJSON (fichero local {local[0]})", local[1]
    else: cartas = _descargar_pokemon(cliente)
    if not cartas: raise NombresError("la descarga no trae cartas: se conservan los nombres anteriores")
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(fecha=db.ahora(), fuente=fuente, cartas=cartas), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ruta)
    return estado(c, juego)


def _leer(ruta):
    """(fecha, cartas, idiomas, índice) del fichero, en memoria mientras no cambie; None si no está. índice: [(normalizado sin espacios, principal, nombre, idioma)]."""
    if ruta is None: return None
    try: m = ruta.stat().st_mtime_ns
    except OSError: return None
    if _cache.get(ruta, (None,))[0] != m:
        try: d = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError): return None
        cartas, ix, idi = d.get("cartas") or {}, [], {}
        def entra(nombre, p, l): ix.append((normalizar(nombre).replace(" ", ""), p, nombre, l))
        for p, e in cartas.items():
            entra(p, p, None)
            for l, ns in (e.get("n") or {}).items():
                idi[l] = idi.get(l, 0) + 1
                for x in ns: entra(x, p, l)
        _cache[ruta] = (m, (d.get("fecha"), cartas, idi, ix, d.get("fuente")))
    return _cache[ruta][1]


def estado(c, juego) -> dict:
    """Lo que la pantalla enseña de los nombres traducidos de un juego."""
    d = _leer(ruta_de(c, juego))
    return dict(descargable=juego in DESCARGABLE, fuente=DESCARGABLE.get(juego), fecha=d[0] if d else None, cartas=len(d[1]) if d else 0,
                idiomas=sorted(d[2]) if d else [], origen=d[4] if d else None, ayuda=AYUDA_LOCAL if juego == "mtg" else None)


# ---------- búsqueda ----------
def _rango(norma, q):
    """0 igual, 1 empieza por q, 2 alguna palabra empieza por q, 3 lo contiene sin mirar espacios («lightningbolt»)."""
    a, b = norma.replace(" ", ""), q.replace(" ", "")
    return 0 if a == b else 1 if a.startswith(b) else 2 if (" " + q) in (" " + norma) else 3


def _locales(c, juego) -> list:
    """[(principal, impresion_id, set, número, datos JSON sin leer)] de lo que Fortuna tiene guardado del juego."""
    if juego == "mtg":
        filas = list(c.execute("SELECT json_extract(s.datos,'$.name'), i.gathers_id, s.set_code, s.collector, s.datos FROM carta_scryfall s "
                               "LEFT JOIN impresion i ON i.juego='mtg' AND i.set_code=s.set_code AND i.collector=s.collector"))
        vistos = {f[1] for f in filas}
        return filas + [(nom, g, s, n, None) for g, nom, s, n in c.execute("SELECT gathers_id, nombre, set_code, collector FROM impresion WHERE juego='mtg'") if g not in vistos]
    return list(c.execute("SELECT CASE WHEN i.juego='riftbound' THEN COALESCE(i.clave, i.nombre) ELSE i.nombre END, i.gathers_id, i.set_code, i.collector, e.datos "
                          "FROM impresion i LEFT JOIN carta_ext e ON e.juego=i.juego AND e.ext_id=i.ext_id WHERE i.juego=?", (juego,)))


def _local(c, juego, nq, limite):
    fich = _leer(ruta_de(c, juego)); cartas = fich[1] if fich else {}
    b, alias, hits, por = nq.replace(" ", ""), {}, {}, {}
    def ver(norma, principal, nombre, idioma):
        r = (_rango(norma, nq), idioma is not None)
        if principal not in hits or r < hits[principal][:2]: hits[principal] = (*r, nombre, idioma)
    for comp, p, nombre, l in fich[3] if fich else ():
        if b in comp: ver(normalizar(nombre), p, nombre, l)
        if l is not None: alias.setdefault(comp, p)
    copias = dict(c.execute("SELECT impresion_id, SUM(cantidad) FROM copia GROUP BY impresion_id"))
    for p, g, s, n, d in _locales(c, juego):
        if not p: continue
        norma = normalizar(p); comp = norma.replace(" ", "")
        p = p if p in cartas else alias.get(comp, p)   # una fila guardada en otro idioma (Pokémon en inglés) es la misma carta
        por.setdefault(p, []).append((g, s, n, d))
        if b in comp: ver(norma, p, p, None)
    out = []
    tuyas = {p for p, fs in por.items() if any(copias.get(f[0]) for f in fs)}
    for p in sorted(hits, key=lambda p: (hits[p][0], p not in tuyas, hits[p][1], len(p), p.casefold()))[:limite]:   # a igual rango, las que tienes
        _, _, nombre, idioma = hits[p]
        filas, e = [(g, s, n, json.loads(d) if d else {}) for g, s, n, d in por.get(p, [])], cartas.get(p) or {}   # solo las que salen se leen
        g, s, n, d = max(filas, key=lambda f: (copias.get(f[0], 0) > 0, f[0] is not None, bool(f[3].get("img"))), default=(None, None, None, {}))
        tipo = d.get("tl") or " · ".join(x for x in (d.get("cat"), d.get("fase")) if x) or d.get("t") or e.get("t")
        out.append(dict(nombre=p, coincide=None if nombre == p else dict(nombre=nombre, idioma=idioma), tipo=tipo or None, set=s.upper() if s else None,
                        set_nombre=d.get("set_nombre"), numero=n, img=d.get("img") or e.get("img"), impresion_id=g,
                        copias=sum(copias.get(f[0], 0) for f in filas if f[0])))
    return out, len(hits)


def buscar(c, juego, q, limite=20, remoto=None) -> dict:
    """{cartas, total, sin_red, aviso, nombres}: cada carta con su nombre principal (el de Fortuna: inglés en Magic y Riftbound, español o
    inglés en Pokémon), el que coincidió y su idioma, tipo, set, número, imagen, impresion_id (para la vista ampliada) y tus copias.
    remoto(q) es el buscador de alta del juego (Scryfall, TCGdex): solo si en local salen menos de MIN_LOCAL; lo que trae sin datos
    guardados sale solo con el nombre. ValueError si q no tiene 2 letras o números."""
    nq = normalizar(q)
    if len(nq.replace(" ", "")) < 2: raise ValueError("escribe al menos 2 letras o números")
    limite = max(1, min(int(limite), MAX_LIMITE))
    out, total = _local(c, juego, nq, limite)
    sin_red, aviso = False, None
    if total < MIN_LOCAL and remoto:
        r = remoto(q); sin_red, aviso = bool(r.get("sin_red")), r.get("aviso")
        out, total = _local(c, juego, nq, limite)   # Pokémon guarda lo que trae TCGdex: ya sale con sus datos
        vistos = {normalizar(y) for x in out for y in (x["nombre"], (x["coincide"] or {}).get("nombre")) if y}
        extra = [n for n in r.get("nombres") or [] if normalizar(n) not in vistos]
        out += [dict(nombre=n, coincide=None, tipo=None, set=None, set_nombre=None, numero=None, img=None, impresion_id=None, copias=0) for n in extra][:max(0, limite - len(out))]
        total += len(extra)
    return dict(cartas=out, total=total, sin_red=sin_red, aviso=aviso, nombres=estado(c, juego))


def impresiones(c, juego, nombre, mod, cliente, limite=60) -> dict:
    """Todas las impresiones de una carta (el nombre principal de buscar()), para elegir cuál ver: las de la fuente del juego (Magic:
    Scryfall, en su orden, de la más nueva a la más vieja; Pokémon: TCGdex) más las guardadas, o las variantes del catálogo local en
    Riftbound. Cada una con imagen, set, número, rareza, precio si se conoce (el guardado o, en Magic, el de la respuesta de Scryfall) y tus
    copias. Sin red, las guardadas (sin_red). {impresiones<=limite, total, sin_red, moneda}."""
    mon = "USD" if juego == "riftbound" else pr.moneda()
    if juego == "riftbound":
        filas, sin_red = [dict(scryfall_id=None, set=s.upper(), numero=n, nombre=nom, impresion_id=g, img=(json.loads(d) if d else {}).get("img")) for g, s, n, nom, d in c.execute(
            "SELECT i.gathers_id, i.set_code, i.collector, i.nombre, e.datos FROM impresion i LEFT JOIN carta_ext e ON e.juego=i.juego AND e.ext_id=i.ext_id "
            "WHERE i.juego='riftbound' AND COALESCE(i.clave, i.nombre)=? ORDER BY i.set_code, CAST(i.collector AS INTEGER), i.collector, i.nombre", (nombre,))], False
    else:
        r = mod.impresiones(c, cliente, nombre); filas, sin_red = r["impresiones"], r["sin_red"]
    sfx = {}   # Magic: orden y precios de la respuesta de Scryfall, que el cliente guarda 24 h en memoria (no vuelve a salir a la red)
    if juego == "mtg" and not sin_red:
        try: sfx = {(x["s"].upper(), x["n"]): (i, x.get("_pr") or {}) for i, x in enumerate(cliente.impresiones(nombre.strip()))}
        except sf.ScryfallNoDisponible: pass
    if juego == "mtg":
        copias = {(s.upper(), n): q for s, n, q in c.execute("SELECT i.set_code, i.collector, SUM(p.cantidad) FROM copia p JOIN impresion i ON i.gathers_id=p.impresion_id "
                                                              "WHERE i.juego='mtg' GROUP BY 1, 2")}
    else: copias = dict(c.execute("SELECT impresion_id, SUM(cantidad) FROM copia GROUP BY 1"))
    out = []
    for x in filas:
        g = x["impresion_id"]
        if juego == "mtg": d = c.execute("SELECT datos FROM carta_scryfall WHERE set_code=? AND collector=?", (x["set"].lower(), x["numero"])).fetchone()
        else: d = c.execute("SELECT e.datos FROM impresion i JOIN carta_ext e ON e.juego=i.juego AND e.ext_id=i.ext_id WHERE i.gathers_id=?", (g,)).fetchone()
        d = json.loads(d[0]) if d and d[0] else {}
        p = c.execute("SELECT valor FROM precio WHERE impresion_id=? AND moneda=? ORDER BY acabado!='normal', valor LIMIT 1", (g, mon)).fetchone() if g else None
        precio, moneda = (p[0], mon) if p else (None, None)
        if precio is None and juego == "mtg":
            v = pr.centimos(sfx.get((x["set"], x["numero"]), (0, {}))[1].get("eur" if mon == "EUR" else "usd"))
            precio, moneda = (v, mon) if v is not None else (pr.centimos(d.get("usd")), "USD") if pr.centimos(d.get("usd")) is not None else (None, None)
        out.append(dict(x, rareza=d.get("r"), precio=precio, moneda=moneda, copias=copias.get((x["set"], x["numero"]) if juego == "mtg" else g, 0)))
    if sfx: out.sort(key=lambda x: sfx.get((x["set"], x["numero"]), (len(sfx),))[0])   # las que no vienen de Scryfall (solo guardadas), al final
    return dict(impresiones=out[:limite], total=len(out), sin_red=sin_red, moneda=mon)
