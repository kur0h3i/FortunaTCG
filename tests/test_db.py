from fortuna import db


def test_semilla_497_e_idempotente(tmp_path):
    ruta = tmp_path / "f.db"
    c = db.conectar(ruta)
    assert c.execute("SELECT COUNT(*) FROM impresion").fetchone()[0] == 418
    assert c.execute("SELECT COUNT(*) FROM carta_scryfall").fetchone()[0] == 418
    c.close()
    c = db.conectar(ruta)  # segundo arranque: nada duplicado
    assert c.execute("SELECT COUNT(*) FROM impresion").fetchone()[0] == 418
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.VERSION
    assert c.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_un_solo_trabajo_vivo(tmp_path):
    import sqlite3, pytest
    c = db.conectar(tmp_path / "f.db")
    c.execute("INSERT INTO trabajo(formato,huella,estado) VALUES ('mod','h','corriendo')")
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO trabajo(formato,huella,estado) VALUES ('com','h','en_cola')")
    c.execute("INSERT INTO trabajo(formato,huella,estado) VALUES ('com','h','hecho')")
