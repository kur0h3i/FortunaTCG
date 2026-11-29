import glob, json, subprocess, sys
from pathlib import Path
import pytest
from fortuna import db, inventario as inv

RAIZ = Path(__file__).resolve().parent.parent
CSVS = sorted(glob.glob(str(RAIZ / "datos" / "muestra-csv" / "*.csv")))


@pytest.fixture
def con(tmp_path):
    return db.conectar(tmp_path / "f.db")


def junto():
    return "\n".join(Path(f).read_text(encoding="utf-8-sig") for f in CSVS)


def test_679_copias_y_own_identico_a_lib(con):
    r = inv.aplicar_csv(con, inv.parse_csv(junto()))
    assert r["copias"] == 794 and r["aviso"] is None
    assert con.execute("SELECT COUNT(DISTINCT impresion_id) FROM fila_coleccion WHERE cantidad+foil>0").fetchone()[0] == 418
    esperado = subprocess.run([sys.executable, "-B", "-c", "import lib,json;print(json.dumps(lib.own))"],
                              cwd=RAIZ / "generador", capture_output=True, text=True, check=True).stdout
    assert dict(inv.own(con)) == {k: v for k, v in json.loads(esperado).items() if v > 0}


@pytest.mark.parametrize("texto,linea", [
    ("Set,Foo\nbro,1", 1),
    ("Set,CollectorNumber,Quantity,FoilQuantity,Provider\nb;ro,1,1,0,x", 2),
    ("Set,CollectorNumber,Quantity,FoilQuantity,Provider\nbro,1,-1,0,x", 2),
    ("Set,CollectorNumber,Quantity,FoilQuantity,Provider\nbro,1,1,99999,x", 2),
    ("Set,CollectorNumber,Quantity,FoilQuantity,Provider\nbro,../1,1,0,x", 2),
])
def test_csv_malo_422_sin_cambios(con, texto, linea):
    inv.aplicar_csv(con, inv.parse_csv(junto()))
    antes = con.execute("SELECT COUNT(*), SUM(cantidad+foil) FROM fila_coleccion").fetchone()[:]
    with pytest.raises(inv.CsvInvalido) as e:
        inv.parse_csv(texto)
    assert e.value.linea == linea
    assert con.execute("SELECT COUNT(*), SUM(cantidad+foil) FROM fila_coleccion").fetchone()[:] == antes


def test_csv_vacio_o_enorme(con):
    with pytest.raises(inv.CsvInvalido):
        inv.parse_csv("Set,CollectorNumber,Quantity,FoilQuantity,Provider\n")
    with pytest.raises(inv.CsvInvalido):
        inv.parse_csv("x" * 1_000_001)
    filas = "\n".join(f"bro,{i},1,0,x" for i in range(10_001))
    with pytest.raises(inv.CsvInvalido):
        inv.parse_csv("Set,CollectorNumber,Quantity,FoilQuantity,Provider\n" + filas)


def test_suma_cero_no_se_aplica_y_conserva_la_buena(con):
    inv.aplicar_csv(con, inv.parse_csv(junto()))
    with pytest.raises(inv.SincronizacionInvalida):
        inv.aplicar_csv(con, inv.parse_csv("Set,CollectorNumber,Quantity,FoilQuantity,Provider\nbro,1,0,0,x"))
    assert sum(inv.own(con).values()) == 794
    assert con.execute("SELECT estado FROM sincronizacion ORDER BY id DESC LIMIT 1").fetchone()[0] == "error"


def test_impresion_desconocida_avisa(con):
    r = inv.aplicar_csv(con, inv.parse_csv(junto() + "\nzzz,9,2,0,x"))
    assert r["copias"] == 794 and "zzz/9" in r["aviso"]


def test_csv_resuelve_impresion_con_uuid_sin_clave_csv(tmp_path):
    c = db.conectar(tmp_path / "f.db")
    s, n, nombre = c.execute("SELECT set_code, collector, nombre FROM impresion WHERE gathers_id LIKE 'csv:%' LIMIT 1").fetchone()
    c.execute("UPDATE impresion SET gathers_id='uuid-1' WHERE set_code=? AND collector=?", (s, n)); c.commit()
    r = inv.aplicar_csv(c, [(s, n, 2, 0), ("zzz", "1", 1, 0)])
    assert r["filas"] == 1 and r["copias"] == 2 and "zzz/1" in r["aviso"]
    assert inv.own(c)[nombre] == 2
