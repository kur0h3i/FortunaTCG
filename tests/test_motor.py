import json
from collections import Counter
import pytest
from fortuna.mazos import validar_mazo, parse
from tests.motor_aux import preparar, correr


def comprobar(mazos, libre, cartas, label):
    info = {c["name"]: c for c in cartas}
    for m in mazos:
        probs, _ = validar_mazo(m["t"], label, m["txt"], info, libre)
        assert probs == [], probs
        usado = Counter()
        for sec in parse(m["txt"]).values(): usado.update(sec)
        assert all(usado[n] <= libre[n] for n in usado if n not in ("Plains", "Island", "Swamp", "Mountain", "Forest"))


def test_modern_solo_cartas_libres(tmp_path):
    ent, libre, cartas = preparar(tmp_path, construidos=["demo-mod-01"])
    r = correr(ent, tmp_path / "s.json", "--formato", "mod", "--combos", "WU", "--max-trabajos", "5")
    assert r.returncode == 0, r.stderr
    prog = [json.loads(x) for x in r.stdout.splitlines()]
    assert prog[0] == {"hecho": 1, "total": 5} and prog[-1]["fin"] and prog[-1]["rss_max_kb"] > 0
    out = json.load(open(tmp_path / "s.json"))
    assert 1 <= len(out["mazos"]) <= 2
    comprobar(out["mazos"], libre, cartas, "Modern")


def test_modern_sin_libres_no_revienta(tmp_path):
    ent, libre, cartas = preparar(tmp_path)
    d = json.load(open(ent)); d["libre"] = {n: 0 for n in d["libre"]}; json.dump(d, open(ent, "w"))
    r = correr(ent, tmp_path / "s.json", "--formato", "mod", "--combos", "WU", "--max-trabajos", "3")
    assert r.returncode == 0, r.stderr
    assert json.load(open(tmp_path / "s.json"))["mazos"] == []


def test_entrada_debe_coincidir(tmp_path):
    ent, *_ = preparar(tmp_path)
    import subprocess, sys
    from tests.motor_aux import GEN
    r = subprocess.run([sys.executable, "-B", "run.py", "--formato", "mod", "--entrada", str(ent), "--salida", "x"], cwd=GEN,
                       env={"PATH": "/usr/bin:/bin", "FORTUNA_ENTRADA": "/otra"}, capture_output=True, text=True)
    assert r.returncode != 0


def test_commander_libre_comandante_libre_y_bracket_2(tmp_path):
    ent, libre, cartas = preparar(tmp_path, construidos=["demo-com-01"])
    # el comandante de demo-com-01 queda con 0 libres: no puede salir de comandante
    r = correr(ent, tmp_path / "s.json", "--formato", "com", "--combos", "UR,RG", "--max-trabajos", "8")
    assert r.returncode == 0, r.stderr
    out = json.load(open(tmp_path / "s.json"))
    assert out["mazos"], "debería salir algún mazo"
    comprobar(out["mazos"], libre, cartas, "Commander")
    for m in out["mazos"]:
        assert libre[m["cmd"]] >= 1 and m["br"] == 2 and m["auto"] and m["gd"].startswith("Texto automático")
    assert len({m["cmd"] for m in out["mazos"]}) == len(out["mazos"])


@pytest.mark.lento
def test_commander_completo_diverso(tmp_path):
    ent, libre, cartas = preparar(tmp_path)
    r = correr(ent, tmp_path / "s.json", "--formato", "com", timeout=1800)
    assert r.returncode == 0, r.stderr
    ms = json.load(open(tmp_path / "s.json"))["mazos"]
    assert len(ms) == 10 and len({m["cmd"] for m in ms}) == 10
    assert max(Counter(m["c"] for m in ms).values()) <= 2 and all(m["br"] == 2 for m in ms)
    comprobar(ms, libre, cartas, "Commander")
