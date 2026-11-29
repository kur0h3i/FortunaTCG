"""P4, Pokémon: generador experimental puro con fichas de juguete (ningún dato real de nadie): 60 cartas legales, falta sin inventar,
un solo ACE SPEC, fichas antiguas avisadas, y la API (422 si Pokémon no está activo)."""
import pytest
from collections import Counter
from fastapi.testclient import TestClient
from fortuna import cli, db
from fortuna.juegos import pokemon as pk, pokemon_mazos as pkm
from fortuna.main import crear_app
from tests.test_api import post
from tests.test_huella import preparar
from tests.test_pokemon import ficha


def poke(nombre, fase="Basic", tipo="Fire", evo=None, **k): return dict(name=nombre, cat="Pokemon", fase=fase, tipos=[tipo], evo=evo, **k)
def entr(nombre, tt="Item"): return dict(name=nombre, cat="Trainer", tt=tt)


CAT = {"Charmander": poke("Charmander"), "Charmeleon": poke("Charmeleon", "Stage1", evo="Charmander"),
       "Charizard": poke("Charizard", "Stage2", evo="Charmeleon"), "Squirtle": poke("Squirtle", tipo="Water"),
       "Vulpix": poke("Vulpix"), "Ninetales": poke("Ninetales", "Stage1", evo="Nada"),   # falta su Básico: no entra
       "Prime Catcher": entr("Prime Catcher", "Ace Spec"), "Master Ball": entr("Master Ball", "Ace Spec")}
CAT |= {f"Objeto {i}": entr(f"Objeto {i}") for i in range(8)}
OWN = Counter({k: 4 for k in CAT} | {"Charmeleon": 3, "Charizard": 3, "Prime Catcher": 2, "Master Ball": 1})


def zonas(r):
    n = Counter()
    for x in r["lineas"]: n[x["zona"]] += x["n"]
    return n


def test_mazo_completo_legal_de_60():
    r = pkm.generar(OWN, CAT)
    assert r["completo"] and r["falta"] == [] and r["errores"] == [] and r["tipo"] == "Fire" and r["total"] == 60
    nombres = {x["nombre"]: x["n"] for x in r["lineas"]}
    assert (nombres["Charmander"], nombres["Charmeleon"], nombres["Charizard"], nombres["Vulpix"]) == (4, 3, 3, 4)
    assert "Squirtle" not in nombres and "Ninetales" not in nombres                     # otro tipo; línea incompleta
    assert zonas(r) == dict(pokemon=14, entrenador=33, energia=13) and nombres["Basic Fire Energy"] == 13
    assert pk.validar([dict(n=x["n"], nombre=x["nombre"], datos=CAT.get(x["nombre"], dict(cat="Energy", et="Normal"))) for x in r["lineas"]]) == dict(errores=[], avisos=[])
    assert pkm.generar(OWN, CAT) == r   # determinista


def test_un_solo_ace_spec():
    r = pkm.generar(OWN, CAT)
    ace = [x for x in r["lineas"] if CAT.get(x["nombre"], {}).get("tt") == "Ace Spec"]
    assert len(ace) == 1 and ace[0]["n"] == 1


def test_faltan_cartas_mazo_parcial_sin_inventar():
    r = pkm.generar(Counter({"Charmander": 2, "Objeto 0": 4, "Squirtle": 0}), CAT)
    assert not r["completo"] and r["total"] == 2 + 4 + pkm.ENERGIA_MAX
    assert r["falta"] == [f"34 Pokémon de tipo Fire o Entrenadores (las Energías Básicas se limitan a {pkm.ENERGIA_MAX})"]
    r = pkm.generar(Counter({"Objeto 0": 4, "Charmeleon": 4}), CAT)                      # sin su Básico no hay línea
    assert r["lineas"] == [] and r["tipo"] is None and r["falta"][0].startswith("un Pokémon Básico")


def test_fichas_antiguas_se_avisan_y_no_se_usan():
    viejo = dict(CAT, Charmeleon=dict(name="Charmeleon", cat="Pokemon", fase="Stage1", tipos=["Fire"]), Raro=dict(name="Raro"))
    r = pkm.generar(OWN | {"Raro": 1, "Sin ficha": 2}, viejo)
    assert r["avisos"][0] == "3 cartas con ficha antigua o sin ficha (vuelve a pedirlas a TCGdex): Charmeleon, Raro, Sin ficha"
    assert not {"Charmeleon", "Charizard", "Raro"} & {x["nombre"] for x in r["lineas"]}


def test_detalle_guarda_evolve_from():
    assert pk._detalle(ficha("sv01-005", "Charmeleon", stage="Stage1", evolveFrom="Charmander"), "en")["datos"]["evo"] == "Charmander"
    assert pk._detalle(ficha("sv01-004", "Charmander", stage="Basic"), "en")["datos"]["evo"] is None


@pytest.fixture
def cl(tmp_path, monkeypatch):
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,pokemon")
    preparar(tmp_path / "f.db")
    c = db.conectar(tmp_path / "f.db")
    ys = [dict(id=f"tt1-{i}", s="tt1", n=str(i), nombre=d["name"], datos=dict(d, img=None), clave=k) for i, (k, d) in enumerate(sorted(CAT.items()), 1)]
    with c:
        pk._guardar(c, ys)
        k = c.execute("INSERT INTO coleccion(nombre,origen,creado,juego) VALUES ('PK','propia',?,'pokemon')", (db.ahora(),)).lastrowid
        c.executemany("INSERT INTO copia VALUES (?,?,'normal','','',?,?,?)", [(k, "pk:" + y["id"], OWN[y["clave"]], db.ahora(), db.ahora()) for y in ys])
    c.close()
    with TestClient(crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t"), base_url="http://testserver") as t:
        t.tmp = tmp_path; yield t


def test_api_generar_y_422_si_inactivo(cl, monkeypatch):
    antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    j = {x["clave"]: x for x in cl.get("/api/juegos").json()["juegos"]}["pokemon"]
    assert (j["mazos"], j["precons"], j["generador"]) == (False, False, False)
    r = post(cl, "/api/pokemon/generar", {}).json()
    assert r["completo"] and r["total"] == 60 and r["tipo"] == "Fire"
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes                          # no guarda nada
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg")
    assert post(cl, "/api/pokemon/generar", {}).status_code == 422
