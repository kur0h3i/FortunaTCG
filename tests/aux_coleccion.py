"""Escribe copias en el esquema v3 (coleccion + copia) para los tests que antes insertaban en la tabla fila_coleccion."""
from fortuna import db


def poner(c, coleccion, impresion_id, cantidad, foil=0, origen=None):
    """Crea la colección si falta (origen 'propia' para 'csv', 'gathers' para el resto) y suma la copia. Sin commit."""
    origen = origen or ("propia" if coleccion == "csv" else "gathers")
    c.execute("INSERT OR IGNORE INTO coleccion(nombre,origen,creado) VALUES (?,?,?)", (coleccion, origen, db.ahora()))
    k = c.execute("SELECT id FROM coleccion WHERE nombre=? AND origen=?", (coleccion, origen)).fetchone()[0]
    for acabado, q in (("normal", cantidad), ("foil", foil)):
        if q: c.execute("INSERT OR IGNORE INTO copia VALUES (?,?,?,'','',?,?,?)", (k, impresion_id, acabado, q, db.ahora(), db.ahora()))
    return k
