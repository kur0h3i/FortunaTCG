from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def pines(f):
    return {l.split("==")[0].lower().replace("_", "-"): l.strip() for l in (RAIZ / f).read_text().splitlines() if "==" in l}


def test_constraints_fija_todas_las_dependencias_y_el_dockerfile_las_usa():
    c = pines("constraints.txt")
    for n, l in pines("requirements.txt").items(): assert c.get(n) == l, n
    assert {"starlette", "h11", "httpcore", "anyio", "pydantic-core"} <= set(c)
    assert "-c constraints.txt" in (RAIZ / "Dockerfile").read_text()
