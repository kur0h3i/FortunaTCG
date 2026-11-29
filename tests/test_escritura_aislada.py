"""Aislamiento del código que escribe en GatheRs (plan 4.3). Sustituye a test_solo_get."""
import ast, re
from pathlib import Path
import httpx, pytest
from fortuna import db, inventario as inv
from fortuna.gathers import Gathers
from fortuna.gathers_escritura import Escritor, EscrituraNoPermitida
from tests.gathers_falso import Falso, MAGIC
from tests.test_gathers import cli  # noqa: F401

PAQUETE = Path(__file__).resolve().parent.parent / "fortuna"
METODOS = {"post", "put", "patch", "delete", "request", "send"}
EXENTOS = {"gathers_escritura.py", "scryfall.py"}   # scryfall.py hace POST a Scryfall (/cards/collection), no a GatheRs
UUID = "11111111-1111-1111-1111-111111111111"


def test_sincronizar_solo_emite_get():
    f = Falso(); c = db.conectar(":memory:"); inv.sincronizar_gathers(c, cli(f), MAGIC)
    assert set(f.metodos) == {"GET"} and f.metodos
    assert not any(m in p for p in f.peticiones for m in ("/add", "/remove", "/rename", "/move", "/delete", "purchase_history"))


PROHIBIDOS = {"urllib.request", "http.client", "requests", "aiohttp", "socket", "subprocess", "importlib"}
PERMITIDOS = {"subprocess": {"trabajos.py", "meta.py"}, "httpx": {"gathers.py", "gathers_escritura.py", "scryfall.py", "mtgjson.py", "riftbound.py", "combos.py", "meta.py", "nombres.py"}}   # quién puede importar qué (riftbound.py, combos.py, meta.py y nombres.py: solo GET, no están en EXENTOS; meta.py usa git solo para listar un repo público)
VERBOS_HTTPX = METODOS | {"get", "head", "options", "stream", "Client", "AsyncClient", "Request"}


def llamadas_de_red_no_get(arbol):
    """Llamadas .post/.put/... sobre algo que no sea el `app` de FastAPI (los decoradores @app.post no son red), aunque se guarden sin llamar
    (`m = c.post`), instancias httpx.Client(method=...) y .stream/.request con un método que no es GET."""
    malas = []
    for n in ast.walk(arbol):
        if isinstance(n, ast.Attribute) and n.attr in METODOS and not (isinstance(n.value, ast.Name) and n.value.id == "app"): malas.append((n.lineno, n.attr))
        if not isinstance(n, ast.Call): continue
        f = n.func
        if isinstance(f, ast.Attribute):
            if f.attr in ("stream", "request") and n.args and isinstance(n.args[0], ast.Constant) and str(n.args[0].value).upper() != "GET": malas.append((n.lineno, f.attr))
            if f.attr == "Client" and any(k.arg == "method" for k in n.keywords): malas.append((n.lineno, "Client(method=)"))
    return malas


def rodeos(arbol, nombre):
    """Formas de saltarse el detector: imports de librerías de red/procesos fuera de su módulo, `from httpx import post`, getattr/__import__ dinámicos."""
    malas = []
    for n in ast.walk(arbol):
        mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
        for m in mods:
            raiz = next((k for k in list(PROHIBIDOS) + ["httpx"] if m == k or m.startswith(k + ".")), None)
            if raiz and nombre not in PERMITIDOS.get(raiz, set()): malas.append((n.lineno, f"import {m}"))
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "httpx":
            malas += [(n.lineno, f"from httpx import {a.name}") for a in n.names if a.name in VERBOS_HTTPX or a.name == "*"]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            if n.func.id == "__import__": malas.append((n.lineno, "__import__"))
            if n.func.id in ("getattr", "setattr") and not (len(n.args) > 1 and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str) and n.args[1].value not in METODOS):
                malas.append((n.lineno, n.func.id + " dinámico"))
    return malas


def modulos():
    return sorted(f for f in PAQUETE.rglob("*.py") if "__pycache__" not in f.parts)


def test_estructural_ningun_otro_modulo_escribe_por_red():
    vistos = 0
    for f in modulos():
        arbol = ast.parse(f.read_text(encoding="utf-8")); vistos += 1
        if f.name not in EXENTOS: assert llamadas_de_red_no_get(arbol) == [], f.name
        assert rodeos(arbol, f.name) == [], f.name
    assert vistos >= 10


def test_scryfall_no_se_exime_del_todo_no_conoce_gathers():
    t = (PAQUETE / "scryfall.py").read_text(encoding="utf-8"); arbol = ast.parse(t)
    assert "GATHERS_URL" not in t and "/api/collection" not in t
    nombres = {a.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names} | {n.module or "" for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)}
    assert not any("gathers" in x for x in nombres)


def test_el_detector_estructural_detecta_un_post_de_otro_modulo():
    """El detector no es decorativo: sobre código mutado con un POST ajeno falla."""
    for codigo in ("import httpx\ndef f(): httpx.Client().post('/api/collection/add')", "def g(c): c.delete('/x')", "def h(c): c.stream('POST', '/x')",
                   "def k(c): c.request('GET', '/x'); c.request('PUT', '/y')", "def m(c): f = c.post; f('/x')"):
        assert llamadas_de_red_no_get(ast.parse(codigo)), codigo
    assert llamadas_de_red_no_get(ast.parse("@app.post('/x')\ndef f(): pass\ndef g(c): c.stream('GET', '/x')")) == []


@pytest.mark.parametrize("codigo", [
    "import urllib.request", "from urllib.request import urlopen", "import http.client", "from http import client\nimport http.client as h", "import requests", "from requests import post",
    "import aiohttp", "import socket", "from socket import create_connection", "import subprocess", "from httpx import post", "from httpx import Client as C, stream",
    "from httpx import *", "import importlib", "def f(c, n): return getattr(c, n)('/x')", "def f(c): return getattr(c, 'po' + 'st')", "def f(c): return getattr(c, 'post')",
    "def f(): return __import__('requests')", "def f(c, n): setattr(c, n, 1)"])
def test_el_detector_de_rodeos_detecta_cada_forma(codigo):
    assert rodeos(ast.parse(codigo), "otro.py"), codigo


def test_el_detector_de_rodeos_respeta_la_lista_corta_y_no_da_falsos_positivos():
    assert rodeos(ast.parse("import httpx"), "gathers.py") == [] and rodeos(ast.parse("import subprocess"), "trabajos.py") == []
    assert rodeos(ast.parse("import httpx"), "main.py") and rodeos(ast.parse("import subprocess"), "gathers.py")
    assert rodeos(ast.parse("import urllib.parse\ndef f(c): return getattr(c, 'nombre')"), "main.py") == []


def test_gathers_escritura_solo_contiene_rutas_de_la_lista_blanca():
    texto = (PAQUETE / "gathers_escritura.py").read_text(encoding="utf-8"); arbol = ast.parse(texto)
    fragmentos = [n.value for n in ast.walk(arbol) if isinstance(n, ast.Constant) and isinstance(n.value, str) and "/api/" in n.value]
    assert fragmentos and all(re.match(r"^/api/collection/(add$|cards/)", x) for x in fragmentos), fragmentos
    assert "remove" not in texto      # borrar una colección entera no existe en el código
    assert [n.lineno for n in ast.walk(arbol) if isinstance(n, ast.Attribute) and n.attr == "post"].__len__() == 1   # un único _post
    assert not any(isinstance(n, ast.Constant) and n.value == "remove" for n in ast.walk(arbol))


def test_gathers_py_no_importa_el_modulo_de_escritura():
    arbol = ast.parse((PAQUETE / "gathers.py").read_text(encoding="utf-8"))
    nombres = {a.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names} | {n.module or "" for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)}
    assert not any("gathers_escritura" in x for x in nombres)
    assert not llamadas_de_red_no_get(arbol)


@pytest.mark.parametrize("ruta,cuerpo", [
    ("/api/collection/remove/col-precons", {}),                                   # borrar una colección entera: no existe
    ("/api/collection/cards/col-bro/add", dict(id=UUID, quantity=1, foilQuantity=0)),     # otra colección
    ("/api/collection/cards/col-bro/delete", dict(id=UUID, quantity=1, foilQuantity=0)),
    ("/api/collection/cards/col-precons/remove", dict(id=UUID, quantity=1, foilQuantity=0)),
    ("/api/collection/cards/col-precons/add/extra", dict(id=UUID, quantity=1, foilQuantity=0)),
    ("/api/collection/cards/col-precons/../col-bro/add", dict(id=UUID, quantity=1, foilQuantity=0)),
    ("/api/collection/cards/col-precons/add", dict(id=UUID, quantity=-1, foilQuantity=0)),   # negativa
    ("/api/collection/cards/col-precons/add", dict(id=UUID, quantity=101, foilQuantity=0)),  # por encima del tope
    ("/api/collection/cards/col-precons/add", dict(id=UUID, quantity=True, foilQuantity=0)),
    ("/api/collection/cards/col-precons/add", dict(id=UUID, quantity="1", foilQuantity=0)),
    ("/api/collection/cards/col-precons/add", dict(id=UUID, quantity=1, foilQuantity=0, purchasePrice=3)),   # campo extra
    ("/api/collection/cards/col-precons/add", dict(id="no-uuid", quantity=1, foilQuantity=0)),
    ("/api/collection/cards/col-precons/delete", dict(id=UUID, quantity=1)),
    ("/api/collection/add", {"id": "Otra"}), ("/api/collection/add", {"id": "Precons", "x": 1}),
    ("/api/mtg/cards", {}), ("/api/collection/list", {}), ("//api/collection/add", {"id": "Precons"}),
])
def test_el_cliente_de_escritura_rechaza_antes_de_tocar_la_red(ruta, cuerpo):
    f = Falso(escritura=True); e = Escritor("http://gathers.test", "col-precons", transport=f.transporte(), dormir=lambda s: None)
    with pytest.raises(EscrituraNoPermitida): e._post(ruta, cuerpo)
    assert f.peticiones == [] and f.escrituras == []


def test_sin_id_de_precons_solo_se_puede_crear_la_coleccion():
    f = Falso(escritura=True); e = Escritor("http://gathers.test", transport=f.transporte(), dormir=lambda s: None)
    with pytest.raises(EscrituraNoPermitida): e._post("/api/collection/cards/col-bro/add", dict(id=UUID, quantity=1, foilQuantity=0))
    assert e.crear_coleccion() == "col-precons" == e.precons_id
    with pytest.raises(EscrituraNoPermitida): Escritor("http://gathers.test", "../x")


def test_get_no_es_un_metodo_del_cliente_de_escritura():
    e = Escritor("http://gathers.test", "col-precons", transport=Falso(escritura=True).transporte())
    assert not any(hasattr(e, m) for m in ("get", "put", "patch", "delete", "request", "remove", "borrar_coleccion"))


def test_con_escritura_apagada_el_falso_no_acepta_posts_y_la_red_real_esta_bloqueada():
    f = Falso(); e = Escritor("http://gathers.test", transport=f.transporte(), dormir=lambda s: None)
    with pytest.raises(Exception): e.crear_coleccion()      # 405 simulado -> GathersNoResponde
    with pytest.raises(AssertionError, match="red real prohibida"):
        httpx.Client().get("http://127.0.0.1:9/x")
