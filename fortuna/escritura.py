"""Lo que rodea a la escritura en GatheRs sin escribir nada: interruptor, id de la colección Precons y lista efectiva."""
import os
from .gathers import GathersInvalido, GathersNoResponde

NOMBRE = "Precons"


def activa() -> bool:
    """Interruptor FORTUNA_GATHERS_ESCRITURA=1 (apagado por defecto)."""
    return os.environ.get("FORTUNA_GATHERS_ESCRITURA", "") == "1"


def precons_id(c):
    r = c.execute("SELECT valor FROM ajuste WHERE clave='precons_id'").fetchone()
    return r[0] if r else None


def guardar_id(c, id_):
    with c:
        if id_: c.execute("INSERT OR REPLACE INTO ajuste VALUES ('precons_id',?)", (id_,))
        else: c.execute("DELETE FROM ajuste WHERE clave='precons_id'")


def _nombre(x):
    return x.get("name") or str(x["id"])   # GatheRs real devuelve solo `id`, que es el nombre


def localizar(c, g):
    """Id de la colección Precons: el guardado si GatheRs aún la tiene, o la que se llama exactamente «Precons» (sin recrearla).
    Si el id guardado ya no existe se olvida. Lanza Gathers* si GatheRs no responde."""
    if getattr(g, "interno", False): return g.localizar()   # Precons de Fortuna: se busca por nombre, no se guarda id
    por_id = {str(x["id"]): x for x in g.colecciones()}
    guardado = precons_id(c)
    if guardado in por_id and _nombre(por_id[guardado]) == NOMBRE: return guardado     # nunca escribir en una colección que ya no se llama Precons
    if guardado: guardar_id(c, None)
    hallada = next((str(x["id"]) for x in por_id.values() if _nombre(x) == NOMBRE), None)
    if hallada: guardar_id(c, hallada)
    return hallada


def efectivas(c, base) -> list:
    """FORTUNA_COLECCIONES ∪ {id de Precons}. Precons es la única colección que se añade sola."""
    p = precons_id(c)
    return list(base or []) + ([p] if p and p not in (base or []) else [])
