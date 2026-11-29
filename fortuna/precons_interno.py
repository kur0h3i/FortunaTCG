"""Precons sin GatheRs: la colección propia «Precons» de Fortuna con la misma interfaz que GatheRs (lector) y que
gathers_escritura.Escritor (fijar), para que operaciones.py confirme, reanude y deshaga igual pero sin red.
Cada carta es la impresión con el uuid de MTGJSON (el mismo que usa GatheRs); un precon etched va al lote etched."""
from types import SimpleNamespace
from . import coleccion as col, db
from .gathers_escritura import EscrituraNoPermitida, FijarFallo

NOMBRE = "Precons"
_LOTE = "coleccion_id=? AND impresion_id=? AND acabado=? AND estado='' AND idioma=''"


class LectorInterno:
    """Lo que operaciones.py lee de GatheRs (filas, cartas), sobre la tabla copia."""
    interno = True

    def __init__(self, c): self.c = c

    def localizar(self):
        r = self.c.execute("SELECT id FROM coleccion WHERE nombre=? AND origen='propia' AND juego='mtg'", (NOMBRE,)).fetchone()
        return str(r[0]) if r else None

    def filas(self, pid, nombre=None):
        """Una fila por uuid con normal y foil (etched incluido), sumando todos sus lotes: si alguien edita Precons a mano, se nota."""
        return [SimpleNamespace(id=r[0], quantity=r[1], foilQuantity=r[2]) for r in self.c.execute(
            "SELECT impresion_id, SUM(CASE acabado WHEN 'normal' THEN cantidad ELSE 0 END), SUM(CASE acabado WHEN 'normal' THEN 0 ELSE cantidad END) "
            "FROM copia WHERE coleccion_id=? GROUP BY 1", (int(pid),))]

    def cartas(self, uuids): return {str(u): True for u in uuids}   # la impresión se crea al escribir: todas valen


class EscritorInterno:
    interno = True

    def __init__(self, c): self.c, self.pid = c, None

    def usar(self, pid): self.pid = int(pid)

    def crear_coleccion(self):
        try: self.pid = col.crear(self.c, NOMBRE)["id"]
        except col.ColeccionError as e: raise EscrituraNoPermitida(f"no se puede crear «{NOMBRE}» en Fortuna: {e.msg}") from None
        return str(self.pid)

    def _actual(self, uuid):
        return next(((f.quantity, f.foilQuantity) for f in LectorInterno(self.c).filas(self.pid) if f.id == uuid), (0, 0))

    def fijar(self, g, uuid, q, f, linea=None):
        """Deja la impresión `uuid` en (q normales, f foil) dentro de Precons, como Escritor.fijar. Solo toca los lotes sin estado ni idioma
        (lo editado a mano con estado o idioma cuenta y se respeta). Crea la impresión si falta, con los datos de la línea del plan."""
        if self.pid is None: raise EscrituraNoPermitida("Precons no está identificada todavía")
        foil = "etched" if linea and linea.get("etched") else "foil"
        t = db.ahora()
        with self.c:
            if linea:
                self.c.execute("INSERT OR IGNORE INTO impresion(gathers_id,set_code,collector,nombre) VALUES (?,?,?,?)",
                               (uuid, linea["set"].lower(), linea["num"], linea["nombre"]))
            for acabado, objetivo, es_normal in (("normal", q, 1), (foil, f, 0)):
                otros = self.c.execute("SELECT COALESCE(SUM(cantidad),0) FROM copia WHERE coleccion_id=? AND impresion_id=? AND (acabado='normal')=? "
                                       "AND NOT (acabado=? AND estado='' AND idioma='')", (self.pid, uuid, es_normal, acabado)).fetchone()[0]
                n = objetivo - otros
                if n < 0: raise FijarFallo(f"{uuid}: hay {otros} copias en otros lotes y se pide dejar {objetivo}")
                if n: self.c.execute("INSERT INTO copia VALUES (?,?,?,'','',?,?,?) ON CONFLICT(coleccion_id,impresion_id,acabado,estado,idioma) "
                                     "DO UPDATE SET cantidad=excluded.cantidad, cambiado=excluded.cambiado", (self.pid, uuid, acabado, n, t, t))
                else: self.c.execute("DELETE FROM copia WHERE " + _LOTE, (self.pid, uuid, acabado))
        ahora = self._actual(uuid)
        if ahora != (q, f): raise FijarFallo(f"{uuid}: esperaba {(q, f)} y Precons tiene {ahora}")
        return ahora
