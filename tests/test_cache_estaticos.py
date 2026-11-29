from fastapi.testclient import TestClient
from fortuna.main import crear_app


def test_estaticos_se_revalidan(tmp_path):
    c = TestClient(crear_app(str(tmp_path / "f.db")))
    for ruta in ("/", "/static/app.js"):
        assert c.get(ruta).headers["cache-control"] == "no-cache"
