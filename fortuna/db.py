"""Conexión SQLite (WAL, claves foráneas), migración por user_version y semilla desde cards_full.json."""
import json, os, re, sqlite3, unicodedata
from datetime import datetime, timezone
from pathlib import Path
from . import migraciones

RAIZ = Path(__file__).resolve().parent.parent
DATOS = Path(os.environ.get("FORTUNA_DATOS", RAIZ / "datos"))
VERSION = 4


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def auditar(c, ip, accion, detalle):
    """Registro de acciones que cambian cosas; se llama dentro de la transacción de la propia acción."""
    c.execute("INSERT INTO auditoria(ts,ip,accion,detalle) VALUES (?,?,?,?)", (ahora(), ip, accion, str(detalle)[:2000]))


def sin_tildes(s) -> str:
    """Para buscar sin distinguir mayúsculas ni tildes: «Lim-Dûl» -> «lim-dul». Registrada en SQLite como sin_tildes()."""
    return "".join(ch for ch in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(ch)).casefold()


def orden_num(n) -> str:
    """Número de coleccionista -> clave de orden natural: 1 < 2 < 10 < 10a < 10* < 10★; lo que va delante del número (TG, SWSH) agrupa
    antes, sin prefijo primero; sin cifras, al final. Registrada en SQLite como orden_num()."""
    m = re.match(r"^(\D*?)(\d+)(.*)$", n or "")
    return f"{m[1].casefold()}\x00{int(m[2]):012d}{m[3].casefold()}" if m else "\uffff" + (n or "").casefold()


def conectar(ruta=None) -> sqlite3.Connection:
    ruta = str(ruta or os.environ.get("FORTUNA_DB", RAIZ / "data" / "fortuna.db"))
    if ruta != ":memory:":
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(ruta, timeout=10, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.create_function("sin_tildes", 1, sin_tildes, deterministic=True)
    c.create_function("orden_num", 1, orden_num, deterministic=True)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    migrar(c)
    return c


def migrar(c: sqlite3.Connection) -> None:
    v = c.execute("PRAGMA user_version").fetchone()[0]
    if v == 0:
        c.executescript((Path(__file__).with_name("schema.sql")).read_text(encoding="utf-8"))
        c.execute(f"PRAGMA user_version={VERSION}"); v = VERSION
    elif v > VERSION or v not in migraciones.PASOS and v != VERSION:
        raise RuntimeError(f"BD con user_version={v}, la app espera {VERSION}")
    migraciones.comprobar(c, v)   # antes de migrar: una v3 provisional no debe pasar a v4
    while v < VERSION:
        migraciones.PASOS[v](c)
        v = c.execute("PRAGMA user_version").fetchone()[0]
    sembrar(c)


def clave_csv(set_code: str, collector: str) -> str:
    return f"csv:{set_code.lower()}:{collector}"


def sembrar(c: sqlite3.Connection) -> None:
    """Idempotente: solo inserta lo que falta, con INSERT OR IGNORE."""
    if c.execute("SELECT 1 FROM carta_scryfall LIMIT 1").fetchone():
        return
    cartas = json.loads((DATOS / "cards_full.json").read_text(encoding="utf-8"))
    t = ahora()
    with c:
        for x in cartas:
            k = clave_csv(x["s"], x["n"])
            c.execute("INSERT OR IGNORE INTO impresion(gathers_id,scryfall_id,set_code,collector,nombre) VALUES (?,?,?,?,?)", (k, None, x["s"], x["n"], x["name"]))
            c.execute("INSERT OR IGNORE INTO carta_scryfall VALUES (?,?,?,?,?)",
                      (k, x["s"], x["n"], json.dumps(x, ensure_ascii=False), t))
