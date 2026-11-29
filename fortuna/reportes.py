"""Informes de fallo («Reportar un fallo»): una línea JSON por informe en reportes.jsonl, junto a la BD. Sin tabla nueva.
Nunca llevan datos de la colección: el diagnóstico solo admite los campos fijos de Diagnostico (main.py), con la pantalla sin ids."""
import json, os, re, secrets, threading, time
from collections import deque
from pathlib import Path

from . import db
from .coleccion import ColeccionError as ReporteError   # el mismo error con código HTTP que ya traduce main.colecciones_

MAX_INFORMES = 500             # con el archivo lleno se niega a guardar: hay que borrar los resueltos
POR_IP, VENTANA = 5, 600       # como mucho 5 informes cada 10 minutos por IP
CERROJO = threading.Lock()
CORREO = re.compile(r"^[^@\s?&#/]+@[^@\s?&#/]+\.[^@\s?&#/]+$")


def archivo(ruta_db) -> Path: return Path(ruta_db).parent / "reportes.jsonl"


def config():
    """Destinos opcionales (variables de entorno); uno mal escrito se ignora en vez de ofrecer un enlace roto."""
    correo = os.environ.get("FORTUNA_REPORTAR_A", "").strip()
    url = os.environ.get("FORTUNA_REPORTAR_URL", "").strip()
    return dict(correo=correo if CORREO.match(correo) else None, url=url if re.match(r"^https?://[^\s]+$", url) else None)


def version() -> str:
    """El commit del checkout (.git/HEAD), sin lanzar procesos; en el contenedor no hay .git: «desconocida»."""
    try:
        g = Path(__file__).resolve().parent.parent / ".git"; ref = (g / "HEAD").read_text().strip()
        sha = (g / ref[5:]).read_text().strip() if ref.startswith("ref: ") else ref
        return sha[:12] if re.fullmatch(r"[0-9a-f]{40}", sha) else "desconocida"
    except OSError: return "desconocida"


def _leer(f):
    if not f.exists(): return []
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def _escribir(f, xs):
    tmp = f.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in xs), encoding="utf-8"); os.replace(tmp, f)


def permitir(veces: dict, ip, ahora=None) -> bool:
    """Ventana deslizante por IP (en memoria del proceso: un reinicio la vacía)."""
    ahora = time.monotonic() if ahora is None else ahora; q = veces.setdefault(ip or "?", deque())
    while q and ahora - q[0] > VENTANA: q.popleft()
    if len(q) >= POR_IP: return False
    q.append(ahora); return True


def guardar(c, ruta_db, ip, que, esperaba, diagnostico):
    f = archivo(ruta_db)
    with CERROJO:
        xs = _leer(f)
        if len(xs) >= MAX_INFORMES: raise ReporteError(409, f"ya hay {MAX_INFORMES} informes guardados: borra los resueltos antes de guardar otro")
        x = dict(id=secrets.token_hex(4), fecha=db.ahora(), que=que, esperaba=esperaba or "", diagnostico=diagnostico, resuelto=False)
        with f.open("a", encoding="utf-8") as fh: fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    with c: db.auditar(c, ip, "reporte_guardado", x["id"])   # solo el id: el texto queda en el archivo
    return x


def listar(ruta_db):
    with CERROJO: return list(reversed(_leer(archivo(ruta_db))))   # el más reciente primero


def cambiar(c, ruta_db, ip, id_, resuelto=None, borrar=False):
    f = archivo(ruta_db)
    with CERROJO:
        xs = _leer(f); x = next((x for x in xs if x["id"] == id_), None)
        if x is None: raise ReporteError(404, "no existe ese informe")
        if borrar: xs.remove(x)
        else: x["resuelto"] = bool(resuelto)
        _escribir(f, xs)
    with c: db.auditar(c, ip, "reporte_borrado" if borrar else "reporte_resuelto" if resuelto else "reporte_reabierto", id_)
    return x
