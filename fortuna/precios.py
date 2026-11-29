"""Precios de Magic desde Scryfall (`prices` de /cards/collection), en céntimos, por impresión, acabado y moneda.
Nunca se suman dos monedas: una copia sin precio en la moneda elegida cuenta como «sin precio» y se dice cuántas son.
Scryfall los actualiza una vez al día, así que no se piden más a menudo (24 h) salvo con forzar. No importa httpx."""
import logging, os, re
from datetime import date, datetime, timedelta, timezone
from . import coleccion as col, db, scryfall as sf

log = logging.getLogger(__name__)
FUENTE, VIGENCIA, MONEDAS = "scryfall", timedelta(hours=24), ("EUR", "USD")
CAMPO = {("normal", "EUR"): "eur", ("foil", "EUR"): "eur_foil", ("etched", "EUR"): "eur_etched",
         ("normal", "USD"): "usd", ("foil", "USD"): "usd_foil", ("etched", "USD"): "usd_etched"}   # etched nunca toma el precio foil
_DINERO = re.compile(r"^([0-9]{1,7})(?:\.([0-9]{1,2}))?$")


def moneda() -> str:
    """FORTUNA_MONEDA: EUR (por defecto, Cardmarket vía Scryfall) o USD."""
    m = os.environ.get("FORTUNA_MONEDA", "EUR").strip().upper()
    return m if m in MONEDAS else "EUR"


def centimos(v):
    """'1.23' -> 123; None (sin precio) si falta o no tiene forma de precio."""
    m = _DINERO.fullmatch(v) if isinstance(v, str) else None
    return int(m.group(1)) * 100 + int((m.group(2) or "0").ljust(2, "0")) if m else None


def ultima(c, juego="mtg"):
    r = c.execute("SELECT valor FROM ajuste WHERE clave=?", ("precios_" + juego,)).fetchone()
    return r[0] if r else None


def _pedir(c):
    """Identificadores para /cards/collection: cada set+número con copias o deseado, y el nombre de los deseos sin impresión."""
    ids = {}
    for sid, s, n in c.execute("SELECT MAX(CASE WHEN i.scryfall_id GLOB '????????-*' THEN i.scryfall_id END), i.set_code, i.collector FROM impresion i "
                               "WHERE i.juego='mtg' AND (i.gathers_id IN (SELECT impresion_id FROM copia) OR i.gathers_id IN "
                               "(SELECT impresion_id FROM deseo WHERE impresion_id IS NOT NULL)) GROUP BY 2, 3"):
        ids[(s, n)] = {"id": sid} if sid else {"set": s, "collector_number": n}
    nombres = [r[0] for r in c.execute("SELECT DISTINCT nombre FROM deseo WHERE juego='mtg' AND impresion_id IS NULL ORDER BY 1")]
    return list(ids.values()) + [{"name": n} for n in nombres]


def actualizar(c, cliente, forzar=False) -> dict:
    """Pide los precios de lo que hay en la colección y en deseados. Sin red, se quedan los guardados (con su fecha) y se avisa."""
    fecha = ultima(c)
    if not forzar and fecha and datetime.fromisoformat(fecha) > datetime.now(timezone.utc) - VIGENCIA:
        return dict(al_dia=True, fecha=fecha, pedidas=0, aviso=None)
    ids = _pedir(c)
    if not ids: return dict(al_dia=True, fecha=fecha, pedidas=0, aviso=None)
    try: cartas, nf = cliente.coleccion(ids)
    except sf.ScryfallNoDisponible as e:
        return dict(al_dia=False, fecha=fecha, pedidas=0, aviso=f"Scryfall no disponible ({e}): se usan los precios guardados")
    sf.guardar(c, cartas)
    for x in cartas:   # una carta pedida por nombre (deseo) puede no tener impresión todavía
        if not c.execute("SELECT 1 FROM impresion WHERE juego='mtg' AND set_code=? AND collector=?", (x["s"], x["n"])).fetchone():
            try: col.impresion_de_scryfall(c, x["_sid"])
            except col.ColeccionError: pass
    t = db.ahora()
    with c:
        for x in cartas:
            pr = x.get("_pr") or {}
            for (imp,) in c.execute("SELECT gathers_id FROM impresion WHERE juego='mtg' AND set_code=? AND collector=?", (x["s"], x["n"])).fetchall():
                fijar(c, imp, pr, t)
        c.execute("INSERT OR REPLACE INTO ajuste VALUES ('precios_mtg', ?)", (t,))
        guardar_diario(c)
    return dict(al_dia=True, fecha=t, pedidas=len(cartas), no_encontradas=len(nf), aviso=None)


def fijar(c, imp, pr, t):
    """Sustituye los precios de Scryfall de una impresión por los de `prices` (sin transacción propia: la pone el llamador)."""
    c.execute("DELETE FROM precio WHERE impresion_id=? AND fuente=?", (imp, FUENTE))
    c.executemany("INSERT INTO precio VALUES (?,?,?,?,?,?)", [(imp, a, m, v, FUENTE, t) for (a, m), k in CAMPO.items() if (v := centimos(pr.get(k))) is not None])


def valor(c, mon=None) -> dict:
    """{coleccion_id: {valor, sin_precio}} en una sola moneda (céntimos). sin_precio cuenta copias, no lotes."""
    mon = mon or moneda()
    return {r[0]: dict(valor=r[1] or 0, sin_precio=r[2] or 0) for r in c.execute(
        "SELECT p.coleccion_id, SUM(p.cantidad*pr.valor), SUM(CASE WHEN pr.valor IS NULL THEN p.cantidad END) FROM copia p "
        "LEFT JOIN precio pr ON pr.impresion_id=p.impresion_id AND pr.acabado=p.acabado AND pr.moneda=? GROUP BY 1", (mon,))}


def guardar_diario(c, hoy=None):
    """Una fila por colección, día y moneda (sin transacción propia: la pone el llamador)."""
    hoy = hoy or date.today().isoformat()
    for m in MONEDAS:
        c.executemany("INSERT OR REPLACE INTO valor_diario VALUES (?,?,?,?,?)",
                      [(hoy, k, m, v["valor"], v["sin_precio"]) for k, v in valor(c, m).items()])


def precio_nombre(c, mon=None) -> dict:
    """Precio orientativo por nombre de carta (Magic): la impresión normal más barata con precio en esa moneda."""
    return dict(c.execute("SELECT i.nombre, MIN(pr.valor) FROM precio pr JOIN impresion i ON i.gathers_id=pr.impresion_id "
                          "WHERE pr.moneda=? AND pr.acabado='normal' AND i.juego='mtg' GROUP BY 1", (mon or moneda(),)).fetchall())


def resumen(c, juego="mtg", mon=None, fuente=FUENTE) -> dict:
    """Para la cabecera: moneda, fuente, fecha de los precios de un juego y cuántos días tienen."""
    f = ultima(c, juego); dias = (datetime.now(timezone.utc) - datetime.fromisoformat(f)).days if f else None
    return dict(moneda=mon or moneda(), fecha=f, dias=dias, fuente=fuente)
