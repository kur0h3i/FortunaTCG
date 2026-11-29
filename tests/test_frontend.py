import re
from pathlib import Path

ESTATICO = Path(__file__).resolve().parent.parent / "static"


def test_sin_innerhtml_ni_escrituras_html():
    for f in ESTATICO.glob("*.js"):
        t = f.read_text(encoding="utf-8")
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function", t), f.name


def test_index_sin_codigo_en_linea_ni_fuentes_externas():
    t = (ESTATICO / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)", t) and "<style" not in t and " style=" not in t
    assert "googleapis" not in t and "googleapis" not in (ESTATICO / "app.css").read_text(encoding="utf-8")
    assert all((ESTATICO / "fonts" / n).is_file() for n in ("archivo-latin.woff2", "jbmono-latin.woff2"))


def test_el_servidor_sirve_la_web():
    from fastapi.testclient import TestClient
    from fortuna.main import crear_app
    import tempfile
    with tempfile.TemporaryDirectory() as d, TestClient(crear_app(Path(d) / "f.db")) as c:
        assert "Fortuna" in c.get("/").text and c.get("/static/app.js").status_code == 200
        assert c.get("/static/fonts/archivo-latin.woff2").status_code == 200


def test_imprimir_sin_navegacion_ni_botones():
    css = (ESTATICO / "app.css").read_text(encoding="utf-8")
    impr = css[css.index("@media print"):]
    assert ".top" in impr and ".filters" in impr and "window.print()" in (ESTATICO / "coleccion.js").read_text(encoding="utf-8")
