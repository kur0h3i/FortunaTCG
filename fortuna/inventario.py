"""Inventario: colecciones propias (entre ellas la del CSV) y, opcional, instantánea de GatheRs -> own[nombre]."""
import csv, io, logging, re, sqlite3
from collections import Counter, defaultdict
from typing import Protocol
from . import db

log = logging.getLogger(__name__)

CABECERA = ["Set", "CollectorNumber", "Quantity", "FoilQuantity", "Provider"]
MAX_BYTES, MAX_FILAS, MAX_CANT = 1_000_000, 10_000, 10_000
_SET = re.compile(r"^[A-Za-z0-9]{2,6}$")
JUEGOS_NO_MAGIC = ("riftbound", "pokemon", "pokémon", "yugioh", "yu-gi-oh", "lorcana")
_NUM = re.compile(r"^[0-9A-Za-z★†-]{1,10}$")


class CsvInvalido(ValueError):
    def __init__(self, linea, msg):
        super().__init__(f"línea {linea}: {msg}")
        self.linea, self.msg = linea, msg


class SincronizacionInvalida(ValueError):
    pass


def _entero(v, linea, campo):
    if not re.fullmatch(r"[0-9]{1,5}", v or "0") or int(v or 0) > MAX_CANT:
        raise CsvInvalido(linea, f"{campo} debe ser un entero entre 0 y {MAX_CANT}")
    return int(v or 0)


def parse_csv(texto: str, num_valido=_NUM):
    """num_valido: la forma del CollectorNumber de cada juego (Riftbound admite «*»). Devuelve [(set_en_minúsculas, número, cantidad, foil)] sumando duplicados. Todo o nada: 1.ª falta -> CsvInvalido.
    Se admite BOM y que la cabecera se repita (CSV de varias colecciones pegados uno tras otro)."""
    if len(texto.encode("utf-8")) > MAX_BYTES:
        raise CsvInvalido(0, "el CSV pesa más de 1 MB")
    lector = csv.reader(io.StringIO(texto.lstrip("﻿")))
    acum = Counter(); foil = Counter(); n = 0
    for i, fila in enumerate(lector, 1):
        if not fila: continue
        if i == 1 and fila != CABECERA:
            raise CsvInvalido(1, f"cabecera esperada {','.join(CABECERA)}; no se ha cambiado nada")
        if fila == CABECERA: continue
        n += 1
        if n > MAX_FILAS: raise CsvInvalido(i, f"más de {MAX_FILAS} filas")
        if len(fila) != 5: raise CsvInvalido(i, "se esperaban 5 columnas")
        s, num, q, f, _ = fila
        if not _SET.match(s): raise CsvInvalido(i, "Set no válido")
        if not num_valido.match(num): raise CsvInvalido(i, "CollectorNumber no válido")
        k = (s.lower(), num)
        acum[k] += _entero(q, i, "Quantity"); foil[k] += _entero(f, i, "FoilQuantity")
    if not acum: raise CsvInvalido(1, "el CSV no tiene filas")
    return [(s, num, acum[(s, num)], foil[(s, num)]) for (s, num) in acum]


def _registrar(c, fuente, inicio, estado, filas=0, copias=0, aviso=None, error=None):
    c.execute("INSERT INTO sincronizacion(fuente,inicio,fin,estado,filas,copias,aviso,error) VALUES (?,?,?,?,?,?,?,?)",
              (fuente, inicio, db.ahora(), estado, filas, copias, aviso, error))


class Fuente(Protocol):
    """Origen de inventario de solo lectura. leer() devuelve ({nombre de colección: [(impresion_id, normal, foil)]}, avisos)
    con las impresiones ya guardadas en la caché; reemplazar_origen aplica el resultado."""
    origen: str
    def leer(self, c) -> tuple[dict, list]: ...


def reemplazar_origen(c, origen, datos, solo_estas=False) -> int:
    """Sustituye en una transacción las copias de las colecciones de ese origen: todas (las que ya no vienen se vacían)
    o, con solo_estas, solo las de datos. Lo de otro origen nunca se toca. Suma 0 -> SincronizacionInvalida, sin aplicar."""
    copias = sum(q + f for filas in datos.values() for _, q, f in filas)
    if copias == 0: raise SincronizacionInvalida("la suma de copias es 0: no se aplica")
    if origen == "gathers" and c.execute("SELECT 1 FROM ajuste WHERE clave='pasar_a_propia'").fetchone():   # duplicaría lo ya pasado
        raise SincronizacionInvalida("las colecciones ya se pasaron a propias (pasar-a-propia): quita GATHERS_URL o usa --revertir")
    t = db.ahora()
    with c:
        for nombre in sorted(datos):
            c.execute("INSERT OR IGNORE INTO coleccion(nombre,origen,creado) VALUES (?,?,?)", (nombre, origen, t))
        ids = {r[0]: r[1] for r in c.execute("SELECT nombre,id FROM coleccion WHERE origen=?", (origen,))}
        borrar = [ids[n] for n in (datos if solo_estas else ids)]
        c.executemany("DELETE FROM copia WHERE coleccion_id=?", [(k,) for k in borrar])
        # normal y foil son dos lotes (sin estado ni idioma: GatheRs no los guarda)
        c.executemany("INSERT INTO copia VALUES (?,?,?,'','',?,?,?) ON CONFLICT(coleccion_id,impresion_id,acabado,estado,idioma) DO UPDATE SET cantidad=cantidad+excluded.cantidad",
                      [(ids[n], i, a, x, t, t) for n, filas in datos.items() for i, q, f in filas for a, x in (("normal", q), ("foil", f)) if x > 0])
    return copias


def aplicar_csv(c, filas_csv):
    """filas_csv de parse_csv. Resuelve el nombre con la caché de Scryfall (semilla); lo que no resuelve se avisa."""
    inicio = db.ahora(); filas = []; sin = []
    for s, num, q, f in filas_csv:
        # la semilla creó "csv:<set>:<num>"; si la impresión ya vino de GatheRs (uuid), se resuelve por set+número
        r = c.execute("SELECT gathers_id FROM impresion WHERE gathers_id=? UNION ALL "
                      "SELECT gathers_id FROM impresion WHERE juego='mtg' AND set_code=? AND collector=?", (db.clave_csv(s, num), s, num)).fetchone()
        if not r:
            if q + f: sin.append(f"{s}/{num}")
            continue
        filas.append((r[0], q, f))
    aviso = f"{len(sin)} impresiones sin datos de carta (no cuentan): {', '.join(sin[:20])}" if sin else None
    copias = _aplicar(c, "csv", inicio, "propia", {"csv": filas}, solo_estas=True)   # solo la colección 'csv': lo demás propio no se toca
    with c:
        _registrar(c, "csv", inicio, "ok", len(filas), copias, aviso)
    return {"filas": len(filas), "copias": copias, "aviso": aviso}


def own(c, juego="mtg") -> Counter:
    """Copias por nombre (Magic, vista poseidas) o, en otro juego, por su clave de propiedad (vista poseidas_juego)."""
    if juego == "mtg":
        return Counter({r["nombre"]: r["copias"] for r in c.execute("SELECT nombre,copias FROM poseidas") if r["copias"] > 0})
    return Counter({r[0]: r[1] for r in c.execute("SELECT clave,copias FROM poseidas_juego WHERE juego=?", (juego,)) if r[1] > 0})


def ultima(c):
    r = c.execute("SELECT * FROM sincronizacion WHERE estado='ok' ORDER BY id DESC LIMIT 1").fetchone()
    return dict(r) if r else None


def _aplicar(c, fuente, inicio, origen, datos, solo_estas=False):
    """reemplazar_origen que anota el fallo en sincronizacion (suma 0 o una cantidad fuera de rango) y no aplica nada."""
    try: return reemplazar_origen(c, origen, datos, solo_estas)
    except (SincronizacionInvalida, sqlite3.IntegrityError) as e:
        msg = str(e) if isinstance(e, SincronizacionInvalida) else f"no se aplica: {e}"   # p. ej. más de 10000 copias de una impresión
        with c: _registrar(c, fuente, inicio, "error", error=msg)
        raise SincronizacionInvalida(msg) from None


class FuenteGathers:
    """Lee GatheRs (solo GET). coleccion_ids viene de FORTUNA_COLECCIONES (+ Precons); si /collection/list declara el juego,
    se descartan solo las de un juego conocido que no es Magic (JUEGOS_NO_MAGIC). En GatheRs el id ya es el nombre."""
    origen = "gathers"

    def __init__(self, g, coleccion_ids): self.g, self.ids = g, list(dict.fromkeys(coleccion_ids))   # un id repetido no duplica copias

    def leer(self, c):
        from .gathers import GathersInvalido
        g = self.g
        conocidas = {str(x["id"]): x for x in g.colecciones()}
        avisos = []; filas = []
        for cid in self.ids:
            col = conocidas.get(cid)
            if col is None:
                raise GathersInvalido(f"la colección {cid} no existe en GatheRs")
            juego = next((str(v).lower() for k, v in col.items() if k.lower() in ("game", "gametype", "tcg", "provider") and v), None)
            if juego and any(j in juego for j in JUEGOS_NO_MAGIC):
                avisos.append(f"colección {col.get('name', cid)} excluida (juego {juego})"); continue
            if juego and "magic" not in juego and "mtg" not in juego:  # la lista fija manda: solo se avisa
                avisos.append(f"colección {col.get('name', cid)}: el juego «{juego}» no se reconoce; se incluye porque está en la lista")
            filas += [(cid, f) for f in g.filas(cid, col.get('name')) if f.quantity + f.foilQuantity > 0]  # wantQuantity no cuenta
        cartas = g.cartas(sorted({str(f.id) for _, f in filas}))
        sin = sorted({str(f.id) for _, f in filas} - set(cartas))
        if sin:
            avisos.append(f"{len(sin)} uuid sin resolver en GatheRs (no cuentan): {', '.join(sin[:5])}")
        proviso = []; datos = defaultdict(list)
        with c:  # las impresiones son caché: se pueden confirmar aunque la instantánea falle después
            for cid, f in filas:
                k = cartas.get(str(f.id))
                if not k: continue
                sc = k.cardIdentifiers.scryfallId if k.cardIdentifiers else None
                nombre = _nombre_canonico(c, sc, k.setCode.lower(), k.collectorNumber)
                if nombre is None:
                    nombre = k.name; proviso.append(k.name)
                c.execute("INSERT INTO impresion(gathers_id,scryfall_id,set_code,collector,nombre) VALUES (?,?,?,?,?) ON CONFLICT(gathers_id) DO UPDATE SET "
                          "scryfall_id=excluded.scryfall_id, nombre=excluded.nombre",
                          (str(f.id), sc, k.setCode.lower(), k.collectorNumber, nombre))
                datos[cid].append((str(f.id), f.quantity, f.foilQuantity))
        if proviso:
            avisos.append(f"{len(set(proviso))} cartas sin datos de Scryfall: nombre de GatheRs provisional")
        return dict(datos), avisos


def sincronizar(c, fuente: Fuente):
    """Todo o nada: cualquier fallo se anota en sincronizacion y no cambia la instantánea. Solo toca las copias de fuente.origen."""
    from .gathers import GathersInvalido, GathersNoResponde
    inicio = db.ahora()
    try:
        datos, avisos = fuente.leer(c)
    except (GathersNoResponde, GathersInvalido) as e:
        with c: _registrar(c, fuente.origen, inicio, "error", error=f"{type(e).__name__}: {e}")
        raise
    copias = _aplicar(c, fuente.origen, inicio, fuente.origen, datos)
    doble = aviso_csv_doble(c)
    if doble: avisos.append(doble); log.warning(doble)
    aviso = "; ".join(avisos) or None; n = sum(len(x) for x in datos.values())
    with c: _registrar(c, fuente.origen, inicio, "ok", n, copias, aviso)
    return {"filas": n, "copias": copias, "aviso": aviso}


def aviso_csv_doble(c):
    """Con instantánea de GatheRs y copias en la colección propia «csv», lo mismo puede contar dos veces (no se cambia nada)."""
    csv_, g = c.execute("SELECT COALESCE(SUM(CASE WHEN k.origen='propia' AND k.nombre='csv' THEN p.cantidad END),0), "
                        "COUNT(CASE WHEN k.origen='gathers' THEN 1 END) FROM copia p JOIN coleccion k ON k.id=p.coleccion_id").fetchone()
    if csv_ and g:
        return (f"la colección «csv» tiene {csv_} copias y también hay instantánea de GatheRs: si el CSV salió de GatheRs, "
                "esas cartas cuentan dos veces (vacía «csv» o deja de sincronizar)")
    return None


def sincronizar_gathers(c, g, coleccion_ids):
    return sincronizar(c, FuenteGathers(g, coleccion_ids))


def _nombre_canonico(c, scryfall_id, set_code, collector):
    r = None
    if scryfall_id:
        r = c.execute("SELECT json_extract(datos,'$.name') FROM carta_scryfall WHERE scryfall_id=?", (scryfall_id,)).fetchone()
    if not r:
        r = c.execute("SELECT json_extract(datos,'$.name') FROM carta_scryfall WHERE set_code=? AND collector=?", (set_code, collector)).fetchone()
    return r[0] if r else None
