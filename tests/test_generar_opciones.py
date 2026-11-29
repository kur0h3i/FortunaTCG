"""Generar de Magic con todos los formatos y las «Opciones extra»: formato, colores, cartas obligatorias, presupuesto y lo que se
rechaza antes de lanzar (trabajos.comprobar). Con el generador de verdad sobre la colección de muestra, pocos trabajos cada vez."""
import json
from collections import Counter
import pytest
from fortuna import mazos as mz, trabajos as tr
from fortuna.mazos import validar_mazo, parse
from tests.motor_aux import preparar, correr
from tests.test_trabajos import ctx, estado  # noqa: F401  (fixture)


def generar(tmp_path, formato, opciones, *args, construidos=()):
    ent, libre, cartas = preparar(tmp_path, construidos)
    d = json.loads(ent.read_text()); d["opciones"] = opciones; ent.write_text(json.dumps(d))
    r = correr(ent, tmp_path / "s.json", "--formato", formato, *args)
    assert r.returncode == 0, r.stderr
    return json.loads((tmp_path / "s.json").read_text())["mazos"], libre, {c["name"]: c for c in cartas}


def jugadas(m):
    out = Counter()
    for s in parse(m["txt"]).values(): out.update(s)
    return out


def test_formato_y_colores_exactos_respetados(tmp_path):
    ms, libre, info = generar(tmp_path, "std", {"colores": "WU", "modo": "exacto"}, "--max-trabajos", "3")
    assert ms
    for m in ms:
        assert validar_mazo(m["t"], "Standard", m["txt"], info, libre)[0] == []   # 60, ≤4 copias, legal en Standard y libres
        assert m["c"] == "WU" and all(set(info[n]["ci"]) <= {"W", "U"} for n in jugadas(m) if n in info)


def test_colores_como_maximo(tmp_path):
    ms, libre, info = generar(tmp_path, "mod", {"colores": "RG", "modo": "maximo", "tema": "tokens"})
    assert ms and {m["c"] for m in ms} <= {"R", "G", "RG"} and all(m["th"] == "Fichas" for m in ms)


def test_carta_obligatoria_incluida(tmp_path):
    ent, libre, cartas = preparar(tmp_path)
    info = {c["name"]: c for c in cartas}
    pivote = sorted(n for n, c in info.items() if c["ci"] == "U" and "Creature" in c["tl"] and libre[n] >= 1 and c["lg"]["pio"] == "legal")[0]
    ms, libre, info = generar(tmp_path, "pio", {"obligatorias": [pivote]}, "--max-trabajos", "2")
    assert ms and all(pivote in jugadas(m) for m in ms)
    assert all(validar_mazo(m["t"], "Pioneer", m["txt"], info, libre)[0] == [] for m in ms)


def test_commander_con_el_comandante_elegido(tmp_path):
    ms, libre, info = generar(tmp_path, "com", {"obligatorias": ["Rinoa Heartilly"]}, "--max-trabajos", "2")
    assert ms and all(m["cmd"] == "Rinoa Heartilly" and "Commander\n1 Rinoa Heartilly" in m["txt"] for m in ms)
    assert all(validar_mazo(m["t"], "Commander", m["txt"], info, libre)[0] == [] for m in ms)
    assert len({m["th"] for m in ms}) == len(ms)   # un solo comandante: varios temas, sin repetir mazo


def test_oathbreaker_planeswalker_y_hechizo_distintivo(tmp_path):
    ms, libre, info = generar(tmp_path, "oat", {"obligatorias": ["Kaito Shizuki"]}, "--max-trabajos", "1")
    assert ms
    for m in ms:
        mando = parse(m["txt"])["Commander"]
        assert "Kaito Shizuki" in mando and len(mando) == 2 and m["firma"] in mando and {"Instant", "Sorcery"} & set(info[m["firma"]]["tl"].split())
        assert validar_mazo(m["t"], "Oathbreaker", m["txt"], info, libre)[0] == []


def test_brawl_60_singleton(tmp_path):
    ms, libre, info = generar(tmp_path, "bra", {"colores": "R", "modo": "exacto", "tema": "equip"}, "--max-trabajos", "2")
    assert ms and all(sum(jugadas(m).values()) == 60 and m["c"] == "R" for m in ms)
    assert all(validar_mazo(m["t"], "Brawl", m["txt"], info, libre)[0] == [] for m in ms)


def test_sin_tener_con_presupuesto_cero_solo_usa_lo_tuyo(tmp_path):
    ms, libre, info = generar(tmp_path, "mod", {"colores": "WU", "modo": "exacto", "tema": "control", "sin_tener": True, "presupuesto": 0})
    assert ms and all(q <= libre[n] for m in ms for n, q in jugadas(m).items() if n not in mz.BAS)


# ---------- comprobar: lo que se rechaza antes de lanzar ----------
def _entrada(**o):
    carta = lambda n, ci, tl="Creature", lg="legal": dict(name=n, ci=ci, tl=tl, ot="", lg={"mod": lg, "com": lg, "std": lg})
    return {"cartas": [carta("Azul", "U"), carta("Roja", "R"), carta("Prohibida", "B", lg="banned"), carta("Vieja", "G", lg="not_legal"),
                       carta("Jefa", "U", "Legendary Creature")], "libre": {"Azul": 1, "Roja": 1, "Prohibida": 1, "Vieja": 1, "Jefa": 1, "Usada": 0},
            "opciones": o}


@pytest.mark.parametrize("formato,o,frase", [
    ("mod", dict(obligatorias=["Prohibida"]), "está prohibida en Modern"),
    ("mod", dict(obligatorias=["Vieja"]), "no es legal en Modern"),
    ("mod", dict(obligatorias=["Inventada"]), "Incluir cartas que no tengo"),
    ("mod", dict(obligatorias=["Roja"], colores="WU", modo="maximo"), "no entra en los colores elegidos"),
    ("com", dict(obligatorias=["Jefa", "Roja"]), "fuera de la identidad de color de «Jefa»"),
    ("com", dict(obligatorias=["Jefa"], colores="UR", modo="exacto"), "los de «Jefa»"),
    ("mod", dict(tema="nada"), "ese tema no existe"),
    ("std", dict(obligatorias=["Azul"]), None),
])
def test_comprobar(formato, o, frase):
    if frase is None: return tr.comprobar(formato, _entrada(**o))
    with pytest.raises(ValueError, match=frase): tr.comprobar(formato, _entrada(**o))


def test_comprobar_sin_copias_libres():
    e = _entrada(obligatorias=["Azul"]); e["libre"]["Azul"] = 0
    with pytest.raises(ValueError, match="Contar también las cartas de mazos construidos"): tr.comprobar("mod", e)
    e["opciones"]["sin_tener"] = True; tr.comprobar("mod", e)


def test_formato_sin_columna_va_a_otro_con_formato_real(ctx):  # noqa: F811
    c, gestor, llamadas, _ = ctx
    g = gestor(); t, _ = g.lanzar(c, "pio", {"colores": "W", "modo": "maximo"}); g.esperar(t["id"])
    assert llamadas[-1][0] == "pio" and estado(c, t["id"])["estado"] == "hecho"
    f = c.execute("SELECT formato, registro FROM mazo WHERE trabajo_id=?", (t["id"],)).fetchone()
    reg = json.loads(f["registro"])
    assert f["formato"] == "otro" and reg["formato_real"] == "pio" and reg["opciones"] == {"colores": "W", "modo": "maximo"}
    c.execute("UPDATE mazo SET construido=1 WHERE id='demo-mod-01'"); c.commit()
    todas, libres = tr.construir_entrada(c, {"todas": True}), tr.construir_entrada(c)["libre"]
    assert todas["opciones"] == {"todas": True} and "opciones" not in tr.construir_entrada(c)
    assert all(todas["libre"][n] >= q for n, q in libres.items()) and sum(todas["libre"].values()) > sum(libres.values())


def test_api_422_con_la_frase(tmp_path):
    from fastapi.testclient import TestClient
    from fortuna.main import crear_app
    app = crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t")
    with TestClient(app) as cl:
        r = cl.post("/api/trabajos", json={"formato": "leg", "obligatorias": ["Carta Que No Existe"]})
        assert r.status_code == 422 and "Incluir cartas que no tengo" in r.json()["error"]
        assert cl.post("/api/trabajos", json={"formato": "xyz"}).status_code == 422
        assert "temas" in next(j for j in cl.get("/api/juegos").json()["juegos"] if j["clave"] == "mtg")
