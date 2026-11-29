"""Historial de compras (céntimos, EUR o USD) y coste/beneficio por colección. Una compra es un registro: editarla o borrarla
no toca las copias. Nunca se suman dos monedas: si una colección tiene compras en otra moneda, su coste y beneficio quedan en None
con el motivo."""
import json, re
from datetime import date
from . import db
from .coleccion import ColeccionError, MAX_CANT

NOTA = re.compile(r"^[^\x00-\x1f\x7f]{0,200}$")


def uno(c, k):
    r = c.execute("SELECT * FROM compra WHERE id=?", (k,)).fetchone()
    if not r: raise ColeccionError(404, "no existe esa compra")
    return dict(r)


def listar(c, coleccion=None, limite=200, desde=0, impresion=None) -> dict:
    """impresion: solo las compras de esa impresión (la vista ampliada de la carta)."""
    ws, a = [], []
    if coleccion is not None: ws.append("p.coleccion_id=?"); a.append(coleccion)
    if impresion is not None: ws.append("p.impresion_id=?"); a.append(impresion)
    w = "WHERE " + " AND ".join(ws) if ws else ""
    filas = [dict(r) for r in c.execute(
        "SELECT p.*, k.nombre coleccion, i.nombre, UPPER(i.set_code) AS 'set', i.collector numero FROM compra p "
        "LEFT JOIN coleccion k ON k.id=p.coleccion_id JOIN impresion i ON i.gathers_id=p.impresion_id " + w +
        " ORDER BY p.fecha DESC, p.id DESC LIMIT ? OFFSET ?", a + [limite, desde])]
    return dict(total=c.execute("SELECT COUNT(*) FROM compra p " + w, a).fetchone()[0], filas=filas)


def editar(c, k, ip=None, **cambios) -> dict:
    """cantidad, precio_unidad (céntimos), moneda, fecha (AAAA-MM-DD) y nota; lo que llegue como None no cambia."""
    antes = uno(c, k); cambios = {x: v for x, v in cambios.items() if v is not None}
    if "cantidad" in cambios and not 1 <= cambios["cantidad"] <= MAX_CANT: raise ColeccionError(422, f"la cantidad va de 1 a {MAX_CANT}")
    if "precio_unidad" in cambios and not 0 <= cambios["precio_unidad"] <= 100_000_000: raise ColeccionError(422, "precio de 0 a 1 000 000,00")
    if "moneda" in cambios and cambios["moneda"] not in ("EUR", "USD"): raise ColeccionError(422, "moneda EUR o USD")
    if "nota" in cambios and not NOTA.fullmatch(cambios["nota"]): raise ColeccionError(422, "la nota tiene como mucho 200 caracteres")
    if "fecha" in cambios:
        try: date.fromisoformat(cambios["fecha"])
        except ValueError: raise ColeccionError(422, "fecha AAAA-MM-DD") from None
    if not cambios: return antes
    with c:
        c.execute("UPDATE compra SET " + ", ".join(f"{x}=?" for x in cambios) + " WHERE id=?", (*cambios.values(), k))
        db.auditar(c, ip, "compra_editada", json.dumps(dict(id=k, antes={x: antes[x] for x in cambios}, despues=cambios), ensure_ascii=False))
    return uno(c, k)


def borrar(c, k, ip=None) -> dict:
    antes = uno(c, k)
    with c:
        c.execute("DELETE FROM compra WHERE id=?", (k,))
        db.auditar(c, ip, "compra_borrada", json.dumps(antes, ensure_ascii=False))
    return dict(borrada=k)


def coste(c, mon) -> dict:
    """{coleccion_id: {coste, beneficio?, aviso}}: coste en `mon` si todas sus compras están en `mon`; si no, None y el motivo."""
    out = {}
    for k, monedas, total in c.execute("SELECT coleccion_id, GROUP_CONCAT(DISTINCT moneda), SUM(cantidad*precio_unidad) FROM compra "
                                       "WHERE coleccion_id IS NOT NULL GROUP BY 1"):
        ms = sorted(monedas.split(","))
        out[k] = dict(coste=total, aviso=None) if ms == [mon] else dict(
            coste=None, aviso=f"compras en {' y '.join(ms)}: no se suman con el valor en {mon}")
    return out
