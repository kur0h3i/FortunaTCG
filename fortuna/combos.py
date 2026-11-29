"""Combos de 2 cartas de Commander Spellbook (https://commanderspellbook.com), para el bracket sugerido. Se descargan solo cuando lo pide el
usuario («Actualizar combos»): el fichero público variants.json.gz, que es lo que piden usar en vez de recorrer su API. Se guardan, sin
tocar la BD, en combos.json junto a ella: solo los de 2 cartas sin plantillas ([a, b, bracketTag, id]) y la fecha. Se sustituye entero
(fichero temporal + os.replace): si la descarga falla, sigue el anterior."""
import gzip, json, os, tempfile, zlib
from pathlib import Path
import httpx
from . import db

URL = "https://json.commanderspellbook.com/variants.json.gz"
CABECERAS = {"User-Agent": "Fortuna/0.1 (gestor personal de mazos)"}
TOPE = 400_000_000          # bytes comprimidos
FICHERO = "combos.json"
TAGS = set("RSPOCEB")
_cache = {}


class CombosError(Exception): pass


def ruta_de(c) -> Path | None:
    """combos.json en la carpeta de la BD de esta conexión (None con una BD en memoria)."""
    f = next((r[2] for r in c.execute("PRAGMA database_list") if r[1] == "main"), "")
    return Path(f).parent / FICHERO if f else None


def _variantes(fp):
    """Recorre el array «variants» de un JSON enorme sin cargarlo entero (cada variante se decodifica sola)."""
    dec, buf, pos, dentro = json.JSONDecoder(), "", 0, False
    while True:
        trozo = fp.read(1 << 20)
        buf = buf[pos:] + (trozo or ""); pos = 0
        if not dentro:
            i = buf.find('"variants"')
            if i < 0:
                if not trozo: raise CombosError("el fichero de Commander Spellbook no tiene «variants»")
                buf = buf[-20:]; continue
            j = buf.find("[", i)
            if j < 0:
                if not trozo: raise CombosError("fichero de Commander Spellbook cortado")
                continue
            dentro, pos = True, j + 1
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,": pos += 1
            if pos < len(buf) and buf[pos] == "]": return
            try: v, fin = dec.raw_decode(buf, pos)
            except json.JSONDecodeError:
                if not trozo: raise CombosError("fichero de Commander Spellbook cortado o mal formado")
                break
            pos = fin; yield v


def extraer(fp) -> list:
    """De un variants.json (texto) a [[a, b, tag, id]] con a < b: combos de 2 cartas que no piden plantillas («cualquier criatura…»)."""
    out = []
    for v in _variantes(fp):
        if not isinstance(v, dict) or v.get("requires") or v.get("status", "OK") != "OK": continue
        usa = [u.get("card", {}).get("name") for u in v.get("uses") or [] if isinstance(u, dict)]
        tag = v.get("bracketTag")
        if len(usa) != 2 or not all(isinstance(n, str) and 0 < len(n) <= 200 for n in usa) or usa[0] == usa[1] or tag not in TAGS: continue
        out.append([*sorted(usa), tag, str(v.get("id", ""))[:60]])
    return out


def guardar(ruta: Path, combos: list):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(fecha=db.ahora(), fuente=URL, combos=combos), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ruta)


def descargar(ruta: Path, transport=None) -> dict:
    """Descarga, filtra y guarda. CombosError con un mensaje claro si no hay salida a internet o el fichero no vale."""
    try:
        with tempfile.TemporaryFile() as tmp:
            with httpx.Client(headers=CABECERAS, timeout=60, transport=transport, follow_redirects=True) as cl, cl.stream("GET", URL) as r:
                if r.status_code != 200: raise CombosError(f"Commander Spellbook respondió {r.status_code}")
                n = 0
                for b in r.iter_raw():
                    n += len(b)
                    if n > TOPE: raise CombosError("el fichero de combos es demasiado grande")
                    tmp.write(b)
            tmp.seek(0)
            with gzip.open(tmp, "rt", encoding="utf-8") as fp: combos = extraer(fp)
    except httpx.HTTPError as e:
        raise CombosError(f"no se pudo descargar de Commander Spellbook: el servidor de Fortuna no tiene salida a {URL.split('/')[2]} ({type(e).__name__})")
    except (OSError, EOFError, zlib.error, UnicodeDecodeError) as e:
        raise CombosError(f"el fichero de Commander Spellbook no se pudo leer ({type(e).__name__})")
    if not combos: raise CombosError("el fichero de Commander Spellbook no trae combos de 2 cartas: se conserva el anterior")
    guardar(ruta, combos)
    return estado(ruta)


def estado(ruta) -> dict | None:
    """{fecha, n} de los combos guardados, o None."""
    d = _leer(ruta)
    return None if d is None else dict(fecha=d[0], n=d[1])


def indice(ruta) -> dict | None:
    """nombre -> [(otra, tag, id)] para poder.analizar, o None si no se han descargado."""
    d = _leer(ruta)
    return None if d is None else d[2]


def _leer(ruta):
    if ruta is None: return None
    try: m = ruta.stat().st_mtime_ns
    except OSError: return None
    if _cache.get(ruta, (None,))[0] != m:
        try: d = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError): return None
        ix = {}
        for a, b, tag, id_ in d.get("combos", []):
            ix.setdefault(a, []).append((b, tag, id_)); ix.setdefault(b, []).append((a, tag, id_))
        _cache[ruta] = (m, (d.get("fecha"), len(d.get("combos", [])), ix))
    return _cache[ruta][1]
