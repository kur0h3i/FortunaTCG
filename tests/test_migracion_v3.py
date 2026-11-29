"""Migración v2 -> v3 (fila_coleccion pasa a vista sobre coleccion+copia) con un esquema v2 congelado (fixtures/schema_v2.sql)."""
import sqlite3
from pathlib import Path
import pytest
from fortuna import cli, db, inventario as inv, mazos
from tests.test_inventario import junto

V2 = Path(__file__).parent / "fixtures" / "schema_v2.sql"


@pytest.fixture
def bd_v2(tmp_path):
    """BD v2 con 4 CSV de muestra repartidos en 'csv' y en una colección de GatheRs, 20 mazos y marcas."""
    o = db.conectar(tmp_path / "origen.db"); mazos.importar_demo(o); inv.aplicar_csv(o, inv.parse_csv(junto())); o.close()
    ruta = tmp_path / "fortuna.db"
    c = sqlite3.connect(ruta); c.executescript(V2.read_text(encoding="utf-8")); c.execute("PRAGMA user_version=2")
    c.execute("ATTACH ? AS o", (str(tmp_path / "origen.db"),))
    for t in ("impresion", "carta_scryfall", "mazo", "mazo_carta"):
        cols = ",".join(r[1] for r in c.execute(f"PRAGMA table_info({t})")); c.execute(f"INSERT INTO {t}({cols}) SELECT {cols} FROM o.{t}")
    c.execute("INSERT INTO fila_coleccion SELECT CASE WHEN n % 2 THEN 'csv' ELSE 'Mi colección' END, impresion_id, cantidad, foil "
              "FROM (SELECT row_number() OVER (ORDER BY impresion_id) n, * FROM o.fila_coleccion)")
    c.execute("INSERT INTO fila_coleccion SELECT 'vacía', impresion_id, 0, 0 FROM o.fila_coleccion LIMIT 3")   # 0/0: no se copia
    c.commit(); c.execute("DETACH o")
    c.execute("UPDATE mazo SET construido=1, construido_en='2026-01-01' WHERE id IN ('demo-com-03','demo-mod-04')")
    c.execute("UPDATE mazo SET favorito=1 WHERE id='demo-mod-01'")
    c.execute("INSERT INTO tachada VALUES ('demo-mod-01','Sandworm')")
    c.execute("INSERT INTO mazo_borrado VALUES ('demo-x','demo','X','2026-01-01')")
    c.commit(); c.close()
    return ruta


def test_huella_identica_y_colecciones_por_origen(bd_v2):
    antes = cli.huella(bd_v2)
    assert sum(antes["own"].values()) == 794 and set(antes["copias"]) == {"csv", "Mi colección"}
    c = db.conectar(bd_v2)
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.VERSION
    assert cli.huella(bd_v2) == antes
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert {tuple(r) for r in c.execute("SELECT nombre, origen FROM coleccion")} == {("csv", "propia"), ("Mi colección", "gathers"), ("vacía", "gathers")}
    assert c.execute("SELECT COUNT(*) FROM fila_coleccion_v2").fetchone()[0] == 418 + 3   # archivo intacto hasta v4
    assert c.execute("SELECT 1 FROM sqlite_master WHERE type='view' AND name='fila_coleccion'").fetchone()
    # cada fila de v2 da un lote normal y/o uno foil, sin estado ni idioma; mazos y marcas intactos, con juego mtg
    v2 = sqlite3.connect(bd_v2.with_name("fortuna.v2.bak"))
    normal, foil = v2.execute("SELECT COUNT(CASE WHEN cantidad>0 THEN 1 END), COUNT(CASE WHEN foil>0 THEN 1 END) FROM fila_coleccion").fetchone()
    assert dict(c.execute("SELECT acabado, COUNT(*) FROM copia WHERE estado='' AND idioma='' GROUP BY 1").fetchall()) == {"normal": normal, "foil": foil}
    assert c.execute("SELECT COUNT(*) FROM copia").fetchone()[0] == normal + foil
    assert c.execute("SELECT COUNT(*), COUNT(DISTINCT juego) FROM mazo").fetchone()[:] == (20, 1) and c.execute("SELECT juego FROM mazo LIMIT 1").fetchone()[0] == "mtg"
    assert c.execute("SELECT COUNT(*) FROM mazo_carta").fetchone()[0] == v2.execute("SELECT COUNT(*) FROM mazo_carta").fetchone()[0]
    assert {r[1] for r in c.execute("PRAGMA table_info(impresion)")} >= {"juego", "ext_id", "tcgplayer_id", "clave"}
    for t in ("carta_ext", "precio", "valor_diario", "deseo", "compra"): c.execute(f"SELECT 1 FROM {t}")
    assert c.execute("SELECT 1 FROM sqlite_master WHERE name='un_trabajo_vivo'").fetchone()   # el índice de trabajo sobrevive a la reconstrucción
    # la app sigue escribiendo: el CSV entra en la colección 'csv' y no toca la de GatheRs
    inv.aplicar_csv(c, inv.parse_csv(junto()))
    assert cli.huella(bd_v2)["copias"] == {"csv": 794, "Mi colección": antes["copias"]["Mi colección"]}


def test_idempotente_y_bak_v2_una_sola_vez(bd_v2):
    db.conectar(bd_v2).close()
    bak = bd_v2.with_name("fortuna.v2.bak")
    assert sqlite3.connect(bak).execute("PRAGMA user_version").fetchone()[0] == 2
    mt = bak.stat().st_mtime_ns; h = cli.huella(bd_v2)
    db.conectar(bd_v2).close()
    assert bak.stat().st_mtime_ns == mt and cli.huella(bd_v2) == h


def test_fk_rota_deja_la_bd_en_v2(bd_v2):
    c = sqlite3.connect(bd_v2)
    c.execute("INSERT INTO fila_coleccion VALUES ('csv','no-existe',1,0)"); c.commit(); c.close()   # foreign_keys apagado por defecto
    antes = cli.huella(bd_v2)
    with pytest.raises(sqlite3.IntegrityError): db.conectar(bd_v2)
    c = sqlite3.connect(bd_v2)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 2
    assert not c.execute("SELECT 1 FROM sqlite_master WHERE name IN ('coleccion','copia','fila_coleccion_v2')").fetchone()
    assert c.execute("SELECT type FROM sqlite_master WHERE name='fila_coleccion'").fetchone()[0] == "table"
    assert cli.huella(bd_v2) == antes
    bak = bd_v2.with_name("fortuna.v2.bak"); mt = bak.stat().st_mtime_ns
    with pytest.raises(sqlite3.IntegrityError): db.conectar(bd_v2)
    assert bak.stat().st_mtime_ns == mt


def test_v_desconocida_no_arranca(tmp_path):
    c = sqlite3.connect(tmp_path / "f.db"); c.execute("PRAGMA user_version=9"); c.close()
    with pytest.raises(RuntimeError): db.conectar(tmp_path / "f.db")


def test_bak_por_bd_y_sin_pisar_tras_restaurar(bd_v2):
    import shutil
    otra = bd_v2.with_name("otra.db"); shutil.copy(bd_v2, otra)
    db.conectar(bd_v2).close(); db.conectar(otra).close()
    bak, bak_otra = bd_v2.with_name("fortuna.v2.bak"), bd_v2.with_name("otra.v2.bak")   # dos BD en la misma carpeta: un .bak cada una
    assert all(sqlite3.connect(b).execute("PRAGMA user_version").fetchone()[0] == 2 for b in (bak, bak_otra))
    mt = bak.stat().st_mtime_ns
    # restaurar el .bak tal cual y migrar otra vez: mismo contenido, ningún .bak nuevo
    for sufijo in ("", "-wal", "-shm"): bd_v2.with_name(bd_v2.name + sufijo).unlink(missing_ok=True)
    shutil.copy(bak, bd_v2); db.conectar(bd_v2).close()
    assert sorted(p.name for p in bd_v2.parent.glob("fortuna.v2*.bak")) == ["fortuna.v2.bak"]
    # restaurar una v2 con cambios: el .bak viejo no se pisa y se deja otro con sello de fecha
    for sufijo in ("", "-wal", "-shm"): bd_v2.with_name(bd_v2.name + sufijo).unlink(missing_ok=True)
    shutil.copy(bak, bd_v2)
    c = sqlite3.connect(bd_v2); c.execute("INSERT INTO tachada VALUES ('demo-mod-01','Otra')"); c.commit(); c.close()
    db.conectar(bd_v2).close()
    assert bak.stat().st_mtime_ns == mt
    nuevos = [p for p in bd_v2.parent.glob("fortuna.v2.*.bak")]
    assert len(nuevos) == 1 and sqlite3.connect(nuevos[0]).execute("SELECT COUNT(*) FROM tachada WHERE nombre='Otra'").fetchone()[0] == 1


@pytest.mark.parametrize("cambio, pista", [
    ("UPDATE fila_coleccion SET coleccion_id=printf('%.61c','x') WHERE coleccion_id='Mi colección'", "61 caracteres"),
    ("UPDATE fila_coleccion SET coleccion_id='' WHERE coleccion_id='Mi colección'", "«» (0 caracteres)"),
    ("UPDATE fila_coleccion SET foil=10001 WHERE rowid=(SELECT MIN(rowid) FROM fila_coleccion)", "foil 10001"),
])
def test_v2_que_no_cabe_en_v3_no_toca_la_bd(bd_v2, cambio, pista):
    from fortuna.migraciones import MigracionImposible
    c = sqlite3.connect(bd_v2); c.execute(cambio); c.commit(); c.close()
    antes = cli.huella(bd_v2)
    with pytest.raises(MigracionImposible) as e: db.conectar(bd_v2)
    assert pista in str(e.value) and "sigue en v2" in str(e.value)
    assert cli.huella(bd_v2) == antes and not bd_v2.with_name("fortuna.v2.bak").exists()
    assert sqlite3.connect(bd_v2).execute("SELECT type FROM sqlite_master WHERE name='fila_coleccion'").fetchone()[0] == "table"


def test_v3_provisional_sin_lotes_no_se_abre(tmp_path):
    ruta = tmp_path / "f.db"
    c = sqlite3.connect(ruta); c.execute("CREATE TABLE copia (coleccion_id, impresion_id, cantidad, foil, cambiado)"); c.execute("PRAGMA user_version=3"); c.close()
    with pytest.raises(RuntimeError, match="v2.bak"): db.conectar(ruta)
