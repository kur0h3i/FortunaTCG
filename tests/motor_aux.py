import json, os, subprocess, sys
from collections import Counter
from pathlib import Path
from fortuna import db, inventario as inv, mazos as mz
from tests.test_inventario import junto

GEN = Path(__file__).resolve().parent.parent / "generador"


def preparar(tmp_path, construidos=()):
    """Devuelve (entrada_path, libre Counter, cartas). libre = own - copias de los mazos construidos."""
    c = db.conectar(tmp_path / "f.db"); mz.importar_demo(c); inv.aplicar_csv(c, inv.parse_csv(junto()))
    libre = Counter(inv.own(c))
    for m in construidos:
        for n, q in mz.cartas_de(c, m).items():
            if n not in mz.BAS: libre[n] -= q
    cartas = [json.loads(r[0]) for r in c.execute("SELECT datos FROM carta_scryfall")]
    ent = tmp_path / "entrada.json"; ent.write_text(json.dumps({"cartas": cartas, "libre": dict(libre)}))
    return ent, libre, cartas


def correr(ent, salida, *args, timeout=600):
    env = {"PATH": "/usr/bin:/bin", "FORTUNA_ENTRADA": str(ent), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-B", "run.py", "--entrada", str(ent), "--salida", str(salida), *args],
                          cwd=GEN, env=env, capture_output=True, text=True, timeout=timeout)
