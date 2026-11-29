"""«Elegir portada»: la carta que sale de miniatura en Mis mazos se guarda en registro['portada'] (sin cambiar el esquema), solo si es del
mazo, sobrevive a editar el plan mientras la carta siga y no cambia la huella."""
import json
from fortuna import cli, db
from tests.test_api import cl as cl_mtg, post   # noqa: F401 (fixture)
from tests.test_riftbound_mazos import cl as cl_rb, LEY, UNIDADES   # noqa: F401 (fixture)

cl = cl_mtg
U = "https://cards.scryfall.io/normal/front/a/b/portada.jpg"


def lista(cl, juego="mtg"): return {m["id"]: m for m in cl.get("/api/mazos", params={"juego": juego}).json()["mazos"]}


def test_magic_portada_valida_guarda_y_restablece(cl):
    antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    i = "demo-com-01"; f = cl.get(f"/api/mazos/{i}").json()
    otra = next(n for n in f["lineas"] if n != f["cmd"])
    c = db.conectar(cl.tmp / "f.db")
    with c: c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.img',?) WHERE json_extract(datos,'$.name')=?", (U, otra))
    c.close()
    por_defecto = lista(cl)[i]["img"]
    assert post(cl, f"/api/mazos/{i}/portada", {"ref": "Carta Que No Está"}).status_code == 404
    assert post(cl, "/api/mazos/nada/portada", {"ref": otra}).status_code == 404
    assert post(cl, f"/api/mazos/{i}/portada", {"ref": ""}).status_code == 422
    r = post(cl, f"/api/mazos/{i}/portada", {"ref": otra}); assert r.status_code == 200, r.text
    assert r.json()["portada"] == otra and lista(cl)[i]["img"] == U and lista(cl)[i]["portada"] == otra
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes   # registro no entra en la huella
    r = post(cl, f"/api/mazos/{i}/portada", {"ref": None}); assert r.status_code == 200
    assert r.json()["portada"] is None and lista(cl)[i]["img"] == por_defecto


def test_plan_conserva_la_portada_mientras_la_carta_siga(cl):
    i = post(cl, "/api/mazos/nuevo", {"juego": "mtg", "nombre": "P", "formato": "mod"}).json()["id"]
    post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="main", ref="Quistis Trepe", copias=4), dict(zona="side", ref="Rinoa Heartilly", copias=1)]})
    assert post(cl, f"/api/mazos/{i}/portada", {"ref": "Rinoa Heartilly"}).json()["portada"] == "Rinoa Heartilly"
    assert post(cl, f"/api/mazos/{i}/renombrar", {"nombre": "Q"}).json()["portada"] == "Rinoa Heartilly"
    d = post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="side", ref="Rinoa Heartilly", copias=0)]}).json()
    assert d["portada"] is None   # la carta ya no está: vuelve a la predeterminada


def test_riftbound_portada_por_riftbound_id(cl_rb):
    cl = cl_rb
    d = post(cl, "/api/mazos/nuevo", {"juego": "riftbound", "nombre": "Jinx", "formato": "std", "leyenda": LEY["riftbound_id"]}).json()
    i, rid = d["id"], UNIDADES[0]["riftbound_id"]
    assert post(cl, f"/api/mazos/{i}/portada", {"ref": rid}).status_code == 404   # aún no está en el mazo
    post(cl, f"/api/mazos/{i}/cartas", {"cambios": [dict(zona="mazo", ref=rid, copias=3)]})
    assert post(cl, f"/api/mazos/{i}/portada", {"ref": rid}).json()["portada"] == rid and lista(cl, "riftbound")[i]["portada"] == rid
    reg = json.loads(db.conectar(cl.tmp / "f.db").execute("SELECT registro FROM mazo WHERE id=?", (i,)).fetchone()[0])
    assert reg["portada"] == rid
