"""Salir de GatheRs: `cli pasar-a-propia`. Las colecciones `gathers` (Magic) pasan a `propia` con las mismas copias e ids
(own() y la huella no cambian, salvo el origen); la de GatheRs que es Precons se llama «Precons» (una «Precons» propia vacía
se borra antes; si tiene cartas, se aborta) y las operaciones de precons escritas en GatheRs pasan a destino 'interno', para
poder deshacerlas en local. Con --gathers-db (una COPIA de storage.db, abierta en solo lectura) trae además: timeadded como
fecha de alta, want_quantity como deseos («de GatheRs: <colección>») y purchase_history como compras (moneda: --moneda,
GatheRs no la guarda). Todo en una transacción; lo hecho queda en ajuste('pasar_a_propia') para --revertir."""
import json, sqlite3
from collections import defaultdict
from . import db, escritura as esc
from .precons_interno import NOMBRE as PRECONS

CLAVE = "pasar_a_propia"


class PasarError(Exception): pass


def _leer_gathers(ruta, nombres):
    """Lee la copia de storage.db en solo lectura: {colección: {'cartas': [...], 'compras': [...]}} de las colecciones dadas."""
    g = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True); g.row_factory = sqlite3.Row
    try:
        out = defaultdict(lambda: dict(cartas=[], compras=[]))
        for r in g.execute("SELECT uuid, collection, quantity, foilquantity, want_quantity, timeadded FROM cards"):
            if r["collection"] in nombres: out[r["collection"]]["cartas"].append(dict(r))
        for r in g.execute("SELECT * FROM purchase_history ORDER BY id"):
            if r["collection_id"] in nombres: out[r["collection_id"]]["compras"].append(dict(r))
        return out, sorted({r[0] for r in g.execute("SELECT name FROM collection")} - set(nombres))
    finally: g.close()


def _cent(v):
    if v is None or v == "": return None
    c = round(float(v) * 100)
    return c if 0 <= c <= 100_000_000 else None


def pasar(c, juego="mtg", moneda="EUR", gathers_db=None, simular=False) -> dict:
    if juego != "mtg": raise PasarError(f"--juego {juego}: todavía no (Riftbound necesita su catálogo; ver multijuego-2)")
    if moneda not in ("EUR", "USD"): raise PasarError("--moneda EUR o USD")
    if c.execute("SELECT 1 FROM ajuste WHERE clave=?", (CLAVE,)).fetchone(): raise PasarError("ya se pasó a propia; usa --revertir antes de repetirlo")
    cols = [dict(r) for r in c.execute("SELECT id, nombre, creado FROM coleccion WHERE origen='gathers' AND juego=? ORDER BY nombre", (juego,))]
    if not cols: raise PasarError("no hay colecciones de GatheRs que pasar")
    pid = esc.precons_id(c)
    for k in cols: k["nuevo"] = PRECONS if pid is not None and k["nombre"] == pid else k["nombre"]
    vacia_precons = None
    for k in cols:
        otra = c.execute("SELECT k.id, (SELECT COUNT(*) FROM copia WHERE coleccion_id=k.id) FROM coleccion k WHERE origen='propia' AND nombre=?", (k["nuevo"],)).fetchone()
        if not otra: continue
        if k["nuevo"] == PRECONS and otra[1] == 0: vacia_precons = otra[0]; continue
        raise PasarError(f"ya hay una colección propia «{k['nuevo']}»: renómbrala antes (nada se ha cambiado)")
    imps = {r[0]: r[1] for r in c.execute("SELECT gathers_id, nombre FROM impresion WHERE juego=?", (juego,))}
    datos, sin_pareja = _leer_gathers(gathers_db, {k["nombre"] for k in cols}) if gathers_db else ({}, [])
    deseos, compras, desconocidas = {}, [], set()
    for k in cols:
        d = datos.get(k["nombre"], dict(cartas=[], compras=[]))
        fechas = [x["timeadded"] for x in d["cartas"] if x["timeadded"]]
        k["creado_gathers"] = min(fechas) if fechas else None
        k["deseos"] = k["compras"] = 0
        for x in d["cartas"]:
            if not x["want_quantity"]: continue
            if x["uuid"] not in imps: desconocidas.add(x["uuid"]); continue
            w = deseos.setdefault(x["uuid"], dict(nombre=imps[x["uuid"]], cantidad=0, nota="de GatheRs: " + k["nombre"], creado=x["timeadded"] or db.ahora()))
            w["cantidad"] += x["want_quantity"]; k["deseos"] += x["want_quantity"]
        for p in d["compras"]:
            if p["card_uuid"] not in imps: desconocidas.add(p["card_uuid"]); continue
            for acabado, q, precio in (("normal", p["quantity"], p["normal_price_per_unit"]), ("foil", p["foil_quantity"], p["foil_price_per_unit"])):
                if q and _cent(precio) is not None:
                    compras.append((k["id"], p["card_uuid"], acabado, q, _cent(precio), moneda, str(p["recorded_at"] or "")[:10] or db.ahora()[:10]))
                    k["compras"] += 1
        k["filas"], k["copias"] = c.execute("SELECT COUNT(*), COALESCE(SUM(cantidad),0) FROM copia WHERE coleccion_id=?", (k["id"],)).fetchone()
    escrituras = [r[0] for r in c.execute("SELECT id, plan FROM escritura") if json.loads(r[1]).get("destino", "gathers") == "gathers"]
    informe = dict(simulado=simular, moneda=moneda, colecciones=[{x: k[x] for x in ("id", "nombre", "nuevo", "filas", "copias", "deseos", "compras")} for k in cols],
                   precons_vacia_borrada=vacia_precons is not None, escrituras=len(escrituras), deseos=sum(w["cantidad"] for w in deseos.values()),
                   compras=len(compras), coste=sum(x[3] * x[4] for x in compras), sin_emparejar=sorted(desconocidas)[:50],
                   colecciones_gathers_sin_pasar=sin_pareja, sin_gathers_db=gathers_db is None)
    if simular: return informe
    t = db.ahora(); estado = dict(fecha=t, colecciones={k["id"]: dict(nombre=k["nombre"], creado=k["creado"]) for k in cols},
                                  precons_vacia=vacia_precons is not None, escrituras=escrituras)
    with c:
        if vacia_precons is not None: c.execute("DELETE FROM coleccion WHERE id=?", (vacia_precons,))
        for k in cols:
            c.execute("UPDATE coleccion SET origen='propia', nombre=?, creado=COALESCE(?, creado) WHERE id=?", (k["nuevo"], k["creado_gathers"], k["id"]))
            for x in datos.get(k["nombre"], dict(cartas=[]))["cartas"]:
                if x["timeadded"]: c.execute("UPDATE copia SET creado=? WHERE coleccion_id=? AND impresion_id=?", (x["timeadded"], k["id"], x["uuid"]))
        for e in escrituras:
            plan = json.loads(c.execute("SELECT plan FROM escritura WHERE id=?", (e,)).fetchone()[0]); plan["destino"] = "interno"
            c.execute("UPDATE escritura SET plan=? WHERE id=?", (json.dumps(plan, ensure_ascii=False), e))
        estado["deseos"] = [r[0] for r in (c.execute("INSERT INTO deseo(juego,nombre,impresion_id,cantidad,nota,creado) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING id",
                                                     (juego, w["nombre"], u, min(w["cantidad"], 10_000), w["nota"], w["creado"])).fetchone() for u, w in sorted(deseos.items())) if r]   # uno igual ya deseado se respeta
        estado["compras"] = [c.execute("INSERT INTO compra(coleccion_id,impresion_id,acabado,cantidad,precio_unidad,moneda,fecha,origen) VALUES (?,?,?,?,?,?,?,'gathers') RETURNING id",
                                       x).fetchone()[0] for x in compras]
        c.execute("INSERT INTO ajuste VALUES (?,?)", (CLAVE, json.dumps(estado, ensure_ascii=False)))
        db.auditar(c, "cli", "pasar_a_propia", json.dumps({x: informe[x] for x in ("deseos", "compras", "escrituras")} | dict(colecciones=len(cols)), ensure_ascii=False))
    return informe


def revertir(c) -> dict:
    """Deshace pasar(): origen, nombre y fecha de las colecciones, destino de las operaciones, y borra los deseos y compras que
    trajo. Lo editado en Fortuna desde entonces se queda, pero la siguiente sincronización con GatheRs lo pisa."""
    r = c.execute("SELECT valor FROM ajuste WHERE clave=?", (CLAVE,)).fetchone()
    if not r: raise PasarError("no hay nada que revertir")
    e = json.loads(r[0])
    with c:
        for k, v in e["colecciones"].items():
            c.execute("UPDATE coleccion SET origen='gathers', nombre=?, creado=? WHERE id=?", (v["nombre"], v["creado"], int(k)))
        if e["precons_vacia"] and not c.execute("SELECT 1 FROM coleccion WHERE origen='propia' AND nombre=?", (PRECONS,)).fetchone():
            c.execute("INSERT INTO coleccion(nombre,origen,creado) VALUES (?, 'propia', ?)", (PRECONS, db.ahora()))
        for i in e["escrituras"]:
            p = c.execute("SELECT plan FROM escritura WHERE id=?", (i,)).fetchone()
            if p: plan = json.loads(p[0]); plan["destino"] = "gathers"; c.execute("UPDATE escritura SET plan=? WHERE id=?", (json.dumps(plan, ensure_ascii=False), i))
        # los id sin AUTOINCREMENT se reutilizan: un deseo o una compra borrados y vueltos a crear en Fortuna no son de GatheRs
        c.executemany("DELETE FROM deseo WHERE id=? AND nota LIKE 'de GatheRs: %'", [(i,) for i in e["deseos"]])
        c.executemany("DELETE FROM compra WHERE id=? AND origen='gathers'", [(i,) for i in e["compras"]])
        c.execute("DELETE FROM ajuste WHERE clave=?", (CLAVE,))
        db.auditar(c, "cli", "pasar_a_propia_revertido", e["fecha"])
    return dict(colecciones=len(e["colecciones"]), escrituras=len(e["escrituras"]), deseos=len(e["deseos"]), compras=len(e["compras"]),
                aviso="Vuelve a poner GATHERS_URL y FORTUNA_COLECCIONES: la siguiente sincronización pisa lo editado en Fortuna desde el corte.")
