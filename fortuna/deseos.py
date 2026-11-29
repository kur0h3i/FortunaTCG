"""Deseados (Magic) y lista de compra. Un deseo es «quiero conseguir N copias» de un nombre (o de una impresión y acabado).
No cuenta como copia: own() y el estado de los mazos no cambian. Los de un mazo («Añadir lo que falta a deseados») guardan
mazo_id y en la lista de compra cuentan solo lo que a ese mazo le sigue faltando hoy (necesito − libres, de Estado.falta)."""
import re
from collections import defaultdict
from . import db, disponibilidad as disp, precios as pr, vistas
from .coleccion import ColeccionError, MAX_CANT

NOMBRE = re.compile(r"^[^\x00-\x1f\x7f]{1,200}$")
NOTA = re.compile(r"^[^\x00-\x1f\x7f]{0,200}$")


def _nota(n):
    if n is not None and not NOTA.fullmatch(n): raise ColeccionError(422, "la nota tiene como mucho 200 caracteres, sin caracteres de control")
    return n or None


def anadir(c, nombre, cantidad=1, impresion_id=None, acabado=None, mazo_id=None, nota=None, sumar=True) -> dict:
    """Crea el deseo o, si ya existe el mismo (nombre, impresión, acabado, mazo), suma (o fija con sumar=False) la cantidad."""
    n = (nombre or "").strip()
    if not NOMBRE.fullmatch(n): raise ColeccionError(422, "el nombre debe tener entre 1 y 200 caracteres")
    if not 1 <= cantidad <= MAX_CANT: raise ColeccionError(422, f"la cantidad va de 1 a {MAX_CANT}")
    if impresion_id is not None:
        i = c.execute("SELECT nombre FROM impresion WHERE gathers_id=? AND juego='mtg'", (impresion_id,)).fetchone()
        if not i: raise ColeccionError(404, "no existe esa impresión de Magic")
        n = i[0]
    nota = _nota(nota)
    with c:
        r = c.execute("SELECT id, cantidad FROM deseo WHERE juego='mtg' AND nombre=? AND IFNULL(impresion_id,'')=IFNULL(?,'') AND IFNULL(acabado,'')=IFNULL(?,'') "
                      "AND IFNULL(mazo_id,'')=IFNULL(?,'')", (n, impresion_id, acabado, mazo_id)).fetchone()
        if r:
            q = min(MAX_CANT, r[1] + cantidad) if sumar else cantidad
            c.execute("UPDATE deseo SET cantidad=?, nota=COALESCE(?, nota) WHERE id=?", (q, nota, r[0])); k = r[0]
        else:
            k = c.execute("INSERT INTO deseo(juego,nombre,impresion_id,acabado,cantidad,mazo_id,nota,creado) VALUES ('mtg',?,?,?,?,?,?,?)",
                          (n, impresion_id, acabado, cantidad, mazo_id, nota, db.ahora())).lastrowid
    return uno(c, k)


def uno(c, k):
    r = c.execute("SELECT * FROM deseo WHERE id=? AND juego='mtg'", (k,)).fetchone()
    if not r: raise ColeccionError(404, "no existe ese deseo")
    return dict(r)


def editar(c, k, cantidad=None, nota=None) -> dict:
    uno(c, k)
    if cantidad is not None and not 1 <= cantidad <= MAX_CANT: raise ColeccionError(422, f"la cantidad va de 1 a {MAX_CANT}")
    with c: c.execute("UPDATE deseo SET cantidad=COALESCE(?, cantidad), nota=CASE WHEN ? THEN ? ELSE nota END WHERE id=?",
                      (cantidad, nota is not None, _nota(nota), k))
    return uno(c, k)


def borrar(c, k) -> dict:
    uno(c, k)
    with c: c.execute("DELETE FROM deseo WHERE id=?", (k,))
    return dict(borrado=k)


def desde_mazo(c, mazo_id) -> dict:
    """«Añadir lo que falta a deseados»: una fila por carta de Estado.falta con cantidad = necesito − libres. Repetirlo
    deja la cantidad de hoy (no suma); las básicas no entran (son ilimitadas)."""
    own, mazos, res, filas, _ = vistas.conjunto(c)
    m = next((m for m in mazos if m.id == mazo_id), None)
    if m is None: raise ColeccionError(404, "no existe ese mazo")
    falta = [(f["nombre"], f["necesito"] - f["libres"]) for f in res.estados[mazo_id].falta if f["nombre"] not in disp.BAS and f["necesito"] > f["libres"]]
    for n, q in falta: anadir(c, n, min(q, MAX_CANT), mazo_id=mazo_id, sumar=False)
    return dict(cartas=len(falta), copias=sum(q for _, q in falta))


def _precios(c, mon):
    """(por nombre, por (impresión, acabado)) en céntimos."""
    exacto = {(r[0], r[1]): r[2] for r in c.execute("SELECT impresion_id, acabado, valor FROM precio WHERE moneda=?", (mon,))}
    return pr.precio_nombre(c, mon), exacto


def listar(c, mon=None) -> dict:
    """Los deseos con su precio por unidad y la lista de compra: por nombre, lo que de verdad falta comprar."""
    mon = mon or pr.moneda()
    own, mazos, res, filas, _ = vistas.conjunto(c)
    falta = {(mid, f["nombre"]): max(0, f["necesito"] - f["libres"]) for mid, e in res.estados.items() for f in e.falta}
    titulos = {f["id"]: vistas.corto(f["titulo"]) for f in filas}
    por_nombre, exacto = _precios(c, mon)
    deseos, compra = [], defaultdict(lambda: dict(cantidad=0, precio=None))
    for r in c.execute("SELECT d.*, UPPER(i.set_code) AS 'set', i.collector numero FROM deseo d LEFT JOIN impresion i ON i.gathers_id=d.impresion_id "
                       "WHERE d.juego='mtg' ORDER BY d.nombre COLLATE NOCASE, d.id"):
        d = dict(r)
        d["precio"] = exacto.get((d["impresion_id"], d["acabado"] or "normal")) if d["impresion_id"] else por_nombre.get(d["nombre"])
        d["mazo"] = titulos.get(d["mazo_id"])
        d["comprar"] = min(d["cantidad"], falta.get((d["mazo_id"], d["nombre"]), 0)) if d["mazo_id"] else d["cantidad"]
        d["libres"] = max(0, res.libre.get(d["nombre"], 0))
        deseos.append(d)
        if d["comprar"]:
            x = compra[d["nombre"]]; x["cantidad"] += d["comprar"]
            if d["precio"] is not None: x["precio"] = d["precio"] if x["precio"] is None else min(x["precio"], d["precio"])
    lista = [dict(nombre=n, **x) for n, x in sorted(compra.items(), key=lambda kv: kv[0].lower())]
    total = sum(x["cantidad"] * x["precio"] for x in lista if x["precio"] is not None)
    return dict(moneda=mon, deseos=deseos, compra=dict(filas=lista, total=total, sin_precio=sum(x["cantidad"] for x in lista if x["precio"] is None),
                                                       texto="\n".join(f"{x['cantidad']} {x['nombre']}" for x in lista)))


def precio_falta(c, falta, mon=None) -> dict:
    """Coste orientativo de lo que le falta a un mazo (necesito − libres) con la impresión normal más barata."""
    mon = mon or pr.moneda(); p = pr.precio_nombre(c, mon); total = sin = 0
    for f in falta:
        q = max(0, f["necesito"] - f["libres"])
        if f["nombre"] in disp.BAS or not q: continue
        if f["nombre"] in p: total += q * p[f["nombre"]]
        else: sin += q
    return dict(moneda=mon, total=total, sin_precio=sin)
