"""Generar con los datos del meta (fortuna/meta.py) con un meta falso (tests/meta_falso.py): «Basado en un arquetipo del meta», la presencia
de cartas en el generador normal, el tier objetivo y fuera los Tier 6. Generador de verdad sobre la colección de muestra."""
import json
from collections import Counter
import pytest
from fortuna import db, inventario as inv, mazos as mz, meta as mt, trabajos as tr
from fortuna.mazos import parse, validar_mazo
from tests import meta_falso as mf
from tests.motor_aux import correr
from tests.test_api import cl, post, sincronizado   # noqa: F401 (fixture)
from tests.test_inventario import junto


@pytest.fixture
def base(tmp_path):
    c = db.conectar(tmp_path / "f.db"); mz.importar_demo(c); inv.aplicar_csv(c, inv.parse_csv(junto()))
    return c, tmp_path


def generar(c, tmp_path, opciones, formato="mod", *args):
    e = tr.construir_entrada(c, opciones, formato); tr.comprobar(formato, e)
    (tmp_path / "e.json").write_text(json.dumps(e))
    r = correr(tmp_path / "e.json", tmp_path / "s.json", "--formato", formato, *args)
    assert r.returncode == 0, r.stderr
    return json.loads((tmp_path / "s.json").read_text())["mazos"], e


def jugadas(m):
    out = Counter()
    for s in parse(m["txt"]).values(): out.update(s)
    return out


def centroide(tmp_path, nombre):
    return next(a["centroide"] for a in json.loads((tmp_path / "meta_mod.json").read_text())["arquetipos"] if a["nombre"] == nombre)


def test_sin_meta_la_entrada_no_cambia(base):
    c, tmp = base
    assert "meta" not in tr.construir_entrada(c, None, "mod") and tr.construir_entrada(c, None, "mod") == tr.construir_entrada(c)
    mf.con_meta(tmp)
    e = tr.construir_entrada(c, None, "mod")
    assert e["meta"]["presencia"] and set(e["meta"]["presencia"]) <= {x["name"] for x in e["cartas"]} and "arquetipos" not in e["meta"]
    assert "meta" not in tr.construir_entrada(c, None, "com") and "meta" not in tr.construir_entrada(c, None, "his")   # sin meta en ese formato


def test_arquetipo_que_tienes_sale_casi_igual(base):
    c, tmp = base; mf.con_meta(tmp)
    ms, e = generar(c, tmp, {"arquetipo": "Rakdos Control"})
    assert len(ms) == 1 and ms[0]["t"] == "Rakdos Control: tu versión" and ms[0]["th"] == "Arquetipo del meta"
    m = ms[0]; info = {x["name"]: x for x in e["cartas"]}
    assert validar_mazo(m["t"], "Modern", m["txt"], info, Counter(e["libre"]))[0] == []
    cen = centroide(tmp, "Rakdos Control"); nb = {n: q for n, q in jugadas(m).items() if n not in mt.BASICAS}
    assert mt.jaccard(nb, cen) > .9 and m["arq"]["sustituidas"] == [] and m["arq"]["tier"] == 1


def test_arquetipo_sin_las_cartas_sustituye_por_rol_y_colores(base):
    c, tmp = base; mf.con_meta(tmp)
    ms, e = generar(c, tmp, {"arquetipo": "Burn"})
    m = ms[0]; info = {x["name"]: x for x in e["cartas"]}; a = m["arq"]
    assert validar_mazo(m["t"], "Modern", m["txt"], info, Counter(e["libre"]))[0] == []   # 60, legal, copias y solo cartas libres
    assert a["sustituidas"] and "Goblin Guide" in a["sin_datos"]   # Fortuna no tiene sus datos: va a «Te falta»
    assert all(set(info[n]["ci"]) <= {"R"} for n in jugadas(m) if n in info)   # dentro de los colores del arquetipo
    assert m["c"] == "R"


def test_arquetipo_con_presupuesto_cero_solo_lo_tuyo(base):
    c, tmp = base; mf.con_meta(tmp)
    ms, e = generar(c, tmp, {"arquetipo": "Burn", "sin_tener": True, "presupuesto": 0})
    assert ms and all(q <= e["libre"].get(n, 0) for n, q in jugadas(ms[0]).items() if n not in mz.BAS)


def test_gestor_parecido_te_falta_y_tier(base):
    c, tmp = base; mf.con_meta(tmp)
    c.execute("UPDATE mazo SET construido=1 WHERE id='demo-mod-01'"); c.commit()   # sus cartas ya no están libres: algo falta
    g = tr.Gestor(tmp / "f.db", tmp / "t"); t, _ = g.lanzar(c, "mod", {"arquetipo": "Rakdos Control"}); g.esperar(t["id"], 120)
    assert dict(c.execute("SELECT estado FROM trabajo WHERE id=?", (t["id"],)).fetchone())["estado"] == "hecho"
    reg = json.loads(c.execute("SELECT registro FROM mazo WHERE trabajo_id=?", (t["id"],)).fetchone()[0])
    a = reg["arq"]; quiere = tr._redondeo(centroide(tmp, "Rakdos Control")); libre = tr.libres(c)
    assert 0 < a["parecido"] <= 1 and a["moneda"] and a["faltan"]
    assert {x["nombre"]: x["copias"] for x in a["faltan"]} == {n: k - libre.get(n, 0) for n, k in quiere.items() if k > libre.get(n, 0)}
    assert a["total"] == sum(x["copias"] * x["precio"] for x in a["faltan"] if x["precio"] is not None)


def _rec(txt, **k): return dict(t="X", txt=txt, q=50, **k)


def test_por_tier_quita_t6_y_respeta_el_objetivo(base):
    c, tmp = base; mf.con_meta(tmp)
    dk = json.loads(c.execute("SELECT registro FROM mazo WHERE id='demo-mod-01'").fetchone()[0])
    info = {x["name"]: x for x in tr.construir_entrada(c)["cartas"]}
    hechizos = [n for n, x in info.items() if "Land" not in x["tl"] and x["lg"].get("mod") == "legal"][:15]
    sin_tierras = "Deck\n" + "\n".join(f"4 {n}" for n in hechizos)   # 60 cartas sin tierras: no funciona → Tier 6
    g = tr.Gestor(tmp / "f.db", tmp / "t"); e = tr.construir_entrada(c, {"tier": 2}, "mod")
    recs, notas = g._por_tier(c, "mod", [_rec(sin_tierras), _rec(dk["txt"])], info, tr.construir_entrada(c, None, "mod"))
    assert [r["txt"] for r in recs] == [dk["txt"]] and "1 descartados por Tier 6" in notas[0]
    recs, notas = g._por_tier(c, "mod", [_rec(dk["txt"])], info, dict(e, opciones={"tier": 2}))
    assert recs and not notas   # demo-mod-01 es la lista de «Rakdos Control» (T1; T2 por su maná)
    otro = sin_tierras.replace(f"4 {hechizos[0]}", "24 Swamp")
    recs, notas = g._por_tier(c, "mod", [_rec(otro)], info, dict(e, opciones={"tier": 1}))
    assert recs and "Ninguna propuesta llega a Tier 1" in notas[0]   # ninguna llega: se quedan, con la nota
    assert g._por_tier(c, "com", [_rec(sin_tierras)], info, e) == ([_rec(sin_tierras)], [])   # Commander: sin tier


def test_tier_objetivo_anade_las_listas_de_los_arquetipos(base):
    c, tmp = base; mf.con_meta(tmp)
    ms, e = generar(c, tmp, {"tier": 3, "colores": "UB", "modo": "exacto"}, "mod", "--max-trabajos", "2")
    assert {a["nombre"] for a in e["meta"]["arquetipos"]} == {"Rakdos Control", "Burn"}
    assert [m["arq"]["nombre"] for m in ms if m.get("arq")] == ["Rakdos Control"]   # Burn (rojo) no cabe en «exactamente azul y negro» (los colores reales de demo-mod-01; el nombre sale de las reglas de juguete)


@pytest.mark.parametrize("formato,o,meta,frase", [
    ("mod", dict(arquetipo="Burn"), False, "actualiza el meta en Inventario"),
    ("mod", dict(tier=3), False, "Tier 3 o mejor necesita los datos del meta"),
    ("mod", dict(arquetipo="Inventado"), True, "ya no está entre los arquetipos"),
    ("mod", dict(arquetipo="Burn", tema="tokens"), True, "quita las cartas obligatorias, los colores y el tema"),
    ("com", dict(tier=4), True, "60 cartas sin comandante"),
    ("his", dict(arquetipo="Burn"), True, "no tiene datos del meta de Historic"),
    ("mod", dict(tier=4), False, None),
    ("mod", dict(arquetipo="Burn"), True, None),
])
def test_comprobar_meta(base, formato, o, meta, frase):
    c, tmp = base
    if meta: mf.con_meta(tmp)
    e = tr.construir_entrada(c, o, formato)
    if frase is None: return tr.comprobar(formato, e)
    with pytest.raises(ValueError, match=frase): tr.comprobar(formato, e)


def test_api_arquetipos_y_lanzar(cl):   # noqa: F811
    sincronizado(cl)
    assert cl.get("/api/generar/arquetipos?formato=mod").json() == dict(meta_existe=True, con_meta=False, arquetipos=[])
    assert cl.get("/api/generar/arquetipos?formato=com").json()["meta_existe"] is False
    r = post(cl, "/api/trabajos", {"formato": "mod", "arquetipo": "Burn"}); assert r.status_code == 422 and "actualiza el meta" in r.json()["error"]
    mf.con_meta(cl.tmp)
    d = cl.get("/api/generar/arquetipos?formato=mod").json()
    a = {x["nombre"]: x for x in d["arquetipos"]}
    assert d["con_meta"] and [x["nombre"] for x in d["arquetipos"]] == ["Rakdos Control", "Burn"]   # mejor tier primero
    assert a["Rakdos Control"]["tienes"] == a["Rakdos Control"]["total"] > 30 and a["Burn"]["tienes"] < 5 and {"carta", "img", "cuota", "wr", "tier"} <= set(a["Burn"])
    pedidas = []; cl.app.state.scryfall.coleccion = lambda ids: (pedidas.extend(ids), ([], []))[1]
    assert post(cl, "/api/trabajos", {"formato": "mod", "arquetipo": "Burn", "tier": 9}).status_code == 422
    r = post(cl, "/api/trabajos", {"formato": "mod", "arquetipo": "Burn"}); assert r.status_code == 202, r.text
    assert {"name": "Goblin Guide"} in pedidas   # los datos de las cartas del arquetipo que Fortuna no conoce, a Scryfall
    cl.app.state.gestor.esperar(r.json()["trabajo"]["id"], 120)
    m = next(x for x in cl.get("/api/mazos").json()["mazos"] if x["id"] in r.json()["mazos"] or x.get("arq"))
    assert m["arq"]["nombre"] == "Burn" and "parecido" in m["arq"] and m["tier"]["tier"] < 6 and "mano" in m["tier"]
