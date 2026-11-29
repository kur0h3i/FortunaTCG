"""Lanzador de escritorio sin ventana: puerto, carpeta de datos, un solo ejemplar y un arranque real con --servidor
(incluido un trabajo del generador, que pasa por el modo --generador del lanzador)."""
import json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AQUI))
import fortuna_desktop as fd  # noqa: E402

# FORTUNA_EXE=dist/Fortuna/Fortuna.exe: las pruebas de arranque usan el .exe construido (prueba de humo del CI)
LANZADOR = [os.environ["FORTUNA_EXE"]] if os.environ.get("FORTUNA_EXE") else [sys.executable, str(AQUI / "fortuna_desktop.py")]
abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def test_socket_libre_solo_en_127_0_0_1():
    s = fd.socket_libre()
    try:
        host, puerto = s.getsockname()
        assert host == "127.0.0.1" and puerto > 0
    finally: s.close()


def test_carpeta_de_datos(monkeypatch, tmp_path):
    monkeypatch.setenv("FORTUNA_CARPETA", str(tmp_path / "x"))
    assert fd.carpeta_datos() == tmp_path / "x"
    monkeypatch.delenv("FORTUNA_CARPETA"); monkeypatch.setenv("APPDATA", str(tmp_path))
    assert fd.carpeta_datos() == tmp_path / "Fortuna"


def test_un_solo_ejemplar(tmp_path):
    a, b = fd.Ejemplar(tmp_path), fd.Ejemplar(tmp_path)
    assert a.tomar() and not b.tomar()
    a.f.close()   # al cerrar (o morir el proceso) se suelta
    assert b.tomar()


def _esperar(f, seg=60):
    fin = time.monotonic() + seg
    while time.monotonic() < fin:
        if f.exists():
            try: return json.loads(f.read_text(encoding="utf-8"))
            except ValueError: pass
        time.sleep(0.2)
    raise AssertionError(f"no apareció {f}")


def _pedir(url, cuerpo=None):
    req = urllib.request.Request(url, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                 headers={"Content-Type": "application/json"})
    with abrir(req, timeout=10) as r: return r.status, json.load(r)


@pytest.fixture
def servidor(tmp_path):
    env = {**os.environ, "FORTUNA_CARPETA": str(tmp_path / "datos"), "FORTUNA_PRECIOS": "0", "PYTHONUTF8": "1"}
    env.pop("FORTUNA_DB", None)
    p = subprocess.Popen([*LANZADOR, "--servidor"], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        yield p, tmp_path / "datos", env
    finally:
        if p.poll() is None: p.kill()
        p.communicate(timeout=10)


def test_arranca_responde_y_cierra_limpio(servidor):
    p, carpeta, env = servidor
    inst = _esperar(carpeta / "instancia.json")
    assert inst["url"].startswith("http://127.0.0.1:")
    assert _pedir(inst["url"] + "/api/salud") == (200, {"ok": True})
    assert (carpeta / "fortuna.db").is_file() and (carpeta / "fortuna.log").is_file()

    # un segundo arranque no levanta otro servidor: avisa al primero y termina
    otro = subprocess.run([*LANZADOR, "--servidor"], env=env, timeout=30, capture_output=True)
    assert otro.returncode == 0 and p.poll() is None
    assert "otro arranque pidió enfocar" in (carpeta / "fortuna.log").read_text(encoding="utf-8")

    assert fd.avisar_al_otro(carpeta, b"salir")
    assert p.wait(timeout=20) == 0
    assert not (carpeta / "instancia.json").exists()


def test_generar_usa_el_modo_generador_del_lanzador(servidor):
    p, carpeta, _ = servidor
    url = _esperar(carpeta / "instancia.json")["url"]
    st, r = _pedir(url + "/api/trabajos", {"formato": "mod", "colores": "WU", "modo": "exacto"})
    assert st == 202, r
    id_ = r["trabajo"]["id"]
    fin = time.monotonic() + 180
    while time.monotonic() < fin and _pedir(url + "/api/trabajos/actual")[1]["trabajo"]:
        time.sleep(0.5)
    st, r = _pedir(url + "/api/trabajos/ultimo?formato=mod")
    assert r["trabajo"]["id"] == id_ and r["trabajo"]["estado"] == "hecho", r["trabajo"]
    assert fd.avisar_al_otro(carpeta, b"salir") and p.wait(timeout=20) == 0
