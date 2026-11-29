"""Meta de los formatos de 60 cartas y tier estimado (fortuna/meta.py), con arquetipos y mazos sintéticos y un GitHub de juguete."""
import json
from datetime import date
import httpx, pytest
from fortuna import meta as mt
from tests import meta_falso as mf
from tests.test_poder import post, cl  # noqa: F401

M, S = {"A", "B", "C"}, {"X"}


@pytest.mark.parametrize("tipo,cartas,esperado", [
    ("InMainboard", ["A", "B"], True), ("InMainboard", ["A", "X"], False), ("InSideboard", ["X"], True), ("InMainOrSideboard", ["A", "X"], True),
    ("OneOrMoreInMainboard", ["Z", "C"], True), ("OneorMoreInMainboard", ["Z"], False), ("TwoOrMoreInMainboard", ["A", "Z", "B"], True),
    ("TwoOrMoreInMainboard", ["A", "X"], False), ("OneOrMoreInMainOrSideboard", ["X"], True), ("TwoOrMoreInMainOrSideboard", ["A", "X"], True),
    ("DoesNotContain", ["X"], False), ("DoesNotContain", ["Z"], True), ("DoesNotContainMainboard", ["X"], True), ("DoesNotContainSideboard", ["X"], False)])
def test_cumple_los_tipos_de_condicion(tipo, cartas, esperado):
    assert mt.cumple({"Type": tipo, "Cards": cartas}, M, S) is esperado


def test_tipo_desconocido_falla_y_la_regla_se_ignora():
    with pytest.raises(ValueError): mt.cumple({"Type": "ThreeOrMoreInMainboard", "Cards": []}, M, S)
    ok, malas = mt.validas([mf.regla("Bien", ["A"]), mf.regla("Rara", ["A"], "ThreeOrMoreInMainboard")])
    assert [r["Name"] for r in ok] == ["Bien"] and malas == ["Rara"]


def test_etiqueta_regla_variante_conflicto_fallback_y_color():
    mapa = {"Bolt": ("R", False), "Helix": ("WR", False), "Mountain": ("R", True)}
    energy = dict(mf.regla("Energy", ["Guide"], color=True), Variants=[dict(mf.regla("Dos Energy", ["Guide2"]))])
    reglas = [energy, mf.regla("Burn", ["Bolt", "Helix"])]
    fb = [{"Name": "Aggro", "IncludeColorInName": True, "CommonCards": ["Bolt", "Swiftspear", "Guide", "Chick"] + ["x%d" % i for i in range(6)]}]
    assert mt.etiqueta({"Guide": 4, "Helix": 2, "Mountain": 10}, {}, reglas, fb, mapa) == ("Boros Energy", "regla")
    assert mt.etiqueta({"Guide": 4, "Guide2": 1}, {}, reglas, fb, mapa) == ("Dos Energy", "regla")
    assert mt.etiqueta({"Guide": 4, "Bolt": 4, "Helix": 4}, {}, reglas, fb, mapa) == (None, "conflicto")
    assert mt.etiqueta({"Bolt": 4, "Mountain": 20}, {}, reglas, fb, mapa) == ("Mono Red Aggro", "fallback")   # 1 de 10 comunes: justo el 10 %
    assert mt.etiqueta({"Otra": 4}, {}, reglas, fb, mapa) == (None, "sin")
    assert mt.colores({"Mountain": 10}, mapa) == "R" and mt._nombre({"Name": "DomainZoo"}, "") == "Domain Zoo"


def test_jaccard_ponderado():
    assert mt.jaccard({"a": 4}, {"a": 2, "b": 2}) == pytest.approx(2 / 6)
    assert mt.jaccard({}, {}) == 0 and mt.jaccard({"a": 4}, {"a": 4}) == 1


def _resumen():
    a = {"Guide": 4, "Bolt": 4, "Helix": 4, "Mountain": 40, "Raro": 1}
    b = {"Thing": 4, "Bolt": 2, "Island": 30, "Otra": 4, "Mas": 4, "Y": 4}
    mazos = [("p%d" % i, dict(a, Raro=i % 2), 6, 2) for i in range(10)] + [("q%d" % i, b, 2, 6) for i in range(5)]
    t = mf.torneo("2026-11-20", "T", mazos)
    mazos2 = [("s%d" % i, {"Solo": 4, "Island": 36}, 0, 0) for i in range(2)] + [("p0", dict(a, Raro=0), 0, 0)]   # Solo: 2 listas, bajo MIN_MAZOS; p0 repite
    reglas = [mf.regla("Energy", ["Guide"]), mf.regla("Thing", ["Thing"]), mf.regla("Solo", ["Solo"])]
    return mt.resumir([("MTGmelee", t), ("MTGO", mf.torneo("2026-11-21", "U", mazos2, standings=False))], reglas, [], {}, "mod", date(2026, 9, 29), date(2026, 11, 28))


def test_resumir_cuota_repetidas_winrate_centroide_y_presencia():
    r = _resumen(); a = {x["nombre"]: x for x in r["arquetipos"]}
    assert r["n_mazos"] == 18 and r["repetidas"] == 1 and r["n_unicos"] == 17 and set(a) == {"Energy", "Thing"}
    assert a["Energy"]["unicos"] == 10 and a["Energy"]["cuota"] == round(10 / 17, 4) and (a["Energy"]["wins"], a["Energy"]["losses"]) == (60, 20)
    assert a["Energy"]["centroide"]["Raro"] == pytest.approx(5 / 11, abs=.01) and "Mountain" not in a["Energy"]["centroide"]
    pres = {c: (p, q) for c, p, q in r["cartas"]}
    assert pres["Bolt"] == (round(15 / 17, 4), pytest.approx((40 + 10) / 15, abs=.01)) and "Island" not in pres
    assert r["fecha_datos"] == "2026-11-21" and r["fuentes"] == {"MTGmelee": 15, "MTGO": 3} and r["wr_medio"] == round(70 / 120, 4)
    assert r["ref"]["p90"] >= r["ref"]["p50"] > 0 and len(json.dumps(r)) < 300_000


def test_tier_del_arquetipo():
    base = dict(fallback=False, draws=0)
    assert mt.tier_arquetipo(dict(base, cuota=.06, wins=150, losses=100), .5) == 1
    assert mt.tier_arquetipo(dict(base, cuota=.06, wins=150, losses=100), .6) == 2      # winrate bajo la media + 2: no llega a T1
    assert mt.tier_arquetipo(dict(base, cuota=.06, wins=15, losses=10), .5) == 2        # sin partidas suficientes: winrate sin dato
    assert mt.tier_arquetipo(dict(base, cuota=.01, wins=150, losses=100), .5) == 2      # cuota pequeña pero winrate alto
    assert mt.tier_arquetipo(dict(base, cuota=.01, wins=100, losses=100), .5) == 3
    assert mt.tier_arquetipo(dict(base, cuota=.2, wins=200, losses=10, fallback=True), .5) == 3


def cons(veredictos=("bien",), mano=.85, legal=True, N=60):
    return dict(N=N, colores=[dict(nombre="rojo", veredicto=v, p={"bien": .95, "justo": .85, "flojo": .7}[v]) for v in veredictos], mano=dict(p_mano7=mano),
                legal=[dict(nombre="Modern", tamano=N >= 60, minimo=60, prohibidas=[] if legal else ["Mox"], no_legales=[], copias=[])])


def test_tier_intrinseco_sin_meta():
    r = mt.tier(cons(), 50); assert r["tier"] == 4 and any("requieren datos del meta" in p for p in r["pasos"])
    assert mt.tier(cons(("justo",)), 50)["tier"] == 5 and mt.tier(cons(), 20)["tier"] == 5 and mt.tier(cons(mano=.7), 50)["tier"] == 5
    assert mt.tier(cons(N=40), 50)["tier"] == 6 and mt.tier(cons(legal=False), 50)["tier"] == 6 and mt.tier(cons(mano=.3), 50)["tier"] == 6


def test_tier_con_meta_arquetipo_penalizacion_e_indice():
    a = dict(nombre="Boros Energy", sim=.78, tier=1)
    r = mt.tier(cons(), 50, a, 90, True); assert r["tier"] == 1 and r["via"] == "arquetipo" and "Se parece 78 % a Boros Energy (T1)" in r["pasos"][1]
    r = mt.tier(cons(("flojo",)), 50, a, 90, True); assert r["tier"] == 2 and "baja un escalón" in r["pasos"][-1]
    assert mt.tier(cons(), 50, dict(a, sim=.5), 70, True)["tier"] == 3            # sin arquetipo claro, índice alto: como mucho T3
    assert mt.tier(cons(), 50, dict(a, sim=.5), 45, True)["tier"] == 4
    assert mt.tier(cons(("justo",)), 20, dict(a, sim=.5), 45, True)["tier"] == 4   # el índice mejora a un T5 hasta T4
    assert mt.tier(cons(), 50, dict(a, sim=.5), 5, True)["tier"] == 4              # brew casero: su constitución
    assert mt.tier(cons(legal=False), 50, a, 90, True)["tier"] == 6                # ilegal: nunca tier de meta


def test_parecido_e_indice():
    r = _resumen(); main = {"Guide": 4, "Bolt": 4, "Helix": 2, "Mountain": 20, "Nueva": 2}
    p = mt.parecido(main, r)
    assert p[0]["nombre"] == "Energy" and 0.6 < p[0]["sim"] < 1 and p[0]["tier"] == 2 and p[0]["wr"] is None   # 80 partidas < MIN_PARTIDAS: sin winrate no hay T1
    assert ["Helix", 2.0] in p[0]["faltan"] and ["Nueva", 2.0] in p[0]["sobran"]
    ix = mt.indice(main, r); c = {x["nombre"]: x for x in ix["cartas"]}
    assert 0 < ix["indice"] <= 100 and c["Nueva"]["presencia"] == 0 and c["Nueva"]["efecto"] == "baja" and c["Bolt"]["efecto"] == "sube"
    assert [x["nombre"] for x in ix["cartas"]][0] == "Bolt" and mt.indice({"Nada": 4}, r)["indice"] == 0


def test_descargar_filtra_guarda_y_conserva_si_falla(tmp_path):
    listas, reglas = mf.meta_e2e(date(2026, 11, 28))
    listas["Tournaments/MTGmelee/2026/11/20/premodern-open-2026-11-20.json"] = mf.torneo("2026-11-20", "Premodern", [("x", {"Z": 60}, 1, 0)], "Premodern")
    listas["Tournaments/MTGmelee/2026/11/21/modern-pero-no-2026-11-21.json"] = mf.torneo("2026-11-21", "Otro", [("x", {"Z": 60}, 1, 0)], "Legacy")
    listas["Tournaments/MTGmelee/2026/11/22/modern-roto-2026-11-22.json"] = "{roto"
    reglas["Formats/Modern/Archetypes/Coma.json"] = '{"Name": "Coma", "IncludeColorInName": false, "Conditions": [{"Type": "InMainboard", "Cards": ["Q",]},],}'
    ruta = tmp_path / "meta_mod.json"
    r = mt.descargar("mod", ruta, mf.transporte(listas, reglas), hoy=date(2026, 11, 28), usar_git=False)
    assert [a["nombre"] for a in r["arquetipos"]] == ["Burn", "Rakdos Control"] and r["n_mazos"] == 84 and r["fecha_datos"] == "2026-11-25"
    d = json.loads(ruta.read_text()); assert d["ficheros"] == dict(candidatos=8, leidos=6) and "Coma" not in d["reglas_ignoradas"]
    # la API de GitHub bloqueada y sin git: mensaje legible y el fichero anterior sigue
    with pytest.raises(mt.MetaError, match="no tiene git.*api.github.com y raw.githubusercontent.com"):
        mt.descargar("mod", ruta, mf.transporte(listas, reglas, api=False), hoy=date(2026, 11, 28), usar_git=False)
    def caido(req): raise httpx.ConnectError("proxy")
    with pytest.raises(mt.MetaError): mt.descargar("mod", ruta, httpx.MockTransport(caido), hoy=date(2026, 11, 28), usar_git=False)
    assert mt.estado(ruta)["n_mazos"] == 84 and mt.estado(None) is None
    with pytest.raises(mt.MetaError, match="no hay listas de Standard"): mt.descargar("std", ruta, mf.transporte(listas, reglas), hoy=date(2026, 11, 28), usar_git=False)


def test_api_meta_tier_ficha_lista_y_pagina(cl):
    assert cl.get("/api/meta").json()["meta"]["mod"] is None
    t = cl.get("/api/mazos/demo-mod-01").json()["tier"]
    assert t["tier"] in (4, 5, 6) and not t["con_meta"] and t["meta_existe"] and t["parecido"] == [] and any("Actualizar meta" in p for p in t["pasos"])
    assert cl.get("/api/mazos/demo-com-01").json()["tier"] is None and cl.get("/api/mazos/demo-com-01/tier").status_code == 404
    fila = {m["id"]: m for m in cl.get("/api/mazos").json()["mazos"]}
    assert set(fila["demo-mod-01"]["tier"]) == {"tier", "poder", "con_meta"} and "tier" not in fila["demo-com-01"]
    cl.app.state.meta_git = False
    cl.app.state.transporte_meta = httpx.MockTransport(lambda r: httpx.Response(403))
    r = post(cl, "/api/meta/actualizar", {"formato": "mod"}); assert r.status_code == 502 and "no tiene git" in r.json()["error"]
    assert post(cl, "/api/meta/actualizar", {"formato": "com"}).status_code == 422
    cl.app.state.transporte_meta = mf.transporte(*mf.meta_e2e())
    r = post(cl, "/api/meta/actualizar", {"formato": "mod"}); assert r.status_code == 200 and r.json()["meta"]["arquetipos"][0]["nombre"] == "Burn"
    d = cl.get("/api/mazos/demo-mod-01/tier").json()["tier"]
    assert d["con_meta"] and d["parecido"][0]["nombre"] == "Rakdos Control" and d["parecido"][0]["sim"] > .9 and d["indice"] > 60
    assert d["tier"] <= 2 and d["via"] == "arquetipo" and d["cartas"] and {"nombre", "presencia", "copias_meta", "efecto", "img"} <= set(d["cartas"][0])
    assert next(m for m in cl.get("/api/mazos").json()["mazos"] if m["id"] == "demo-mod-01")["tier"]["con_meta"]
