import subprocess, sys
from pathlib import Path

GEN = Path(__file__).resolve().parent.parent / "generador"


def test_validate_da_cero_problemas():
    r = subprocess.run([sys.executable, "-B", "validate.py"], cwd=GEN, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "problemas: 0" in r.stdout


def test_salud():
    from fastapi.testclient import TestClient
    from fortuna.main import app
    assert TestClient(app).get("/api/salud").json() == {"ok": True}
