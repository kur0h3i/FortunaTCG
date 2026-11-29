"""Migraciones de la BD por PRAGMA user_version. Cada una es explícita; db.migrar las encadena."""
import filecmp, re, sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")


def _copia_previa(c, version):
    """Copia <stem de la BD>.v<version>.bak con la API de backup de sqlite. Un .bak que ya existe nunca se pisa: si guarda
    lo mismo que la BD actual no se hace nada; si no (p. ej. se restauró otra BD y se migra otra vez), se deja otro con
    sello de fecha. Una BD en memoria no se copia."""
    f = next((r[2] for r in c.execute("PRAGMA database_list") if r[1] == "main"), "")
    if not f: return
    dst = Path(f).with_name(f"{Path(f).stem}.v{version}.bak")
    tmp = dst.with_suffix(".tmp"); tmp.unlink(missing_ok=True)
    d = sqlite3.connect(tmp)
    try: c.backup(d)
    finally: d.close()
    if not dst.exists(): tmp.replace(dst)
    elif filecmp.cmp(tmp, dst, shallow=False): tmp.unlink()
    else: tmp.replace(dst.with_name(f"{Path(f).stem}.v{version}.{datetime.now():%Y%m%dT%H%M%S}.bak"))


# Columnas nuevas de la v3 en tablas que ya existían (ALTER TABLE ADD COLUMN las pone al final, igual que en schema.sql).
COLUMNAS_V3 = {"impresion": ["juego TEXT NOT NULL DEFAULT 'mtg' CHECK(juego IN ('mtg','pokemon','riftbound'))", "ext_id TEXT",
                             "tcgplayer_id INTEGER", "clave TEXT"]}


def _anadir_columnas(c):
    for tabla, defs in COLUMNAS_V3.items():
        hay = {r[1] for r in c.execute(f"PRAGMA table_info({tabla})")}
        for d in defs:
            if d.split()[0] not in hay: c.execute(f"ALTER TABLE {tabla} ADD COLUMN {d}")


def _reconstruir(c, tabla, esquema):
    """Receta oficial de SQLite para cambiar columnas o CHECK (con foreign_keys=OFF y dentro de la transacción del llamador):
    tabla nueva con la definición de schema.sql, copia de las columnas comunes, borrar y renombrar."""
    d = re.search(rf"CREATE TABLE IF NOT EXISTS {tabla} \(.*?\n\);", esquema, re.S).group(0)
    c.execute(d.replace(f"IF NOT EXISTS {tabla} (", f"{tabla}_nuevo (", 1))
    nuevas = {r[1] for r in c.execute(f"PRAGMA table_info({tabla}_nuevo)")}
    cols = ",".join(r[1] for r in c.execute(f"PRAGMA table_info({tabla})") if r[1] in nuevas)
    c.execute(f"INSERT INTO {tabla}_nuevo({cols}) SELECT {cols} FROM {tabla}")
    c.execute(f"DROP TABLE {tabla}"); c.execute(f"ALTER TABLE {tabla}_nuevo RENAME TO {tabla}")


def _ejecutar(c, script):
    """Como executescript pero sentencia a sentencia: executescript hace COMMIT antes de empezar y rompería la transacción."""
    buf = ""
    for linea in script.splitlines(keepends=True):
        buf += linea
        if sqlite3.complete_statement(buf): c.execute(buf); buf = ""


def _fk_check(c):
    malas = c.execute("PRAGMA foreign_key_check").fetchall()
    if malas: raise sqlite3.IntegrityError(f"foreign_key_check: {len(malas)} filas huérfanas tras migrar")


def v1_a_v2(c: sqlite3.Connection) -> None:
    """Receta oficial de SQLite para cambiar un CHECK: foreign_keys=OFF fuera de la transacción, tabla nueva, copia,
    borrar, renombrar, tablas nuevas, foreign_key_check y COMMIT. Si algo falla, ROLLBACK y la BD queda en v1."""
    _copia_previa(c, 1)
    esquema = SCHEMA.read_text(encoding="utf-8")
    c.commit()
    c.execute("PRAGMA foreign_keys=OFF")
    try:
        c.execute("BEGIN")
        _anadir_columnas(c); _reconstruir(c, "mazo", esquema)
        _ejecutar(c, esquema); c.execute("PRAGMA user_version=2")
        _fk_check(c)
        c.execute("COMMIT")
    except BaseException:
        if c.in_transaction: c.execute("ROLLBACK")
        raise
    finally:
        c.execute("PRAGMA foreign_keys=ON")


def _comprobable(c):
    """Lo que una migración no puede cambiar: own() y el estado de cada mazo."""
    from . import vistas   # aquí dentro: vistas -> inventario -> db -> migraciones
    own, _, res, filas, _ = vistas.conjunto(c)
    return dict(own), {f["id"]: res.estados[f["id"]].estado for f in filas}


class MigracionImposible(RuntimeError):
    pass


def _v2_cabe_en_v3(c):
    """Antes de tocar nada: v3 exige nombre de colección de 1 a 60 caracteres y como mucho 10 000 copias normales y foil.
    Si algo no cabe, MigracionImposible con lo que falla y cómo arreglarlo; la BD sigue en v2 tal cual."""
    malos = [f"colección «{n}» ({len(n)} caracteres)" for (n,) in c.execute(
        "SELECT DISTINCT coleccion_id FROM fila_coleccion WHERE length(coleccion_id) NOT BETWEEN 1 AND 60 ORDER BY 1")]
    malos += [f"colección «{k}», impresión {i}: cantidad {q}, foil {f}" for k, i, q, f in c.execute(
        "SELECT coleccion_id, impresion_id, cantidad, foil FROM fila_coleccion WHERE cantidad>10000 OR foil>10000 ORDER BY 1,2")]
    if malos:
        raise MigracionImposible(
            f"no se puede migrar la BD a v3 (sigue en v2, sin cambios): {len(malos)} filas no caben: " + "; ".join(malos[:10])
            + ". Arranca la versión anterior de Fortuna y corrígelo en su origen (en GatheRs: renombra la colección a 1-60 "
            "caracteres o deja 10 000 copias o menos, y sincroniza; en la colección csv: reimporta el CSV corregido), o corrige "
            "fila_coleccion con sqlite3 tras hacer un respaldo. Después vuelve a arrancar esta versión.")


def v2_a_v3(c: sqlite3.Connection) -> None:
    """fila_coleccion pasa a ser una vista sobre coleccion+copia (una fila por lote: acabado, estado e idioma). La tabla vieja se
    archiva como fila_coleccion_v2. mazo y trabajo se reconstruyen con juego y sin el CHECK fijo de formato.
    DROP VIEW poseidas antes del RENAME: SQLite >= 3.26 reescribe las vistas que nombran la tabla renombrada.
    Si own(), los estados de los mazos o las claves foráneas no cuadran, ROLLBACK y la BD queda en v2."""
    _v2_cabe_en_v3(c)
    _copia_previa(c, 2)
    c.commit()
    antes = _comprobable(c)
    esquema = SCHEMA.read_text(encoding="utf-8")
    c.execute("PRAGMA foreign_keys=OFF")   # DROP TABLE mazo con las claves foráneas encendidas borraría sus cartas en cascada
    try:
        c.execute("BEGIN")
        c.execute("DROP VIEW poseidas"); c.execute("ALTER TABLE fila_coleccion RENAME TO fila_coleccion_v2")
        _anadir_columnas(c); _reconstruir(c, "mazo", esquema); _reconstruir(c, "trabajo", esquema)
        _ejecutar(c, esquema)
        t = c.execute("SELECT strftime('%Y-%m-%dT%H:%M:%S+00:00','now')").fetchone()[0]
        c.execute("INSERT INTO coleccion(nombre,origen,creado) SELECT DISTINCT coleccion_id, "
                  "CASE coleccion_id WHEN 'csv' THEN 'propia' ELSE 'gathers' END, ? FROM fila_coleccion_v2", (t,))
        for acabado, campo in (("normal", "cantidad"), ("foil", "foil")):   # estado e idioma, sin indicar
            c.execute(f"INSERT INTO copia SELECT k.id, f.impresion_id, '{acabado}', '', '', f.{campo}, ?, ? FROM fila_coleccion_v2 f "
                      f"JOIN coleccion k ON k.nombre=f.coleccion_id WHERE f.{campo}>0", (t, t))
        if _comprobable(c) != antes: raise sqlite3.IntegrityError("own() o el estado de algún mazo cambia al migrar a v3")
        _fk_check(c)
        c.execute("PRAGMA user_version=3")
        c.execute("COMMIT")
    except BaseException:
        if c.in_transaction: c.execute("ROLLBACK")
        raise
    finally:
        c.execute("PRAGMA foreign_keys=ON")


def comprobar(c, v):
    """Una BD que dice v3 pero tiene la copia de antes de los lotes (rama sin desplegar) no se abre a ciegas."""
    if v == 3 and "acabado" not in {r[1] for r in c.execute("PRAGMA table_info(copia)")}:
        raise RuntimeError("BD en una v3 provisional de la rama (copia sin lotes): restaura el fortuna.v2.bak que dejó la migración "
                           "y vuelve a arrancar; esta versión migra la v2 directamente")


def v3_a_v4(c: sqlite3.Connection) -> None:
    """mazo admite origen 'manual' (planes del constructor de mazos): solo cambia el CHECK, con la misma receta que v2_a_v3 (tabla nueva,
    copia, borrar, renombrar) y las mismas comprobaciones: si own(), el estado de algún mazo o las claves foráneas cambian, ROLLBACK y sigue en v3."""
    _copia_previa(c, 3)
    c.commit()
    antes = _comprobable(c)
    esquema = SCHEMA.read_text(encoding="utf-8")
    c.execute("PRAGMA foreign_keys=OFF")   # DROP TABLE mazo con las claves foráneas encendidas borraría sus cartas en cascada
    try:
        c.execute("BEGIN")
        _reconstruir(c, "mazo", esquema); _ejecutar(c, esquema)   # _ejecutar rehace el disparador de mazo que se va con el DROP
        if _comprobable(c) != antes: raise sqlite3.IntegrityError("own() o el estado de algún mazo cambia al migrar a v4")
        _fk_check(c)
        c.execute("PRAGMA user_version=4")
        c.execute("COMMIT")
    except BaseException:
        if c.in_transaction: c.execute("ROLLBACK")
        raise
    finally:
        c.execute("PRAGMA foreign_keys=ON")


PASOS = {1: v1_a_v2, 2: v2_a_v3, 3: v3_a_v4}
