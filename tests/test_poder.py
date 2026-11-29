"""Poder y bracket sugerido (fortuna/poder.py), combos de Commander Spellbook (fortuna/combos.py) y su paso por la API."""
import gzip, io, json, sqlite3
import httpx
from fortuna import combos as cb, db, poder as pd
from tests.test_api import cl, post   # noqa: F401 (fixture)


def carta(n, ot="", tl="Instant", cmc=2, gc=False, pm="", er=5000): return dict(name=n, ot=ot, tl=tl, cmc=cmc, gc=gc, pm=pm, er=er)
def relleno(k): return [(1, carta(f"Relleno {i}", "Draw a card.")) for i in range(k)]
def gcs(k): return [(1, carta(f"GC {i}", gc=True)) for i in range(k)]


def test_bracket_por_game_changers():
    assert pd.analizar(relleno(5), "com", {})["bracket"] == 2
    for k in (1, 3):
        r = pd.analizar(relleno(5) + gcs(k), "com", {}); assert r["bracket"] == 3 and r["gc"] == [f"GC {i}" for i in range(k)]
        assert r["motivos"][0]["regla"] == f"Game Changers ({k})"
    assert pd.analizar(relleno(5) + gcs(4), "com", {})["bracket"] == 4


def test_mazo_vacio_y_formatos():
    r = pd.analizar([], "com", None)
    assert r["poder"] == 0 and r["bracket"] is None and r["etiqueta"] == "casual" and len(r["partes"]) == 7
    assert pd.analizar(relleno(5) + gcs(4), "mod", None)["bracket"] is None   # el bracket es de Commander


def test_tutores_ya_no_suben_el_bracket():   # regresión: desde el 21-10-2025 Wizards no limita los tutores
    tut = [(1, carta(f"Tutor {i}", "Search your library for a card, put it into your hand.", "Sorcery")) for i in range(8)]
    r = pd.analizar(tut, "com", {}); assert r["bracket"] == 2 and r["info"]["tutores"] == 8


def test_tierras_turnos_combos_y_avisos():
    assert pd.analizar([(1, carta("Armageddon", "Destroy all lands.", "Sorcery", 4))], "com", {})["bracket"] == 4
    xt = lambda k: [(1, carta(f"Turno {i}", "Take an extra turn after this one.", "Sorcery", 5)) for i in range(k)]
    assert [pd.analizar(xt(k), "com", {})["bracket"] for k in (1, 2, 3)] == [2, 3, 4]
    ix = {"A": [("B", "R", "1")], "B": [("A", "R", "1")], "C": [("D", "P", "2")], "D": [("C", "P", "2")]}
    par = lambda *ns: [(1, carta(n)) for n in ns]
    assert pd.analizar(par("A", "B"), "com", ix)["bracket"] == 4 and pd.analizar(par("C", "D"), "com", ix)["bracket"] == 3
    r = pd.analizar(par("A", "C"), "com", ix); assert r["bracket"] == 2 and r["combos"] == [] and r["con_combos"]
    r = pd.analizar(par("A"), "com", None, sin_datos=["X"])
    assert any("sin datos de combos" in a.lower() for a in r["avisos"]) and any("1 cartas sin datos" in a for a in r["avisos"])


def test_poder_sube_con_ramp_y_tiene_tope():
    base = relleno(10); ramp = [(1, carta(f"Ramp {i}", "Add {G}.", "Artifact", 2)) for i in range(10)]
    assert pd.analizar(base + ramp, "com", {})["poder"] > pd.analizar(base, "com", {})["poder"]
    r = pd.analizar([(1, carta(f"X {i}", "Add {C}{C}. Draw a card. Destroy target creature. Search your library for a card.", "Artifact", 0, True, "C", 1))
                     for i in range(40)], "com", {})
    assert r["poder"] == 100 and all(x["valor"] <= x["peso"] for x in r["partes"])


def gz(txt): return httpx.ByteStream(gzip.compress(txt.encode()))
def variantes(*vs): return json.dumps({"timestamp": "x", "variants": list(vs), "aliases": []})
def v(id_, *ns, tag="R", req=()): return {"id": id_, "status": "OK", "uses": [{"card": {"name": n}} for n in ns], "requires": list(req), "bracketTag": tag}


def test_combos_extraer_solo_2_cartas_sin_plantillas():
    txt = variantes(v("1", "Thassa's Oracle", "Demonic Consultation"), v("2", "A", "B", "C"), v("3", "A", "B", req=[{"template": 1}]),
                    v("4", "Dramatic Reversal", "Isochron Scepter", tag="P"), v("5", "A", "A"))
    assert cb.extraer(io.StringIO(txt)) == [["Demonic Consultation", "Thassa's Oracle", "R", "1"], ["Dramatic Reversal", "Isochron Scepter", "P", "4"]]
    grande = variantes(*[v(str(i), f"N{i}", f"M{i}") for i in range(5000)])   # más que un trozo de lectura
    assert len(cb.extraer(io.StringIO(grande))) == 5000


def test_descargar_guardar_y_sin_red(tmp_path):
    ruta = tmp_path / "combos.json"
    ok = httpx.MockTransport(lambda r: httpx.Response(200, stream=gz(variantes(v("1", "A", "B")))))
    assert cb.descargar(ruta, ok)["n"] == 1 and cb.indice(ruta) == {"A": [("B", "R", "1")], "B": [("A", "R", "1")]}
    def caido(r): raise httpx.ConnectError("proxy 403")
    try: cb.descargar(ruta, httpx.MockTransport(caido)); assert False
    except cb.CombosError as e: assert "salida a json.commanderspellbook.com" in str(e)
    assert cb.estado(ruta)["n"] == 1   # el anterior sigue
    c = sqlite3.connect(":memory:"); assert cb.ruta_de(c) is None and cb.indice(None) is None


def test_api_poder_del_plan_lista_y_combos(cl):
    d = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "Poder", "formato": "com"}).json()
    assert d["poder"]["poder"] == 0 and d["poder"]["bracket"] is None
    nombres = [r[0] for r in db.conectar(cl.tmp / "f.db").execute("SELECT DISTINCT json_extract(datos,'$.name') FROM carta_scryfall ORDER BY 1 LIMIT 6")]
    r = post(cl, f"/api/mazos/{d['id']}/cartas", {"cambios": [dict(zona="cmd" if i == 0 else "main", ref=n, copias=1) for i, n in enumerate(nombres)]})
    p = r.json()["poder"]; assert p["bracket"] == 2 and not p["con_combos"] and 0 < p["poder"] <= 100
    c = db.conectar(cl.tmp / "f.db")
    with c: c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.gc',json('true')) WHERE json_extract(datos,'$.name')=?", (nombres[1],))
    p = cl.get(f"/api/mazos/{d['id']}").json()["poder"]; assert p["bracket"] == 3 and p["gc"] == [nombres[1]]
    fila = next(m for m in cl.get("/api/mazos").json()["mazos"] if m["id"] == d["id"]); assert fila["poder"]["bracket"] == 3 and fila["bracket"] is None
    filas = {m["id"]: m for m in cl.get("/api/mazos").json()["mazos"]}   # todos los de Commander, no solo los planes; los demás no
    assert set(filas["demo-com-01"]["poder"]) == {"poder", "etiqueta", "bracket", "con_combos"} and "poder" not in filas["demo-mod-01"]
    assert "poder" in cl.get("/api/mazos/demo-com-01").json()   # también en los demás mazos de Magic
    # combos: sin red, 502 con mensaje claro; con el fichero, el combo sube el bracket
    assert cl.get("/api/combos").json() == {"combos": None}
    cl.app.state.transporte_combos = httpx.MockTransport(lambda r: httpx.Response(503))
    r = post(cl, "/api/combos/actualizar"); assert r.status_code == 502 and "503" in r.json()["error"]
    cl.app.state.transporte_combos = httpx.MockTransport(lambda r: httpx.Response(200, stream=gz(variantes(v("9", nombres[2], nombres[3])))))
    r = post(cl, "/api/combos/actualizar"); assert r.status_code == 200 and r.json()["combos"]["n"] == 1
    p = cl.get(f"/api/mazos/{d['id']}").json()["poder"]; assert p["bracket"] == 4 and p["con_combos"] and p["combos"][0]["id"] == "9"
