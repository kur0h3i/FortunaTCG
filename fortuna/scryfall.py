"""Cliente de Scryfall (POST /cards/collection y, para el buscador, GET de autocomplete, named y search) con limitador, reintentos, caché en SQLite y conversión a la forma de cards_full."""
import json, re, threading, time
from datetime import datetime, timedelta, timezone
import httpx
from . import db

URL = "https://api.scryfall.com"
CABECERAS = {"User-Agent": "Fortuna/0.1 (gestor personal de mazos)", "Accept": "application/json"}
INTERVALO = 0.55          # s entre peticiones: por debajo de 2/s
LOTE = 75
ESPERAS = (1, 2, 4, 8, 16)
CADUCA = timedelta(days=7)
HOST = "api.scryfall.com"   # el buscador sigue URLs que vienen en las respuestas: solo a este host
CACHE_GET = 24 * 3600       # s que dura en memoria una respuesta GET
PAUSA = 30                  # s sin pedir nada tras un 429 o un fallo de red (un 429 de Scryfall bloquea 30 s)
PAGINAS = 2                 # páginas de /cards/search por nombre
LG = {"std": "standard", "mod": "modern", "pio": "pioneer", "pau": "pauper", "com": "commander",
      "bra": "standardbrawl", "oat": "oathbreaker", "leg": "legacy", "vin": "vintage", "his": "historic", "tim": "timeless"}
# 'bra' = standardbrawl (60 cartas) [supuesto: confirmar con el test dorado]; las cuatro últimas llegaron después: una caché sin ellas se repide


class ScryfallNoDisponible(Exception):
    pass


IMG = "https://cards.scryfall.io/"   # el único host de imágenes que se guarda (y el único en la CSP)


def imagen(sc: dict):
    """image_uris.normal (o la de la cara 0 en cartas dobles), solo si es de cards.scryfall.io; si no, None."""
    u = (sc.get("image_uris") or {}).get("normal") or ((sc.get("card_faces") or [{}])[0].get("image_uris") or {}).get("normal")
    return u if isinstance(u, str) and u.startswith(IMG) and len(u) < 300 and not any(ch in u for ch in "\"'<> ") else None


def convertir(sc: dict) -> dict:
    """Respuesta de Scryfall -> registro con la forma de cards_full.json, más gc y tk."""
    caras = sc.get("card_faces") or []
    f0 = caras[0] if caras else {}
    mc = sc.get("mana_cost") or next((f["mana_cost"] for f in caras if f.get("mana_cost")), "")
    col = sc.get("colors") if sc.get("colors") is not None else f0.get("colors", [])
    ot = " // ".join(f.get("oracle_text", "") for f in caras) if caras else sc.get("oracle_text", "")
    pw = sc.get("power", f0.get("power"))  # solo la cara delantera: la trasera daba '0' donde la semilla tiene None
    tg = sc.get("toughness", f0.get("toughness"))
    leg = sc.get("legalities", {})
    return {
        "s": sc["set"], "n": sc["collector_number"], "name": sc["name"], "tl": sc.get("type_line", ""), "mc": mc,
        "cmc": int(sc.get("cmc", 0)), "ci": "".join(sc.get("color_identity", [])), "col": "".join(col),
        "r": sc.get("rarity"), "er": sc.get("edhrec_rank"), "usd": (sc.get("prices") or {}).get("usd"),
        "kw": sc.get("keywords", []), "pw": pw, "tg": tg, "pm": "".join(sorted(sc.get("produced_mana", []))),
        "lay": sc.get("layout"), "lg": {k: leg.get(v, "not_legal") for k, v in LG.items()}, "ot": ot,
        "gc": bool(sc.get("game_changer", False)),
        "tk": [{"n": p["name"], "t": p.get("type_line", "")} for p in sc.get("all_parts", []) if p.get("component") == "token"],
        "img": imagen(sc),
        "_pr": {k: v for k, v in (sc.get("prices") or {}).items() if isinstance(v, str)},   # para precios.py; no se guarda en datos
    }


class Scryfall:
    def __init__(self, transport=None, dormir=time.sleep, reloj=time.monotonic):
        self._cli = httpx.Client(base_url=URL, headers=CABECERAS, timeout=20, transport=transport, follow_redirects=False)
        self._dormir, self._reloj, self._ultima = dormir, reloj, None
        self._cerrojo = threading.Lock()   # varias peticiones web a la vez comparten el límite de 2/s
        self._cache, self._pausa = {}, 0.0

    def _limitar(self):
        with self._cerrojo:
            if self._ultima is not None:
                falta = INTERVALO - (self._reloj() - self._ultima)
                if falta > 0: self._dormir(falta)
            self._ultima = self._reloj()

    def _get(self, ruta, params=None):
        """GET con caché en memoria de 24 h y sin reintentos (lo pide alguien que espera). 404 -> None. Un 429 o un fallo de red
        dejan a Scryfall en pausa PAUSA s (o lo que diga Retry-After, hasta 5 min): ScryfallNoDisponible sin salir a la red."""
        u = httpx.URL(URL + ruta if ruta.startswith("/") else ruta)
        if params: u = u.copy_merge_params(params)   # URL(..., params=None) borraría la query de next_page
        if u.scheme != "https" or u.host != HOST: raise ScryfallNoDisponible(f"URL fuera de {HOST}: no se sigue")
        clave = str(u); hit = self._cache.get(clave)
        if hit and self._reloj() - hit[0] < CACHE_GET: return hit[1]
        if self._reloj() < self._pausa: raise ScryfallNoDisponible("Scryfall en pausa tras un 429 o un fallo de red")
        self._limitar()
        try: r = self._cli.get(u, timeout=8)
        except httpx.TransportError as e:
            self._pausa = self._reloj() + PAUSA; raise ScryfallNoDisponible(f"sin red: {type(e).__name__}") from None
        if r.status_code == 429:
            ra = r.headers.get("Retry-After", "")
            self._pausa = self._reloj() + max(PAUSA, min(float(ra), 300) if re.fullmatch(r"[0-9]+(\.[0-9]+)?", ra) else 0)
            raise ScryfallNoDisponible("HTTP 429: demasiadas peticiones")
        if r.status_code not in (200, 404): raise ScryfallNoDisponible(f"HTTP {r.status_code}")
        try: d = r.json() if r.status_code == 200 else None
        except ValueError: raise ScryfallNoDisponible("respuesta 200 que no es JSON") from None
        if len(self._cache) > 2000: self._cache.clear()   # shortcut: se vacía entera al llenarse; LRU si llegara a notarse
        self._cache[clave] = (self._reloj(), d)
        return d

    def autocompletar(self, q: str) -> list:
        """Hasta 20 nombres completos de /cards/autocomplete."""
        d = self._get("/cards/autocomplete", {"q": q}) or {}
        return [x for x in d.get("data", []) if isinstance(x, str)][:20]

    def impresiones(self, nombre: str) -> list:
        """Impresiones de un nombre exacto (/cards/named -> prints_search_uri, como mucho PAGINAS páginas), convertidas para guardar()."""
        carta = self._get("/cards/named", {"exact": nombre})
        uri, out = (carta or {}).get("prints_search_uri"), []
        for _ in range(PAGINAS):
            if not isinstance(uri, str): break
            p = self._get(uri) or {}
            out += [dict(convertir(x), _sid=x["id"]) for x in p.get("data", [])
                    if isinstance(x, dict) and all(isinstance(x.get(k), str) for k in ("id", "set", "collector_number", "name"))]
            uri = p.get("next_page") if p.get("has_more") else None
        return out

    def _post(self, cuerpo: dict) -> dict:
        for i in range(len(ESPERAS) + 1):
            self._limitar()
            try:
                r = self._cli.post("/cards/collection", json=cuerpo)
            except httpx.TransportError as e:
                r, err = None, e
            if r is not None and r.status_code == 200:
                try: return r.json()
                except ValueError: raise ScryfallNoDisponible("respuesta 200 que no es JSON")
            if r is not None and r.status_code not in (429, 500, 502, 503, 504):
                raise ScryfallNoDisponible(f"HTTP {r.status_code}")
            if i == len(ESPERAS):
                raise ScryfallNoDisponible("Scryfall no disponible tras 5 intentos")
            ra = r.headers.get("Retry-After") if r is not None else None
            self._dormir(min(float(ra), 60) if ra and ra.replace(".", "", 1).isdigit() else ESPERAS[i])

    def coleccion(self, identificadores: list) -> tuple[list, list]:
        """identificadores: {'id':uuid} o {'set':..,'collector_number':..}. Devuelve (cartas_convertidas, no_encontrados)."""
        out, nf = [], []
        for i in range(0, len(identificadores), LOTE):
            d = self._post({"identifiers": identificadores[i:i + LOTE]})
            out += [dict(convertir(x), _sid=x["id"]) for x in d.get("data", [])]
            nf += d.get("not_found", [])
        return out, nf


CAMPOS_VIVOS = ("gc", "tk", "er", "usd", "lg", "img")  # lo único que se escribe sobre la semilla mientras `dorado` no dé 0 diferencias


def guardar(c, cartas: list):
    """Upsert en carta_scryfall y actualiza nombre/scryfall_id de las impresiones con el mismo set+número.
    Una fila ya existente (la semilla validada) solo recibe CAMPOS_VIVOS; la conversión completa solo entra en filas nuevas."""
    t = db.ahora()
    with c:
        for x in cartas:
            sid = x["_sid"]; datos = {k: v for k, v in x.items() if not k.startswith("_")}
            ant = c.execute("SELECT datos FROM carta_scryfall WHERE set_code=? AND collector=?", (x["s"], x["n"])).fetchone()
            if ant: datos = {**json.loads(ant[0]), **{k: datos[k] for k in CAMPOS_VIVOS if k in datos}}
            c.execute("DELETE FROM carta_scryfall WHERE set_code=? AND collector=?", (x["s"], x["n"]))
            c.execute("INSERT OR REPLACE INTO carta_scryfall VALUES (?,?,?,?,?)", (sid, x["s"], x["n"], json.dumps(datos, ensure_ascii=False), t))
            c.execute("UPDATE impresion SET scryfall_id=?, nombre=? WHERE juego='mtg' AND set_code=? AND collector=?", (sid, x["name"], x["s"], x["n"]))


def caducadas(c, forzar=False) -> list:
    """(set, número) cuya caché falta, es solo la semilla (id sintético 'csv:', sin gc ni tk) o tiene más de 7 días, entre las impresiones de la instantánea actual."""
    limite = (datetime.now(timezone.utc) - CADUCA).isoformat(timespec="seconds")
    sql = ("SELECT DISTINCT i.set_code, i.collector FROM impresion i JOIN fila_coleccion f ON f.impresion_id=i.gathers_id "
           "LEFT JOIN carta_scryfall s ON s.set_code=i.set_code AND s.collector=i.collector "
           + ("" if forzar else "WHERE s.scryfall_id IS NULL OR s.scryfall_id LIKE 'csv:%' OR s.obtenido < ? OR json_extract(s.datos,'$.lg.vin') IS NULL"))
    return [tuple(r) for r in c.execute(sql, () if forzar else (limite,))]


def enriquecer(c, sf: Scryfall, forzar=False) -> dict:
    """Pide a Scryfall lo que falta o caducó. Si Scryfall falla, devuelve el aviso y deja la caché como estaba."""
    pend = caducadas(c, forzar)
    if not pend: return {"pedidas": 0, "no_encontradas": [], "aviso": None}
    ids = []
    for s, n in pend:
        r = c.execute("SELECT scryfall_id FROM impresion WHERE juego='mtg' AND set_code=? AND collector=? AND scryfall_id IS NOT NULL LIMIT 1", (s, n)).fetchone()
        ids.append({"id": r[0]} if r else {"set": s, "collector_number": n})
    try:
        cartas, nf = sf.coleccion(ids)
    except ScryfallNoDisponible as e:
        return {"pedidas": 0, "no_encontradas": [], "aviso": f"Scryfall no disponible: {e}"}
    guardar(c, cartas)
    return {"pedidas": len(cartas), "no_encontradas": nf, "aviso": None}
