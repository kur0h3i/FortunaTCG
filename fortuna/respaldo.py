"""Volcado consistente de la BD (para copias de seguridad) y restauración.
   python -m fortuna.respaldo > volcado.sql            (lee FORTUNA_DB)
   python -m fortuna.respaldo --restaurar RUTA < volcado.sql   (RUTA no debe existir)"""
import os, re, sqlite3, sys
from pathlib import Path
from . import db

VERSION = db.VERSION


def volcar(ruta, salida):
    c = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True, timeout=10)  # solo lectura: no migra ni escribe
    try:
        c.execute("BEGIN")  # una sola transacción de lectura: foto consistente aunque la app escriba (WAL)
        salida.write(f"-- fortuna user_version={c.execute('PRAGMA user_version').fetchone()[0]}\n")
        for linea in c.iterdump(): salida.write(linea + "\n")
    finally:
        c.close()


def _version_del_volcado(texto) -> int:
    """Un volcado de una BD v1 se restaura como v1 y la app la migra al arrancar; sin cabecera, la versión actual."""
    m = re.match(r"-- fortuna user_version=(\d+)\n", texto)
    return int(m.group(1)) if m else VERSION


def restaurar(ruta, entrada) -> dict:
    p = Path(ruta)
    if p.exists(): raise SystemExit(f"{ruta} ya existe: no se sobrescribe")
    texto = entrada.read()
    c = sqlite3.connect(str(p))
    try:
        c.executescript(texto)
        c.execute(f"PRAGMA user_version={_version_del_volcado(texto)}")
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]
        n = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("mazo", "fila_coleccion", "tachada")}
        n["construidos"] = c.execute("SELECT COUNT(*) FROM mazo WHERE construido=1").fetchone()[0]
    finally:
        c.close()
    return dict(integridad=ok, **n)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--restaurar"] and len(sys.argv) == 3:
        print(restaurar(sys.argv[2], sys.stdin))
    elif len(sys.argv) == 1:
        volcar(os.environ.get("FORTUNA_DB", db.RAIZ / "data" / "fortuna.db"), sys.stdout)
    else:
        sys.exit(__doc__)
