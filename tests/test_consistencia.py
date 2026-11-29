"""Consistencia de maná, mano inicial, legalidad y precio (fortuna/consistencia.py) y su paso por la API."""
from math import comb
from fortuna import consistencia as cs, db
from tests.test_api import cl, post   # noqa: F401 (fixture)


def carta(n, mc="", tl="Instant", cmc=None, pm="", ot="", lg=None):
    return dict(name=n, mc=mc, tl=tl, cmc=cmc if cmc is not None else mc.count("{"), pm=pm, ot=ot, lg=lg or {"mod": "legal", "std": "legal"})


def test_mano_jugable_24_de_60_es_la_hipergeometrica():
    teorico = sum(comb(24, k) * comb(36, 7 - k) for k in range(2, 6)) / comb(60, 7)
    m = cs.p_mano(60, 24)
    assert abs(m["p_mano7"] - teorico) < 1e-12 and abs(teorico - 0.8439) < 0.001
    assert m["p_mano7"] < m["p_mulligan"] < 1 and m["p_tierra4"] < m["p_tierra3"]
    assert abs(m["p_tierra3"] - sum(comb(24, k) * comb(36, 9 - k) for k in range(3, 10)) / comb(60, 9)) < 1e-12


def test_fuentes_como_karsten_aprox():
    # la tabla de Karsten (60 cartas, 24 tierras) pide C:14, CC en T2: 20-21, 1CC: 18, 2CC: 16; sin mulligans salen ±2
    for k, t, ref in ((1, 1, 14), (2, 2, 20), (2, 3, 18), (2, 4, 16), (3, 3, 23)):
        assert ref - 2 <= cs.necesarias(60, 24, k, t) <= ref + 1, (k, t)
    assert cs.p_lanzar(60, 24, 17, 2, 4) >= 0.9 > cs.p_lanzar(60, 24, 13, 2, 4)   # 17 fuentes: un 2CC en T4 va bien
    assert cs.necesarias(60, 24, 3, 1) is None or cs.p_lanzar(60, 24, 24, 3, 3) == 1.0


def test_mano_fuentes_fetch_y_veredictos():
    info = {"Counterspell": carta("Counterspell", "{U}{U}"), "Bolt": carta("Bolt", "{R}"), "Relleno": carta("Relleno", "{2}"),
            "Polluted Delta": carta("Polluted Delta", tl="Land", ot="{T}, Pay 1 life, Sacrifice Polluted Delta: Search your library for an Island or Swamp card, put it onto the battlefield, then shuffle."),
            "Evolving Wilds": carta("Evolving Wilds", tl="Land", ot="{T}, Sacrifice this land: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle."),
            "Steam Vents": carta("Steam Vents", tl="Land — Island Mountain", pm="RU"), "Birds": carta("Birds", "{G}", "Creature", pm="BGRUW")}
    j = {"Island": 10, "Mountain": 4, "Polluted Delta": 4, "Evolving Wilds": 2, "Steam Vents": 4, "Counterspell": 4, "Bolt": 4, "Relleno": 28}
    r = cs.analizar(j, j, info, ["mod"])
    assert r["N"] == 60 and r["L"] == 24 and r["tipos"] == {"básica": 14, "fetch": 6, "bi": 4}
    u, rr = ({x["color"]: x for x in r["colores"]}[k] for k in "UR")
    assert u["fuentes"] == 20 and u["simbolos"] == 2 and u["turno"] == 2 and u["carta"] == "Counterspell" and u["veredicto"] == "bien"
    assert rr["fuentes"] == 10 and rr["veredicto"] == "flojo" and rr["necesarias"] == 15   # Evolving Wilds busca Island o Mountain
    assert r["legal"][0]["copias"] == [["Relleno", 28]] and not r["legal"][0]["legal"] and abs(r["mano"]["p_mano7"] - 0.8439) < 0.001
    j2 = dict(j, Birds=4, Relleno=24)   # 4 Birds = 2 fuentes más de cada color
    assert {x["color"]: x["fuentes"] for x in cs.analizar(j2, j2, info, ["mod"])["colores"]}["R"] == 12


def test_legalidad_copias_precio_y_sin_datos():
    info = {"Ban": carta("Ban", "{B}", lg={"mod": "banned"}), "Vieja": carta("Vieja", "{1}", lg={"mod": "not_legal"}),
            "Rats": carta("Rats", "{B}", ot="A deck can have any number of cards named Rats."), "Bolt": carta("Bolt", "{R}")}
    todas = {"Ban": 1, "Vieja": 1, "Rats": 20, "Bolt": 5, "Nadie": 1, "Swamp": 40}
    r = cs.analizar(todas, todas, info, ["mod", "com"], {"Bolt": 150, "Ban": 1000})
    m, c = r["legal"]
    assert not m["legal"] and m["prohibidas"] == ["Ban"] and m["no_legales"] == ["Vieja"] and m["sin_datos"] == ["Nadie"] and m["copias"] == [["Bolt", 5]]
    assert not c["tamano"] and c["copias"] == [["Bolt", 5]] and c["max_copias"] == 1   # en Commander: 1 de cada; Rats y básicas, libres
    assert r["precio"] == dict(total=5 * 150 + 1000, sin_precio=1 + 20 + 1) and r["sin_datos"] == ["Nadie"] and r["avisos"]
    x = cs.analizar({"Cmd X": 4}, {}, {"Cmd X": carta("Cmd X", "{X}{R}", cmc=1)}, [])["colores"][0]; assert x["turno"] == 2   # X cuenta 1
    assert cs.analizar({}, {}, {}, ["mod"])["mano"] is None and cs.precio({}, None) is None


def test_commander_no_roba_el_comandante():
    info = {"Cmd": carta("Cmd", "{U}{U}{2}", "Legendary Creature")}
    j = {"Cmd": 1, "Island": 37, "Wastes": 62}
    r = cs.analizar(j, j, info, ["com"], cmd={"Cmd"})
    assert r["N"] == 99 and r["L"] == 99 and r["colores"][0]["fuentes"] == 37 and r["legal"][0]["tamano"]


def test_api_ficha_trae_consistencia(cl):
    d = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "Cons", "formato": "mod"}).json()
    k = d["consistencia"]; assert k["N"] == 0 and k["mano"] is None and k["legal"][0]["f"] == "mod" and k["precio"]["moneda"] in ("EUR", "USD")
    nombres = [r[0] for r in db.conectar(cl.tmp / "f.db").execute("SELECT DISTINCT json_extract(datos,'$.name') FROM carta_scryfall ORDER BY 1 LIMIT 15")]
    r = post(cl, f"/api/mazos/{d['id']}/cartas", {"cambios": [dict(zona="main", ref=n, copias=4) for n in nombres] + [dict(zona="main", ref="Island", copias=20)]})
    assert r.status_code == 200
    k = cl.get(f"/api/mazos/{d['id']}").json()["consistencia"]
    assert k["N"] == 80 and k["L"] >= 20 and 0 < k["mano"]["p_mano7"] < 1 and k["legal"][0]["tamano"]
    assert "consistencia" in cl.get("/api/mazos/demo-mod-01").json() and cl.get("/api/mazos/demo-com-01").json()["consistencia"]["legal"][0]["f"] == "com"
