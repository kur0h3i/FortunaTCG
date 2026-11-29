"""Contrato con MTGJSON real: valida los ficheros de tests/fixtures/mtgjson/ con el esquema de fortuna.mtgjson. Se salta lo que no esté pegado."""
import json
from pathlib import Path
import pytest
from fortuna import mtgjson as mj

DIR = Path(__file__).parent / "fixtures" / "mtgjson"
NOMBRES = ["BuckleUp_NEC", "DraconicDissent_CLB", "GraveDanger_SCD", "RedWhite_FIN", "BlueBlack_FIN"]


@pytest.mark.parametrize("nombre", NOMBRES)
def test_el_esquema_acepta_el_mazo_real(nombre):
    f = DIR / f"{nombre}.json"
    if not f.exists(): pytest.skip(f"falta tests/fixtures/mtgjson/{nombre}.json (ver el README de esa carpeta)")
    d = json.loads(f.read_text(encoding="utf-8")); d = d["data"] if isinstance(d.get("data"), dict) else d
    p = mj.proyectar(mj.Mazo.model_validate(d), nombre)
    assert p["total"] >= 1 and p["cartas"] and all(c["uuid"] and c["nombre"] and c["n"] >= 1 for c in p["cartas"])
