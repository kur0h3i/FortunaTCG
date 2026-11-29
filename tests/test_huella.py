"""cli huella: foto de solo lectura para comparar una BD antes y después de migrar."""
import json, subprocess, sys
from pathlib import Path
from fortuna import cli, db, inventario as inv, mazos as mz
from tests.test_inventario import junto

RAIZ = Path(__file__).resolve().parent.parent


def preparar(ruta):
    c = db.conectar(ruta); mz.importar_demo(c); inv.aplicar_csv(c, inv.parse_csv(junto()))
    with c:
        c.execute("UPDATE mazo SET construido=1 WHERE id='demo-com-02'"); c.execute("UPDATE mazo SET favorito=1 WHERE id='demo-mod-03'")
        c.execute("INSERT INTO tachada VALUES ('demo-mod-01','Sandworm')")
    c.close()


def test_misma_bd_misma_huella_y_no_escribe(tmp_path):
    ruta = tmp_path / "f.db"; preparar(ruta)
    antes = ruta.stat().st_mtime_ns
    h = cli.huella(ruta)
    assert h == cli.huella(ruta) and ruta.stat().st_mtime_ns == antes
    assert sum(h["own"].values()) == 794 and h["copias"] == {"csv": 794}
    assert h["construidos"] == ["demo-com-02"] and h["favoritos"] == ["demo-mod-03"] and h["tachadas"] == [["demo-mod-01", "Sandworm"]]
    assert len(h["estados"]) == 20 and h["lapidas"] == [] and h["escrituras"] == {}


def test_orden_real_da_json_ordenado(tmp_path):
    ruta = tmp_path / "f.db"; preparar(ruta)
    r = subprocess.run([sys.executable, "-B", "-m", "fortuna.cli", "huella", str(ruta)], cwd=RAIZ, capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == cli.huella(ruta) and list(json.loads(r.stdout)) == sorted(json.loads(r.stdout))
