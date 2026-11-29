import io, os, subprocess, sys
from pathlib import Path
from fortuna import db, inventario as inv, mazos as mz, respaldo
from tests.test_inventario import junto

RAIZ = Path(__file__).resolve().parent.parent


def test_volcado_restauracion_e_integridad(tmp_path):
    ruta = tmp_path / "f.db"; c = db.conectar(ruta)
    mz.importar_demo(c); inv.aplicar_csv(c, inv.parse_csv(junto()))
    with c:
        c.execute("UPDATE mazo SET construido=1 WHERE id IN ('demo-mod-01','demo-com-02')")
        c.execute("INSERT INTO tachada VALUES ('demo-mod-01','Sandworm')")
        c.execute("UPDATE mazo SET favorito=1 WHERE id='demo-mod-03'")
    antes = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("mazo", "fila_coleccion", "tachada")}
    # por la orden real, con el entorno de la app
    r = subprocess.run([sys.executable, "-B", "-m", "fortuna.respaldo"], cwd=RAIZ, capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "FORTUNA_DB": str(ruta), "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0, r.stderr
    nueva = tmp_path / "restaurada.db"
    res = respaldo.restaurar(nueva, io.StringIO(r.stdout))
    assert res["integridad"] == "ok" and res["construidos"] == 2
    assert (res["mazo"], res["fila_coleccion"], res["tachada"]) == (antes["mazo"], antes["fila_coleccion"], antes["tachada"])
    d = db.conectar(nueva)  # la app abre la BD restaurada sin migrar ni sembrar de más
    assert d.execute("PRAGMA user_version").fetchone()[0] == db.VERSION
    assert d.execute("SELECT favorito FROM mazo WHERE id='demo-mod-03'").fetchone()[0] == 1
    assert sum(inv.own(d).values()) == 794


def test_no_sobrescribe(tmp_path):
    import pytest
    (tmp_path / "x.db").write_text("x")
    with pytest.raises(SystemExit):
        respaldo.restaurar(tmp_path / "x.db", io.StringIO(""))


def test_volcado_v1_se_restaura_como_v1_y_la_app_la_migra(tmp_path):
    res = tmp_path / "r.db"
    respaldo.restaurar(res, io.StringIO("-- fortuna user_version=1\n" + (Path(__file__).parent / "fixtures" / "schema_v1.sql").read_text(encoding="utf-8")))
    import sqlite3
    assert sqlite3.connect(res).execute("PRAGMA user_version").fetchone()[0] == 1
    assert db.conectar(res).execute("PRAGMA user_version").fetchone()[0] == db.VERSION
