import os, sys
sys.dont_write_bytecode = True
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


def pytest_collection_modifyitems(config, items):
    import pytest
    sel = config.getoption("-m")
    for it in items:
        for m in ("red", "lento"):
            if m in it.keywords and m not in sel:
                it.add_marker(pytest.mark.skip(reason=f"marcado {m}: usa -m {m}"))


import pytest


@pytest.fixture(autouse=True)
def _sin_red_real(request, monkeypatch):
    """Ningún test (salvo los marcados red) puede salir a una URL real: solo MockTransport."""
    if "red" in request.keywords: return
    import httpx
    def prohibido(self, req): raise AssertionError(f"red real prohibida en los tests: {req.method} {req.url}")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", prohibido)


@pytest.fixture(autouse=True)
def _sin_espera_mtgjson(monkeypatch):
    """El límite global de 1 petición/s a MTGJSON se apaga en los tests (el test del límite pone su propio reloj)."""
    import fortuna.mtgjson as mj
    monkeypatch.setattr(mj, "LIMITE", mj.Limitador(intervalo=0))


@pytest.fixture(autouse=True)
def _sin_precios_al_arrancar(monkeypatch):
    """La app pide precios al arrancar en un hilo; en los tests, apagado (test_precios lo prueba aparte)."""
    monkeypatch.setenv("FORTUNA_PRECIOS", "0")
