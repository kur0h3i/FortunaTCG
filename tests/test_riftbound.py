"""J2, Riftbound: catálogo de Riftcodex en local (paginado, validado, sin red durante 7 días), alta por la API, precios de tcgcsv en USD
(nunca en EUR, ni sumados con Magic), imágenes de Riot apagadas por defecto y `pasar-a-propia --juego riftbound` todo o nada, sin
cambiar la huella de Magic."""
import json
import httpx, pytest
from fastapi.testclient import TestClient
from fortuna import cli, db, pasar as ps
from fortuna.juegos import riftbound as rb
from fortuna.main import crear_app
from tests.test_api import post
from tests.test_huella import preparar

IMG = "https://cmsassets.rgpub.io/sanity/images/x.png"


def carta(i, rid, nombre, n, tcg, alt=False, sig=False, **extra):
    """Con la forma de Riftcodex: id propio, riftbound_id set-número[sufijo]-total (no único), collector_number repetido en las variantes."""
    return dict(dict(id=i, name=nombre, riftbound_id=rid, tcgplayer_id=str(tcg), collector_number=n, set=dict(set_id=rid.split("-")[0].upper(), label="Origins"),
                     classification=dict(type="Unit", rarity="Rare", domain=["Fury"]), media=dict(image_url=IMG),
                     metadata=dict(alternate_art=alt, signature=sig)), **extra)


TEXTO = "<p>[Reaction] Pay :rb_energy_1: &amp; exhaust:<br />Deal 3.</p><p>:rb_might: +2 <script>x</script></p>"
CARTAS = [carta("c1", "ogn-011-298", "Jinx, Loose Cannon", 11, 1001, media=dict(image_url=IMG, artist="Kudos Productions"), text=dict(rich=TEXTO, plain="no se usa")), carta("c2", "ogn-011*-298", "Jinx, Loose Cannon (Signature)", 11, 1002, sig=True),
          carta("c3", "ogn-011a-298", "Jinx, Loose Cannon (Alternate Art)", 11, 1004, alt=True),
          carta("c4", "ogn-012-298", "Yasuo", 12, 1003, media=dict(image_url="https://evil.com/x.png")),
          carta("c5", "ogn-012-298", "Yasuo (Metal)", 12, 1005),                       # mismo riftbound_id que Yasuo
          {"name": "<b>sin id</b>"}, carta("c6", "sfd-001-221", "Ahri", 1, 2001)]


class Falso:
    """Riftcodex (paginado de 2 en 2) y tcgcsv; cuenta las peticiones y puede caerse."""
    def __init__(self): self.pedidas, self.caido, self.precio = [], set(), 1.5

    def __call__(self, req):
        self.pedidas.append(req.url.host + req.url.path)
        if req.url.host in self.caido: return httpx.Response(503)
        assert req.headers["user-agent"].startswith("Fortuna/")
        if req.url.host == "api.riftcodex.com":
            p = int(req.url.params["page"]); items = CARTAS[(p - 1) * 2:p * 2]
            return httpx.Response(200, json=dict(items=items, total=len(CARTAS), page=p, size=2, pages=4))
        if req.url.path.endswith("/groups"): return httpx.Response(200, json=dict(success=True, results=[{"groupId": 24001}, {"groupId": 24002}]))
        return httpx.Response(200, json=dict(success=True, results=[
            dict(productId=1001, subTypeName="Normal", marketPrice=self.precio), dict(productId=1001, subTypeName="Foil", marketPrice=4.25),
            dict(productId=2001, subTypeName="Normal", marketPrice=None), dict(productId="1003", subTypeName="Normal", marketPrice=9)]))


@pytest.fixture
def red(monkeypatch):
    monkeypatch.setattr(rb, "TAM", 2); f = Falso(); f.cli = rb.Cliente(transport=httpx.MockTransport(f), dormir=lambda s: None); return f


def test_catalogo_paginado_validado_y_guardado(tmp_path, red):
    c = db.conectar(tmp_path / "f.db")
    with c: c.execute("INSERT INTO impresion(gathers_id,set_code,collector,nombre,juego,ext_id) VALUES ('rb:ogn-011','ogn','11','Jinx, Loose Cannon','riftbound','ogn-011')")
    assert rb.catalogo(c, red.cli) == dict(cartas=6, descartadas=1) and len(red.pedidas) == 4
    im = {r["gathers_id"]: dict(r) for r in c.execute("SELECT * FROM impresion WHERE juego='riftbound'")}
    assert set(im) == {"rb:c1", "rb:c2", "rb:c3", "rb:c4", "rb:c5", "rb:c6"}                          # la de antes (rb:ogn-011), sin usar: fuera
    assert im["rb:c2"]["clave"] == "Jinx, Loose Cannon" and im["rb:c1"]["set_code"] == "ogn" and im["rb:c1"]["tcgplayer_id"] == 1001
    datos = {r[0]: json.loads(r[1]) for r in c.execute("SELECT ext_id, datos FROM carta_ext")}
    assert datos["c1"]["img"] == IMG and datos["c4"]["img"] is None and datos["c2"]["sig"] is True and datos["c3"]["alt"] is True   # otro host: fuera
    assert datos["c2"]["rid"] == "ogn-011*-298" and datos["c5"]["rid"] == datos["c4"]["rid"]
    assert datos["c1"]["a"] == "Kudos Productions" and datos["c1"]["tx"] == "[Reaction] Pay [Energy 1] & exhaust:\nDeal 3.\n[Might] +2 x" and "tx" in datos["c2"]
    assert rb.catalogo(c, red.cli)["cartas"] is None and len(red.pedidas) == 4                                     # menos de 7 días: nada
    with c: c.execute("UPDATE ajuste SET valor='1' WHERE clave='catalogo_riftbound_v'")
    assert rb.catalogo(c, red.cli)["cartas"] == 6 and len(red.pedidas) == 8                                       # otra versión: se baja de nuevo
    assert rb.buscar(c, None, "jinx")["nombres"] == ["Jinx, Loose Cannon", "Jinx, Loose Cannon (Alternate Art)", "Jinx, Loose Cannon (Signature)"]
    assert [x["impresion_id"] for x in rb.impresiones(c, None, "jinx, loose cannon")["impresiones"]] == ["rb:c1"]


@pytest.fixture
def cl(tmp_path, red, monkeypatch):
    monkeypatch.setenv("FORTUNA_JUEGOS", "mtg,riftbound")
    preparar(tmp_path / "f.db")
    with TestClient(crear_app(tmp_path / "f.db", dir_trabajos=tmp_path / "t", clientes={"riftbound": red.cli}), base_url="http://testserver") as c:
        c.tmp, c.red = tmp_path, red; yield c


def test_alta_precios_usd_e_imagenes(cl, monkeypatch):
    antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    j = {x["clave"]: x for x in cl.get("/api/juegos").json()["juegos"]}
    assert j["riftbound"]["moneda"] == "USD" and j["riftbound"]["imagenes"] is False and j["riftbound"]["acabados"] == ["normal", "foil"]
    assert cl.get("/api/cartas/buscar", params={"q": "jinx", "juego": "riftbound"}).json()["aviso"]   # catálogo vacío: lo dice
    k = post(cl, "/api/colecciones", {"nombre": "Rift", "juego": "riftbound"}).json()["id"]
    assert post(cl, "/api/precios/actualizar", {"juego": "riftbound"}).json()["pedidas"] == 0       # baja el catálogo; sin copias, sin tcgcsv
    assert not any("tcgcsv" in p for p in cl.red.pedidas)
    assert "imagenes" not in cl.get("/api/cartas/buscar", params={"q": "jinx", "juego": "riftbound"}).json()   # apagadas: sin miniaturas
    imp = cl.get("/api/cartas/impresiones", params={"nombre": "Jinx, Loose Cannon", "juego": "riftbound"}).json()["impresiones"]
    assert imp[0]["img"] is None and rb.impresiones(db.conectar(cl.tmp / "f.db"), None, "Jinx, Loose Cannon")["impresiones"][0]["img"] == IMG   # apagadas: la API la quita
    for a in ("normal", "foil"):
        assert post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": imp[0]["impresion_id"], "cantidad": 2, "acabado": a, "modo": "sumar"}).status_code == 200
    assert post(cl, "/api/copias", {"coleccion_id": k, "impresion_id": "rb:c6", "cantidad": 1}).status_code == 200
    r = post(cl, "/api/precios/actualizar", {"juego": "riftbound", "forzar": True}).json()
    assert r["pedidas"] == 2 and r["no_encontradas"] == 1 and r["precios"]["moneda"] == "USD" and r["precios"]["fuente"] == "tcgcsv"
    assert sum("tcgcsv" in p for p in cl.red.pedidas) == 3                                           # grupos + 1 por grupo
    c = db.conectar(cl.tmp / "f.db")
    assert {(r[0], r[1], r[2]) for r in c.execute("SELECT impresion_id, acabado, moneda FROM precio WHERE fuente='tcgcsv'")} == {
        ("rb:c1", "normal", "USD"), ("rb:c1", "foil", "USD")}                             # Ahri sin marketPrice: sin precio
    kk = cl.get("/api/colecciones", params={"juego": "riftbound"}).json()
    assert kk["total"] == dict(copias=5, valor=2 * 150 + 2 * 425, sin_precio=1)
    assert {x["moneda"] for x in kk["totales"]} == {"EUR", "USD"}                                     # Magic en EUR, aparte
    res = {g["juego"]: g for g in kk["resumen"]}                                                       # el resumen de arriba, por juego
    assert (res["mtg"]["moneda"], res["riftbound"]["moneda"], res["riftbound"]["nombre"]) == ("EUR", "USD", "Riftbound")
    assert res["riftbound"]["colecciones"] == [dict(id=k, nombre="Rift", origen="propia", copias=5, valor=2 * 150 + 2 * 425, sin_precio=1)]
    assert all(x["img"] is None for x in cl.get("/api/copias", params={"juego": "riftbound"}).json()["filas"])
    assert "rgpub" not in cl.get("/api/juegos").headers["content-security-policy"]
    monkeypatch.setenv("FORTUNA_IMAGENES_RIFTBOUND", "1")
    r = cl.get("/api/copias", params={"juego": "riftbound"})
    assert {x["rareza"] for x in r.json()["filas"]} == {"Rare"} and IMG in {x["img"] for x in r.json()["filas"]} and "https://cmsassets.rgpub.io;" in r.headers["content-security-policy"]
    assert cl.get("/api/cartas/buscar", params={"q": "jinx", "juego": "riftbound"}).json()["imagenes"]["Jinx, Loose Cannon"] == IMG   # encendidas: miniatura por nombre
    cl.red.caido.add("tcgcsv.com"); cl.red.precio = 99
    r = post(cl, "/api/precios/actualizar", {"juego": "riftbound", "forzar": True}).json()
    assert "tcgcsv no disponible" in r["aviso"] and c.execute("SELECT valor FROM precio WHERE impresion_id='rb:c1' AND acabado='normal'").fetchone()[0] == 150
    z = cl.get("/api/cartas/ampliada", params={"impresion_id": "rb:c1"}).json()                      # vista ampliada (imágenes encendidas)
    assert (z["nombre"], z["set"], z["set_nombre"], z["numero"], z["img"], z["mazos"]) == ("Jinx, Loose Cannon", "OGN", "Origins", "11", IMG, None)
    assert dict((k, v) for k, v in z["campos"]) == {"Rareza": "Rare", "Tipo": "Unit", "Dominios": ["Fury"], "Artista": "Kudos Productions",
                                                    "Texto": "[Reaction] Pay [Energy 1] & exhaust:\nDeal 3.\n[Might] +2 x"}
    assert [(p["acabado"], p["moneda"], p["valor"], p["fuente"]) for p in z["precios"]] == [("foil", "USD", 425, "tcgcsv"), ("normal", "USD", 150, "tcgcsv")]
    assert {(l["acabado"], l["cantidad"], l["editable"]) for l in z["lotes"]} == {("normal", 2, True), ("foil", 2, True)}
    monkeypatch.delenv("FORTUNA_IMAGENES_RIFTBOUND")
    assert cl.get("/api/cartas/ampliada", params={"impresion_id": "rb:c1"}).json()["img"] is None
    assert cl.get("/api/cartas/ampliada", params={"impresion_id": "rb:nada"}).status_code == 404
    with c: c.execute("UPDATE ajuste SET valor='1' WHERE clave='catalogo_riftbound_v'")              # catálogo de otra versión, precios de hoy
    n = sum("riftcodex" in p for p in cl.red.pedidas)
    r = post(cl, "/api/precios/actualizar", {"juego": "riftbound"}).json()
    assert r["pedidas"] == 0 and r["al_dia"] and sum("riftcodex" in p for p in cl.red.pedidas) == n + 4   # el catálogo se baja igual
    assert c.execute("SELECT valor FROM ajuste WHERE clave='catalogo_riftbound_v'").fetchone()[0] == rb.VERSION_CATALOGO
    with c: c.execute("UPDATE carta_ext SET datos=json_set(datos,'$.tx','<p>Gana :rb_energy_2:<br/>y roba</p>') WHERE juego='riftbound' AND ext_id='c1'")
    tx = dict(cl.get("/api/cartas/ampliada", params={"impresion_id": "rb:c1"}).json()["campos"])["Texto"]
    assert tx == "Gana [Energy 2]\ny roba"                                                            # limpio también al leer
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes                                        # Magic no cambia


CSV = "Set,CollectorNumber,Quantity,FoilQuantity,Provider\nOGN,011,2,1,GatheRs\nOGN,011a,1,0,GatheRs\nOGN,12,1,0,GatheRs\nSFD,1,0,3,GatheRs\n"


def test_pasar_riftbound_todo_o_nada_y_revertir(cl):
    c = db.conectar(cl.tmp / "f.db"); rb.catalogo(c, cl.red.cli)
    antes = cli.huella(cl.tmp / "f.db", ampliada=True)
    with pytest.raises(ps.PasarError, match="1 filas sin emparejar.*OGN 999"): rb.pasar(c, CSV + "OGN,999,1,0,GatheRs\n")
    with pytest.raises(ps.PasarError, match=r"OGN 11b \(ambigua, el CSV no dice cuál: Jinx, Loose Cannon \[ogn-011-298"): rb.pasar(c, CSV + "OGN,11b,1,0,GatheRs\n")   # 3 variantes de 11, ninguna «b»
    assert c.execute("SELECT COUNT(*) FROM coleccion WHERE juego='riftbound'").fetchone()[0] == 0     # nada a medias
    s = rb.pasar(c, CSV, simular=True); assert s["sin_emparejar"] == [] and (s["filas"], s["normal"], s["foil"]) == (4, 4, 4)
    v = [dict(g=g, nombre=g, rid=None, tcg=None, suf="", alt=False, sig=g == "s") for g in "bs"]
    assert rb._elegir(v, "*") == v[1:] and rb._elegir(v, "") == v[:1] and rb._elegir(v[:1] * 2, "") == v[:1] * 2   # dos iguales: ambigua
    csv = cl.tmp / "rift.csv"; csv.write_text(CSV, encoding="utf-8")
    assert cli.pasar_a_propia(["--juego", "riftbound", "--csv", str(csv)], cl.tmp / "f.db") == 0
    k = c.execute("SELECT id FROM coleccion WHERE juego='riftbound' AND nombre='Riftbound'").fetchone()[0]
    assert dict(c.execute("SELECT impresion_id || '/' || acabado, cantidad FROM copia WHERE coleccion_id=?", (k,)).fetchall()) == {
        "rb:c1/normal": 2, "rb:c1/foil": 1, "rb:c3/normal": 1, "rb:c4/normal": 1, "rb:c6/foil": 3}   # 011 el base, 011a el alternativo, 12 Yasuo (no Metal)
    assert cli.huella(cl.tmp / "f.db", ampliada=True) == antes
    assert cli.pasar_a_propia(["--juego", "riftbound", "--csv", str(csv)], cl.tmp / "f.db") == 1       # ya pasado
    assert rb.revertir(c) == dict(coleccion=k, copias_borradas=8) and not c.execute("SELECT 1 FROM coleccion WHERE id=?", (k,)).fetchone()
    with pytest.raises(ps.PasarError, match="vacío"): rb.pasar(db.conectar(cl.tmp / "otra.db"), CSV)


def test_revertir_no_borra_otra_coleccion_con_el_mismo_id(cl, monkeypatch):
    """Sin AUTOINCREMENT los id se reutilizan: si la colección pasada se borró y se creó otra, --revertir no se la lleva."""
    from fortuna import coleccion as col
    c = db.conectar(cl.tmp / "f.db"); rb.catalogo(c, cl.red.cli)
    k = rb.pasar(c, CSV)["id"]
    col.borrar(c, k, confirmar=True)
    monkeypatch.setattr(db, "ahora", lambda: "2099-01-01T00:00:00+00:00")
    n = col.crear(c, "Riftbound", juego="riftbound")["id"]; assert n == k   # el mismo id
    col.poner(c, n, "rb:c4", 4)
    assert rb.revertir(c)["copias_borradas"] == 0
    assert c.execute("SELECT SUM(cantidad) FROM copia WHERE coleccion_id=?", (n,)).fetchone()[0] == 4
    assert not c.execute("SELECT 1 FROM ajuste WHERE clave=?", (rb.CLAVE_PASAR,)).fetchone()


def test_pasar_csv_real_de_gathers(tmp_path):
    """La forma real: cabecera Set,CollectorNumber,Quantity,FoilQuantity,Provider sin BOM, set en mayúsculas, número sin ceros, «229*»,
    Provider=RiftboundSQLite; y el catálogo real: VEN repetido (una con tcgplayer_id y otra sin él) y reimpresiones de OPP con el mismo
    número y otro total en el riftbound_id, que el CSV no distingue."""
    from fortuna import inventario as inv
    cat = [carta("v1", "ven-164-221", "Vex, Gloomist", 164, None), carta("v2", "ven-164-221", "Vex, Gloomist", 164, 7001),   # repetida
           carta("v3", "ven-165-221", "Gloom", 165, 7002), carta("v4", "ven-165-221", "Gloom", 165, 7003),                    # las dos con id
           carta("v5", "ven-166-221", "Akali - Rogue Assassin", 166, None), carta("v6", "ven-166-221", "Rogue Assassin", 166, 7010),  # otro nombre
           carta("u1", "unl-229-219", "Ezreal", 229, 7004), carta("u2", "unl-229*-219", "Ezreal (Signature)", 229, 7005, sig=True),
           carta("s1", "sfd-007-221", "Lux", 7, 7006), carta("s2", "sfd-007-221", "Lux (Signature)", 7, 7007, sig=True),       # sin «*» en el id
           carta("o1", "opp-024-298", "Annie", 24, 7008, set=dict(set_id="OPP")), carta("o2", "opp-024-219", "Garen", 24, 7009, set=dict(set_id="OPP"))]
    c = db.conectar(tmp_path / "f.db"); rb.catalogo(c, type("C", (), {"get": lambda self, url, **p: cat})())
    ids = lambda nom: [x["impresion_id"] for x in rb.impresiones(c, None, nom)["impresiones"]]
    assert (ids("Vex, Gloomist"), ids("Gloom"), ids("Ezreal")) == (["rb:v2"], ["rb:v3"], ["rb:u1"])   # repetidas: una, la de tcgplayer_id
    cab = "Set,CollectorNumber,Quantity,FoilQuantity,Provider\n"
    with pytest.raises(inv.CsvInvalido, match="CollectorNumber"): inv.parse_csv(cab + "UNL,229*,1,0,RiftboundSQLite\n")   # Magic: «*» no
    ok = cab + "VEN,164,2,1,RiftboundSQLite\nUNL,229*,0,1,RiftboundSQLite\nUNL,229,1,0,RiftboundSQLite\nSFD,7*,1,0,RiftboundSQLite\nVEN,166,1,0,x\n"
    v = [dict(g=g, nombre=g, rid="ven-166-221", tcg=None, suf="", alt=False, sig=False) for g in "ab"]
    assert rb._elegir(v, "") == v   # mismo riftbound_id, otro nombre y ninguna con tcgplayer_id: ambigua
    s = rb.pasar(c, ok + "VEN,165,1,0,RiftboundSQLite\nOPP,24,1,0,RiftboundSQLite\n", simular=True)
    assert s["sin_emparejar"] == ["VEN 165 (ambigua, el CSV no dice cuál: Gloom [ven-165-221, tcgplayer 7002]; Gloom [ven-165-221, tcgplayer 7003])",
                                  "OPP 24 (ambigua, el CSV no dice cuál: Annie [opp-024-298, tcgplayer 7008]; Garen [opp-024-219, tcgplayer 7009])"]
    with pytest.raises(ps.PasarError, match=r"^2 filas sin emparejar.*VEN 165 .* \| OPP 24 "): rb.pasar(c, ok + "VEN,165,1,0,x\nOPP,24,1,0,x\n")
    r = rb.pasar(c, ok)
    assert (r["filas"], r["normal"], r["foil"], r["en_fortuna"]) == (5, 5, 2, dict(normal=5, foil=2))
    assert dict(c.execute("SELECT impresion_id || '/' || acabado, cantidad FROM copia WHERE coleccion_id=?", (r["id"],)).fetchall()) == {
        "rb:v2/normal": 2, "rb:v2/foil": 1, "rb:u2/foil": 1, "rb:u1/normal": 1, "rb:s2/normal": 1, "rb:v6/normal": 1}   # la de tcgplayer_id; «*» la firmada


def test_pausa_de_un_segundo():
    dormido = []
    cli = rb.Cliente(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])), dormir=dormido.append)
    cli.get(rb.RIFTCODEX + "/cards"); cli.get(rb.TCGCSV + "/groups")
    assert dormido == [1.0, 1.0] and rb.PAUSA >= 1
