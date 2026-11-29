"""Migración v1 -> v2 -> v3 con un esquema v1 congelado (tests/fixtures/schema_v1.sql) y datos reales de la semilla."""
import sqlite3
from pathlib import Path
import pytest
from fortuna import db, mazos, migraciones

V1 = Path(__file__).parent / "fixtures" / "schema_v1.sql"
TABLAS_V1 = ("impresion", "carta_scryfall", "sincronizacion", "fila_coleccion", "trabajo", "mazo", "mazo_carta", "tachada")


def _cols(c, t): return ",".join(r[1] for r in c.execute(f"PRAGMA table_info({t})"))


_V1 = sqlite3.connect(":memory:"); _V1.executescript(V1.read_text(encoding="utf-8"))
COLS_V1 = {t: _cols(_V1, t) for t in TABLAS_V1}   # las columnas nuevas de la v3 (juego…) no cuentan: solo que no cambie nada de la v1


def foto(c, tablas=TABLAS_V1):
    return {t: [tuple(r) for r in c.execute(f"SELECT {COLS_V1[t]} FROM {t} ORDER BY 1,2")] for t in tablas}


@pytest.fixture
def bd_v1(tmp_path):
    """BD v1 con 20 mazos demo, un favorito, una tachada, un construido y un trabajo con un mazo generado."""
    ruta = tmp_path / "fortuna.db"
    origen = db.conectar(tmp_path / "origen.db"); mazos.importar_demo(origen)
    c = sqlite3.connect(ruta); c.row_factory = sqlite3.Row
    c.executescript(V1.read_text(encoding="utf-8")); c.execute("PRAGMA user_version=1")
    c.execute("ATTACH ? AS o", (str(tmp_path / "origen.db"),))
    for t in ("impresion", "carta_scryfall", "mazo", "mazo_carta"): c.execute(f"INSERT INTO {t}({_cols(c, t)}) SELECT {_cols(c, t)} FROM o.{t}")
    c.commit(); c.execute("DETACH o")
    c.execute("INSERT INTO trabajo(id,formato,huella,estado) VALUES (1,'mod','h','hecho')")
    c.execute("UPDATE mazo SET favorito=1 WHERE id='demo-mod-01'")
    c.execute("UPDATE mazo SET construido=1, construido_en='2026-01-01' WHERE id='demo-com-03'")
    c.execute("UPDATE mazo SET trabajo_id=1, origen='generado', guardado=0 WHERE id='demo-mod-02'")
    nombre = c.execute("SELECT nombre FROM mazo_carta WHERE mazo_id='demo-mod-01' LIMIT 1").fetchone()[0]
    c.execute("INSERT INTO tachada VALUES ('demo-mod-01',?)", (nombre,))
    c.execute("INSERT INTO sincronizacion(fuente,estado,filas,copias) VALUES ('csv','ok',1,1)")
    c.commit(); c.close()
    return ruta


def test_migrar_no_cambia_ni_una_fila(bd_v1):
    v1 = sqlite3.connect(bd_v1); v1.row_factory = sqlite3.Row
    antes = foto(v1); v1.close()
    assert len(antes["mazo"]) == 20 and len(antes["tachada"]) == 1
    c = db.conectar(bd_v1)
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.VERSION
    assert foto(c) == antes
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    # el nuevo CHECK admite 'precon' y las tablas nuevas existen
    c.execute("INSERT INTO mazo(id,formato,titulo,registro,origen,creado) VALUES ('p','otro','P','{}','precon','x')")
    for t in ("mazo_borrado", "mtgjson_meta", "precon", "precon_detalle", "escritura", "escritura_linea", "ajuste", "auditoria"):
        c.execute(f"SELECT 1 FROM {t}")
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO mazo(id,formato,titulo,registro,origen,creado) VALUES ('q','otro','Q','{}','otro','x')")
    # las claves foráneas siguen apuntando a la tabla nueva: borrar un mazo arrastra sus cartas
    c.execute("DELETE FROM mazo WHERE id='demo-mod-01'")
    assert not c.execute("SELECT 1 FROM tachada WHERE mazo_id='demo-mod-01'").fetchone()
    assert not c.execute("SELECT 1 FROM mazo_carta WHERE mazo_id='demo-mod-01'").fetchone()


def test_migracion_idempotente_deja_bak_con_la_v1(bd_v1):
    db.conectar(bd_v1).close()
    bak = bd_v1.with_name("fortuna.v1.bak")
    assert bak.exists() and sqlite3.connect(bak).execute("PRAGMA user_version").fetchone()[0] == 1
    c = db.conectar(bd_v1); antes = foto(c, TABLAS_V1)
    c.close(); c = db.conectar(bd_v1)  # segundo arranque: nada cambia ni se vuelve a copiar
    assert foto(c) == antes and c.execute("PRAGMA user_version").fetchone()[0] == db.VERSION
    assert sqlite3.connect(bak).execute("SELECT COUNT(*) FROM mazo").fetchone()[0] == 20


def test_fallo_a_medias_deja_la_bd_en_v1(bd_v1, monkeypatch):
    roto = bd_v1.with_name("roto.sql")
    roto.write_text(migraciones.SCHEMA.read_text(encoding="utf-8") + "\nCREATE TABLE ¡mal;", encoding="utf-8")
    monkeypatch.setattr(migraciones, "SCHEMA", roto)
    with pytest.raises(sqlite3.Error): db.conectar(bd_v1)
    c = sqlite3.connect(bd_v1)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 1 and c.execute("SELECT COUNT(*) FROM mazo").fetchone()[0] == 20
    assert not c.execute("SELECT 1 FROM sqlite_master WHERE name IN ('mazo_nuevo','mazo_borrado')").fetchone()


def test_bd_nueva_y_migrada_tienen_las_mismas_columnas(bd_v1, tmp_path):
    a, b = db.conectar(bd_v1), db.conectar(tmp_path / "nueva.db")
    def forma(c): return {t[0]: [tuple(x) for x in c.execute(f"PRAGMA table_info({t[0]})")] for t in c.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'")}
    fa = forma(a); assert fa.pop("fila_coleccion_v2")   # el archivo de la v2 solo existe en las migradas
    assert fa == forma(b)
