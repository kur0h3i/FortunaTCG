"""Colecciones propias: crear, renombrar y borrar colecciones; fijar, sumar y borrar copias; listar. Las de GatheRs son
de solo lectura (las reemplaza la sincronización). Cada cambio queda en auditoria, dentro de su propia transacción.
También el CSV propio: exportar_csv e importar_csv."""
import csv, io, json, re, sqlite3
from . import db, inventario as inv, scryfall as sf

MAX_COLECCIONES, MAX_CANT = 200, 10_000
NOMBRE = re.compile(r"^[^\x00-\x1f\x7f]{1,60}$")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class ColeccionError(Exception):
    def __init__(self, codigo, msg, **extra): super().__init__(msg); self.codigo, self.msg, self.extra = codigo, msg, extra


def _nombre(nombre):
    n = (nombre or "").strip()
    if not NOMBRE.fullmatch(n): raise ColeccionError(422, "el nombre debe tener entre 1 y 60 caracteres, sin caracteres de control")
    return n


def _cant(v, campo):
    if type(v) is not int or not 0 <= v <= MAX_CANT: raise ColeccionError(422, f"{campo} debe ser un entero entre 0 y {MAX_CANT}")
    return v


def _coleccion(c, id_, editable=True):
    k = c.execute("SELECT * FROM coleccion WHERE id=?", (id_,)).fetchone()
    if not k: raise ColeccionError(404, "no existe esa colección")
    if editable and k["origen"] != "propia": raise ColeccionError(409, "las colecciones de GatheRs son de solo lectura: se cambian en GatheRs")
    return k


def _libre(c, nombre, salvo=None):
    """El nombre no puede repetirse en ningún origen: la vista fila_coleccion identifica la colección por su nombre."""
    r = c.execute("SELECT origen FROM coleccion WHERE nombre=? AND id IS NOT ?", (nombre, salvo)).fetchone()
    if r: raise ColeccionError(409, f"ya tienes una colección que se llama «{nombre}»" if r[0] == "propia"
                               else f"ya hay una colección de GatheRs que se llama «{nombre}»: elige otro nombre")


def listar(c, juego=None):
    """Colecciones (de un juego, o de todos) con sus totales y cuántas impresiones (set+número) están a la vez en una propia y en una de GatheRs."""
    cols = [dict(r, editable=r["origen"] == "propia") for r in c.execute(
        "SELECT k.id, k.nombre, k.origen, k.juego, COUNT(p.impresion_id) filas, COALESCE(SUM(p.cantidad),0) copias, "
        "COALESCE(SUM(CASE WHEN p.acabado!='normal' THEN p.cantidad END),0) foil "
        "FROM coleccion k LEFT JOIN copia p ON p.coleccion_id=k.id WHERE ? IS NULL OR k.juego=? GROUP BY k.id ORDER BY k.origen DESC, k.nombre COLLATE NOCASE",
        (juego, juego))]
    dup = c.execute("SELECT COUNT(*) FROM (SELECT i.juego, i.set_code, i.collector FROM copia p JOIN coleccion k ON k.id=p.coleccion_id "
                    "JOIN impresion i ON i.gathers_id=p.impresion_id GROUP BY 1,2,3 HAVING COUNT(DISTINCT k.origen)=2)").fetchone()[0]
    return dict(colecciones=cols, duplicadas=dup)


def crear(c, nombre, ip=None, juego="mtg"):
    n = _nombre(nombre)
    if juego not in ACABADOS: raise ColeccionError(422, "juego desconocido")
    _libre(c, n)
    if c.execute("SELECT COUNT(*) FROM coleccion").fetchone()[0] >= MAX_COLECCIONES:
        raise ColeccionError(409, f"como mucho {MAX_COLECCIONES} colecciones")
    with c:
        id_ = c.execute("INSERT INTO coleccion(nombre,origen,creado,juego) VALUES (?,'propia',?,?)", (n, db.ahora(), juego)).lastrowid
        db.auditar(c, ip, "coleccion_creada", f"{id_} «{n}»" + ("" if juego == "mtg" else f" ({juego})"))
    return dict(id=id_, nombre=n, origen="propia", juego=juego, editable=True, filas=0, copias=0, foil=0)


def renombrar(c, id_, nombre, ip=None):
    k = _coleccion(c, id_); n = _nombre(nombre)
    _libre(c, n, salvo=id_)
    with c:
        c.execute("UPDATE coleccion SET nombre=? WHERE id=?", (n, id_))
        db.auditar(c, ip, "coleccion_renombrada", f"{id_} «{k['nombre']}» -> «{n}»")
    return next(x for x in listar(c)["colecciones"] if x["id"] == id_)


def borrar(c, id_, confirmar=False, ip=None, mover_a=None):
    """Borra la colección y sus copias o, con mover_a, pasa antes sus lotes a esa otra colección (en la misma transacción)."""
    k = _coleccion(c, id_)
    filas, copias = c.execute("SELECT COUNT(*), COALESCE(SUM(cantidad),0) FROM copia WHERE coleccion_id=?", (id_,)).fetchone()
    if mover_a is not None:
        if mover_a == id_: raise ColeccionError(422, "no se pueden mover las cartas a la misma colección")
        _coleccion(c, mover_a)
    elif copias and not confirmar: raise ColeccionError(409, f"«{k['nombre']}» tiene {copias} copias: confirma para borrarla o muévelas a otra", copias=copias)
    lotes = [dict(r) for r in c.execute("SELECT * FROM copia WHERE coleccion_id=?", (id_,))] if mover_a is not None else []
    try:
        with c:
            if lotes: _rehacer(c, lotes, lambda x: (mover_a, x["impresion_id"], x["acabado"], x["estado"], x["idioma"]))
            c.execute("DELETE FROM coleccion WHERE id=?", (id_,))   # ON DELETE CASCADE se lleva sus copias
            db.auditar(c, ip, "coleccion_borrada", f"{id_} «{k['nombre']}»: {filas} filas, {copias} copias" + (f", movidas a {mover_a}" if lotes else ""))
    except sqlite3.IntegrityError as e: raise _error_lotes(e) from None
    return dict(ok=True, copias=copias, movidas=copias if lotes else 0)


MAX_LOTES = 1000


def _error_lotes(e):
    return ColeccionError(422, f"como mucho {MAX_CANT} copias por lote" if "CHECK" in str(e) else "esa colección es de otro juego" if "juego" in str(e) else f"no se aplica: {e}")


def _rehacer(c, lotes, nueva, t=None):
    """Pasa cada lote (con su cantidad, o la que lleve) a la clave nueva(x), sumando si ya existe; sin transacción propia."""
    t = t or db.ahora()
    for x in lotes:
        dst = nueva(x); src = (x["coleccion_id"], x["impresion_id"], x["acabado"], x["estado"], x["idioma"])
        if dst == src: continue
        w = " WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?"   # el CHECK no deja pasar por 0: lo entero se borra
        if not c.execute("UPDATE copia SET cantidad=cantidad-?, cambiado=?" + w + " AND cantidad>?", (x["cantidad"], t, *src, x["cantidad"])).rowcount:
            c.execute("DELETE FROM copia" + w, src)
        c.execute("INSERT INTO copia VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(coleccion_id,impresion_id,acabado,estado,idioma) DO UPDATE SET "
                  "cantidad=cantidad+excluded.cantidad, cambiado=excluded.cambiado", (*dst, x["cantidad"], x.get("creado") or t, t))


def en_lote(c, lotes, accion, destino=None, estado=None, idioma=None, ip=None) -> dict:
    """Mover (a destino), cambiar estado o idioma, o borrar varios lotes de colecciones propias: todo o nada, con auditoría.
    Cada lote es {coleccion_id, impresion_id, acabado, estado, idioma} y, para mover, opcionalmente la cantidad (por defecto, todo)."""
    if accion not in ("mover", "estado", "idioma", "borrar"): raise ColeccionError(422, "accion debe ser mover, estado, idioma o borrar")
    if not 1 <= len(lotes) <= MAX_LOTES: raise ColeccionError(422, f"de 1 a {MAX_LOTES} lotes")
    if accion == "mover": _coleccion(c, destino)
    if accion == "estado": estado = lote("normal", estado, "")[1]
    if accion == "idioma": idioma = lote("normal", "", idioma)[2]
    vistos, reales = set(), []
    for x in lotes:
        k = _coleccion(c, x["coleccion_id"])
        clave = (x["coleccion_id"], x["impresion_id"], *lote(x.get("acabado", "normal"), x.get("estado", ""), x.get("idioma", ""), k["juego"]))
        if clave in vistos: raise ColeccionError(422, "un lote aparece dos veces")
        vistos.add(clave)
        r = c.execute("SELECT * FROM copia WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?", clave).fetchone()
        if not r: raise ColeccionError(404, "un lote ya no está en la colección: recarga")
        q = x.get("cantidad")
        if q is not None and (type(q) is not int or not 1 <= q <= r["cantidad"]): raise ColeccionError(422, f"cantidad de 1 a {r['cantidad']} para ese lote")
        reales.append(dict(r, cantidad=q or r["cantidad"]))
    nueva = {"mover": lambda x: (destino, x["impresion_id"], x["acabado"], x["estado"], x["idioma"]),
             "estado": lambda x: (x["coleccion_id"], x["impresion_id"], x["acabado"], estado, x["idioma"]),
             "idioma": lambda x: (x["coleccion_id"], x["impresion_id"], x["acabado"], x["estado"], idioma)}
    copias = sum(x["cantidad"] for x in reales)
    try:
        with c:
            if accion == "borrar":
                c.executemany("DELETE FROM copia WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?",
                              [(x["coleccion_id"], x["impresion_id"], x["acabado"], x["estado"], x["idioma"]) for x in reales])
            else: _rehacer(c, reales, nueva[accion])
            db.auditar(c, ip, "copias_" + accion, json.dumps(dict(lotes=len(reales), copias=copias, destino=destino, estado=estado, idioma=idioma), ensure_ascii=False))
    except sqlite3.IntegrityError as e: raise _error_lotes(e) from None
    return dict(lotes=len(reales), copias=copias)


def impresion_de_scryfall(c, scryfall_id):
    """Clave de impresión para un scryfall_id de la caché: la que ya exista (por scryfall_id o set+número) o 'sf:<id>'."""
    sid = (scryfall_id or "").lower()
    if not UUID.fullmatch(sid): raise ColeccionError(422, "scryfall_id no es un UUID")
    r = c.execute("SELECT set_code, collector, json_extract(datos,'$.name') FROM carta_scryfall WHERE scryfall_id=?", (sid,)).fetchone()
    if not r: raise ColeccionError(422, "esa carta no está en la caché de Scryfall de Fortuna")
    if not r[2]: raise ColeccionError(422, "esa carta está en la caché de Scryfall de Fortuna pero sin nombre: vuelve a buscarla")
    e = c.execute("SELECT gathers_id FROM impresion WHERE scryfall_id=? UNION ALL "
                  "SELECT gathers_id FROM impresion WHERE juego='mtg' AND set_code=? AND collector=?", (sid, r[0], r[1])).fetchone()
    if e: return e[0]
    k = f"sf:{sid}"
    with c: c.execute("INSERT OR IGNORE INTO impresion(gathers_id,scryfall_id,set_code,collector,nombre) VALUES (?,?,?,?,?)", (k, sid, r[0], r[1], r[2]))
    return k


ACABADOS = {"mtg": ("normal", "foil", "etched"), "pokemon": ("normal", "holo", "reverse"), "riftbound": ("normal", "foil")}   # lo que admite cada juego (el CHECK de copia admite la unión)
ESTADOS = ("", "NM", "LP", "MP", "HP", "DMG")
IDIOMA = re.compile(r"^([a-z]{2,3})?$")              # código de Scryfall: en, es, ja, zhs...; '' = sin indicar


def lote(acabado, estado, idioma, juego="mtg"):
    """Valida y normaliza la clave de lote (acabado, estado, idioma). 422 si no vale."""
    if acabado not in ACABADOS.get(juego, ()): raise ColeccionError(422, f"acabado debe ser uno de: {', '.join(ACABADOS.get(juego, ()))}")
    estado = (estado or "").upper()
    if estado not in ESTADOS: raise ColeccionError(422, "estado debe ser NM, LP, MP, HP, DMG o vacío")
    idioma = (idioma or "").lower()
    if not IDIOMA.fullmatch(idioma): raise ColeccionError(422, "idioma debe ser un código de 2 o 3 letras (en, es, ja…) o vacío")
    return acabado, estado, idioma


def _fila(c, coleccion_id, impresion_id, acabado="normal", estado="", idioma=""):
    r = c.execute("SELECT i.gathers_id impresion_id, i.nombre, i.juego, UPPER(i.set_code) AS 'set', i.collector numero, p.cantidad, p.cambiado "
                  "FROM impresion i LEFT JOIN copia p ON p.impresion_id=i.gathers_id AND p.coleccion_id=? AND p.acabado=? AND p.estado=? AND p.idioma=? "
                  "WHERE i.gathers_id=?", (coleccion_id, acabado, estado, idioma, impresion_id)).fetchone()
    return dict(r, coleccion_id=coleccion_id, acabado=acabado, estado=estado, idioma=idioma, cantidad=r["cantidad"] or 0) if r else None


def poner(c, coleccion_id, impresion_id=None, cantidad=0, acabado="normal", estado="", idioma="", modo="fijar", scryfall_id=None, ip=None,
          precio_unidad=None, moneda=None):
    """Fija, suma o resta copias de un lote (impresión + acabado + estado + idioma) en una colección propia. Fijar 0 o restar hasta 0
    borra el lote. Fuera de 0..10 000 (también al sumar) -> 422 sin cambiar nada. Con precio_unidad (céntimos) y moneda, las copias
    que entran dejan una compra en la misma transacción."""
    k = _coleccion(c, coleccion_id); _cant(cantidad, "cantidad")
    if modo not in ("fijar", "sumar", "restar"): raise ColeccionError(422, "modo debe ser fijar, sumar o restar")
    if (precio_unidad is None) != (moneda is None): raise ColeccionError(422, "precio_unidad y moneda van juntos")
    if precio_unidad is not None and (modo == "restar" or moneda not in ("EUR", "USD") or not 0 <= precio_unidad <= 100_000_000):
        raise ColeccionError(422, "un precio de compra va con modo sumar o fijar, moneda EUR o USD y de 0 a 1 000 000,00")
    acabado, estado, idioma = lote(acabado, estado, idioma, k["juego"])
    if (impresion_id is None) == (scryfall_id is None): raise ColeccionError(422, "indica scryfall_id o impresion_id (uno de los dos)")
    if scryfall_id is not None: impresion_id = impresion_de_scryfall(c, scryfall_id)
    previa = _fila(c, coleccion_id, impresion_id, acabado, estado, idioma)
    if previa is None: raise ColeccionError(404, "no existe esa impresión")
    if previa["juego"] != k["juego"]: raise ColeccionError(422, "esa impresión es de otro juego que la colección")
    tope = ColeccionError(422, f"como mucho {MAX_CANT} copias por lote")
    if modo == "sumar" and previa["cantidad"] + cantidad > MAX_CANT: raise tope
    clave, t = (coleccion_id, impresion_id, acabado, estado, idioma), db.ahora()
    try:
        with c:
            if modo == "restar":   # atómico: resta si queda algo; si no, borra
                if cantidad and not c.execute("UPDATE copia SET cantidad=cantidad-?, cambiado=? WHERE coleccion_id=? AND impresion_id=? AND acabado=? "
                                              "AND estado=? AND idioma=? AND cantidad>?", (cantidad, t, *clave, cantidad)).rowcount:
                    c.execute("DELETE FROM copia WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?", clave)
            elif cantidad:   # sumar va dentro del propio UPSERT (atómico frente a otra escritura); el CHECK de copia frena pasar de 10 000
                c.execute("INSERT INTO copia VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(coleccion_id,impresion_id,acabado,estado,idioma) DO UPDATE SET "
                          + ("cantidad=cantidad+excluded.cantidad" if modo == "sumar" else "cantidad=excluded.cantidad") + ", cambiado=excluded.cambiado",
                          (*clave, cantidad, t, t))
            elif modo == "fijar": c.execute("DELETE FROM copia WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?", clave)
            despues = _fila(c, *clave)
            if precio_unidad is not None:
                n = despues["cantidad"] - previa["cantidad"]
                if n <= 0: raise ColeccionError(422, "con precio de compra tienen que entrar copias")
                c.execute("INSERT INTO compra(coleccion_id,impresion_id,acabado,cantidad,precio_unidad,moneda,fecha,origen) VALUES (?,?,?,?,?,?,?,'alta')",
                          (coleccion_id, impresion_id, acabado, n, precio_unidad, moneda, t[:10]))
            db.auditar(c, ip, "copia_fijada", json.dumps(dict(coleccion=coleccion_id, impresion=impresion_id, lote=[acabado, estado, idioma],
                                                              antes=previa["cantidad"], despues=despues["cantidad"]), ensure_ascii=False))
    except sqlite3.IntegrityError:
        _coleccion(c, coleccion_id)   # la borraron entre la comprobación y el INSERT -> 404
        raise tope from None
    return despues


def sumar_lotes(c, coleccion_id, cantidades, ip=None, motivo="") -> dict:
    """poner(modo='sumar') para muchas impresiones a la vez: {impresion_id: copias} entra en acabado normal, sin estado ni idioma,
    SUMANDO a lo que haya, en una sola transacción. Todo o nada: una impresión que no existe, de otro juego o que pase de 10 000 -> nada."""
    k = _coleccion(c, coleccion_id)
    if not cantidades: raise ColeccionError(422, "no hay copias que añadir")
    for i, q in cantidades.items():
        _cant(q, "cantidad")
        previa = _fila(c, coleccion_id, i)
        if previa is None: raise ColeccionError(404, f"no existe la impresión {i}; no se ha añadido nada")
        if previa["juego"] != k["juego"]: raise ColeccionError(422, "esa impresión es de otro juego que la colección; no se ha añadido nada")
        if previa["cantidad"] + q > MAX_CANT: raise ColeccionError(422, f"como mucho {MAX_CANT} copias por lote; no se ha añadido nada")
    t, copias = db.ahora(), sum(cantidades.values())
    try:
        with c:
            c.executemany("INSERT INTO copia VALUES (?,?,'normal','','',?,?,?) ON CONFLICT(coleccion_id,impresion_id,acabado,estado,idioma) DO UPDATE SET "
                          "cantidad=cantidad+excluded.cantidad, cambiado=excluded.cambiado", [(coleccion_id, i, q, t, t) for i, q in cantidades.items()])
            db.auditar(c, ip, "copias_sumadas", json.dumps(dict(coleccion=coleccion_id, motivo=motivo, lotes=len(cantidades), copias=copias), ensure_ascii=False))
    except sqlite3.IntegrityError:
        _coleccion(c, coleccion_id)
        raise ColeccionError(422, f"como mucho {MAX_CANT} copias por lote; no se ha añadido nada") from None
    return dict(coleccion_id=coleccion_id, lotes=len(cantidades), copias=copias)


def quitar(c, coleccion_id, impresion_id, acabado="normal", estado="", idioma="", ip=None):
    """Borra un lote entero."""
    k = _coleccion(c, coleccion_id); clave = (coleccion_id, impresion_id, *lote(acabado, estado, idioma, k["juego"]))
    p = c.execute("SELECT cantidad FROM copia WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?", clave).fetchone()
    if not p: raise ColeccionError(404, "ese lote no está en la colección")
    with c:
        c.execute("DELETE FROM copia WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?", clave)
        db.auditar(c, ip, "copia_borrada", json.dumps(dict(coleccion=coleccion_id, impresion=impresion_id, lote=list(clave[2:]), antes=p[0]), ensure_ascii=False))
    return dict(ok=True)


def like(q):
    """Patrón LIKE (con ESCAPE '\\') para buscar q dentro de sin_tildes(columna)."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", db.sin_tildes(q.strip())) + "%"


ORDEN = {"nombre": "i.nombre COLLATE NOCASE, i.set_code, i.collector",
         "precio": "pr.valor IS NULL, pr.valor DESC, i.nombre COLLATE NOCASE",   # sin precio, al final
         "fecha": "p.creado DESC, i.nombre COLLATE NOCASE",
         "cantidad": "p.cantidad DESC, i.nombre COLLATE NOCASE",
         "numero": "orden_num(i.collector), i.set_code, i.nombre COLLATE NOCASE",           # orden natural: 1, 2, 10, 10a
         "numero_desc": "orden_num(i.collector) DESC, i.set_code, i.nombre COLLATE NOCASE",
         "set": "i.set_code, orden_num(i.collector), i.nombre COLLATE NOCASE",
         "set_desc": "i.set_code DESC, orden_num(i.collector) DESC, i.nombre COLLATE NOCASE"}


def _filtros(f):
    """Filtros sobre los datos de Scryfall (s.datos) y el precio (pr.valor): (condiciones, argumentos). Validados por la API."""
    w, a = [], []
    for letra in (f.get("color") or "").upper():
        if letra == "C": w.append("json_extract(s.datos,'$.col')=''")
        else: w.append("instr(json_extract(s.datos,'$.col'), ?)>0"); a.append(letra)
    if f.get("tipo", "").strip(): w.append("sin_tildes(json_extract(s.datos,'$.tl')) LIKE ? ESCAPE '\\'"); a.append(like(f["tipo"]))
    if f.get("rareza"): w.append("json_extract(s.datos,'$.r')=?"); a.append(f["rareza"])
    if f.get("cmc_min") is not None: w.append("json_extract(s.datos,'$.cmc')>=?"); a.append(f["cmc_min"])
    if f.get("cmc_max") is not None: w.append("json_extract(s.datos,'$.cmc')<=?"); a.append(f["cmc_max"])
    if f.get("legal"): w.append("json_extract(s.datos,'$.lg.' || ?) IN ('legal','restricted')"); a.append(f["legal"])
    if f.get("precio_min") is not None: w.append("pr.valor>=?"); a.append(f["precio_min"])
    if f.get("precio_max") is not None: w.append("pr.valor<=?"); a.append(f["precio_max"])
    if f.get("con_precio") is not None: w.append("pr.valor IS " + ("NOT NULL" if f["con_precio"] else "NULL"))
    return w, a


def copias(c, coleccion=None, q="", set_code="", acabado=None, estado=None, idioma=None, limite=50, desde=0, orden="nombre", moneda="EUR", filtros=None, juego=None):
    """Lotes de copia (de una colección o de todas las de `juego`), por nombre, set, acabado, estado e idioma, con su precio por unidad
    en `moneda`, y filtros por color, tipo, rareza, coste, legalidad y precio (ver _filtros; solo Magic)."""
    where, args = ["1"], []
    if juego is not None: where.append("k.juego=?"); args.append(juego)
    if coleccion is not None: where.append("p.coleccion_id=?"); args.append(coleccion)
    if q.strip(): where.append("sin_tildes(i.nombre) LIKE ? ESCAPE '\\'"); args.append(like(q))
    if set_code: where.append("i.set_code=?"); args.append(set_code.lower())
    for campo, v in (("acabado", acabado), ("estado", estado), ("idioma", idioma)):
        if v is not None: where.append(f"p.{campo}=?"); args.append(v)
    w, a = _filtros(filtros or {}); where += w; args += a
    sql = (" FROM copia p JOIN coleccion k ON k.id=p.coleccion_id JOIN impresion i ON i.gathers_id=p.impresion_id "
           "LEFT JOIN carta_scryfall s ON i.juego='mtg' AND s.set_code=i.set_code AND s.collector=i.collector "
           "LEFT JOIN carta_ext e ON i.juego!='mtg' AND e.juego=i.juego AND e.ext_id=i.ext_id "
           "LEFT JOIN precio pr ON pr.impresion_id=p.impresion_id AND pr.acabado=p.acabado AND pr.moneda=? WHERE " + " AND ".join(where))
    args = [moneda] + args
    total, n = c.execute("SELECT COUNT(*), COALESCE(SUM(p.cantidad),0)" + sql, args).fetchone()
    filas = [dict(r, editable=r["origen"] == "propia") for r in c.execute(
        "SELECT p.coleccion_id, k.nombre coleccion, k.origen, p.impresion_id, i.nombre, UPPER(i.set_code) AS 'set', i.collector numero, "
        "p.acabado, p.estado, p.idioma, p.cantidad, p.creado, p.cambiado, pr.valor precio, "
        "COALESCE(json_extract(s.datos,'$.img'), json_extract(e.datos,'$.img')) img, COALESCE(json_extract(s.datos,'$.r'), json_extract(e.datos,'$.r')) rareza" + sql
        + " ORDER BY " + ORDEN[orden] + ", k.nombre, p.acabado, p.estado, p.idioma LIMIT ? OFFSET ?", args + [limite, desde])]
    return dict(total=total, copias=n, filas=filas)


CSV_CAB = ["coleccion", "cantidad", "acabado", "estado", "idioma", "nombre", "set", "numero", "scryfall_id", "precio_compra", "moneda"]
CSV_MAX_BYTES, CSV_MAX_FILAS = 5_000_000, 50_000
CSV_MAX_RED = 750            # cartas que se pueden pedir a Scryfall en una importación (10 lotes de 75, unos 6 s)
_FORMULA = ("=", "+", "-", "@", "\t", "\r")   # lo que una hoja de cálculo puede tomar por fórmula
PRECIO = re.compile(r"^([0-9]{1,6})(?:[.,]([0-9]{1,2}))?$")
MONEDAS = ("EUR", "USD")


def _neutro(v): return "'" + v if v.startswith(_FORMULA) else v
def _sin_neutro(v): return v[1:] if v.startswith("'") and v[1:2] and v[1] in "=+-@\t\r" else v


def centimos(v):
    """'1,50' o '1.5' -> 150. None si está vacío; ValueError si no es un precio."""
    if not v: return None
    m = PRECIO.fullmatch(v)
    if not m: raise ValueError(v)
    return int(m.group(1)) * 100 + int((m.group(2) or "0").ljust(2, "0"))


def exportar_csv(c, coleccion=None) -> str:
    """Lotes de una colección (o de todas) en CSV propio: UTF-8 con BOM y CRLF; coleccion y nombre con ' delante si parecen fórmula.
    precio_compra y moneda van vacíos: las compras son un registro aparte (solo se importan)."""
    if coleccion is not None: _coleccion(c, coleccion, editable=False)
    out = io.StringIO(); w = csv.writer(out, lineterminator="\r\n")
    w.writerow(CSV_CAB)
    for k, q, a, e, idi, nom, s, num, sid in c.execute(
            "SELECT k.nombre, p.cantidad, p.acabado, p.estado, p.idioma, i.nombre, UPPER(i.set_code), i.collector, i.scryfall_id FROM copia p "
            "JOIN coleccion k ON k.id=p.coleccion_id JOIN impresion i ON i.gathers_id=p.impresion_id WHERE (? IS NULL OR k.id=?) AND i.juego='mtg' "
            "ORDER BY k.nombre COLLATE NOCASE, i.nombre COLLATE NOCASE, i.set_code, i.collector, p.acabado, p.estado, p.idioma", (coleccion, coleccion)):
        w.writerow([_neutro(k), q, a, e, idi, _neutro(nom), s, num, sid if sid and UUID.fullmatch(sid) else "", "", ""])
    return "\ufeff" + out.getvalue()


def _mal(linea, msg): return ColeccionError(422, (f"línea {linea}: " if linea else "") + f"{msg}; no se ha cambiado nada", linea=linea)


def leer_csv(texto):
    """CSV propio -> [dict(linea, k, q, acabado, estado, idioma, nombre, s, num, sid, precio, moneda)]; None si es un CSV de GatheRs.
    Con o sin BOM, separado por ',' o ';'. La primera falta -> ColeccionError 422 con su línea."""
    texto = texto.removeprefix("\ufeff")
    primera = texto.split("\n", 1)[0].rstrip("\r")
    if primera.split(",") == inv.CABECERA: return None
    sep = ";" if primera == ";".join(CSV_CAB) else ","
    if primera != sep.join(CSV_CAB): raise _mal(1, f"cabecera esperada {','.join(CSV_CAB)} (o la de GatheRs, con destino)")
    lector = csv.reader(io.StringIO(texto), delimiter=sep); next(lector)
    filas = []
    try:
        for fila in lector:
            n = lector.line_num
            if not fila or fila == [""]: continue
            if len(filas) == CSV_MAX_FILAS: raise _mal(n, f"más de {CSV_MAX_FILAS} filas")
            if len(fila) != len(CSV_CAB): raise _mal(n, f"se esperaban {len(CSV_CAB)} columnas y hay {len(fila)}")
            k, q, a, e, idi, nom, s, num, sid, pc, mon = (x.strip() for x in fila)
            k, nom, sid, mon = _sin_neutro(k), _sin_neutro(nom), sid.lower(), mon.upper()
            if not re.fullmatch(r"[0-9]{1,5}", q) or not 1 <= int(q) <= MAX_CANT: raise _mal(n, f"cantidad debe ser un entero entre 1 y {MAX_CANT}")
            try: a, e, idi = lote(a or "normal", e, idi)
            except ColeccionError as x: raise _mal(n, x.msg) from None
            if sid and not UUID.fullmatch(sid): raise _mal(n, "scryfall_id no es un UUID")
            if s and not inv._SET.match(s) or num and not inv._NUM.match(num): raise _mal(n, "set o número no válidos")
            if not sid and not (s and num): raise _mal(n, "falta scryfall_id o set y número (no se resuelve solo por nombre)")
            if len(nom) > 200: raise _mal(n, "nombre de más de 200 caracteres")
            try: precio = centimos(pc)
            except ValueError: raise _mal(n, "precio_compra debe ser un número con hasta 2 decimales (1,50 o 1.50)") from None
            if (precio is None) != (not mon) or mon and mon not in MONEDAS: raise _mal(n, "precio_compra necesita moneda (EUR o USD) y al revés")
            filas.append(dict(linea=n, k=k, q=int(q), acabado=a, estado=e, idioma=idi, nombre=nom, s=s.lower(), num=num, sid=sid,
                              precio=precio, moneda=mon or None))
    except csv.Error as x: raise _mal(lector.line_num, f"CSV mal formado ({x})") from None
    return filas


def _resolver(c, s, num, sid):
    """Impresión ya conocida por scryfall_id o set+número (la de GatheRs/semilla, o 'sf:<id>' desde la caché de Scryfall); None si no."""
    if sid:
        r = c.execute("SELECT gathers_id FROM impresion WHERE scryfall_id=?", (sid,)).fetchone()
        if r: return r[0]
        return impresion_de_scryfall(c, sid) if c.execute("SELECT 1 FROM carta_scryfall WHERE scryfall_id=?", (sid,)).fetchone() else None
    r = c.execute("SELECT gathers_id FROM impresion WHERE juego='mtg' AND set_code=? AND collector=?", (s, num)).fetchone()
    if r: return r[0]
    r = c.execute("SELECT scryfall_id FROM carta_scryfall WHERE set_code=? AND collector=?", (s, num)).fetchone()
    return impresion_de_scryfall(c, r[0]) if r and UUID.fullmatch(r[0]) else None


def importar_csv(c, cliente, texto, modo="anadir", destino=None, ip=None, simular=False):
    """Todo o nada. anadir suma a lo que haya; reemplazar vacía antes solo las colecciones del fichero (o destino). Las colecciones
    que falten se crean como propias; una de GatheRs no se toca (422). Carta: scryfall_id -> set+número local -> /cards/collection.
    Una fila con precio_compra deja además una compra (a ese precio por unidad). Con destino de Riftbound, el CSV de colección de
    Riftbound (misma cabecera que el de GatheRs) va a riftbound.importar, el único con vista previa (simular)."""
    if modo not in ("anadir", "reemplazar"): raise ColeccionError(422, "modo debe ser anadir o reemplazar")
    dest = _coleccion(c, destino) if destino is not None else None
    if dest and dest["juego"] == "riftbound":   # parse_csv comprueba la cabecera
        from .juegos import riftbound as rb   # aquí: riftbound importa este módulo
        return rb.importar(c, texto, dest, modo, simular, ip)
    if simular: raise ColeccionError(422, "la vista previa solo está para Riftbound")
    if dest and dest["juego"] != "mtg": raise _mal(1, "esa colección no es de Magic")
    filas = leer_csv(texto)
    if filas is None:
        if "RiftboundSQLite" in texto: raise _mal(1, "este CSV es de Riftbound: impórtalo en una colección de Riftbound")
        if dest is None: raise _mal(1, "un CSV de GatheRs necesita destino: la colección propia donde entra")
        try: gat = inv.parse_csv(texto)
        except inv.CsvInvalido as e: raise _mal(e.linea, e.msg) from None
        filas = [dict(linea=0, k=dest["nombre"], q=q, acabado=a, estado="", idioma="", nombre="", s=s, num=num, sid="", precio=None, moneda=None)
                 for s, num, qn, qf in gat for a, q in (("normal", qn), ("foil", qf)) if q]
    if not filas: raise _mal(1, "el CSV no tiene filas")
    # colecciones: destino, o las del fichero por nombre (las que falten se crearán)
    ids, nuevas = {}, []
    for f in filas:
        n, k = f["linea"], f["k"]
        if dest: ids[k] = dest["id"]; continue
        if k in ids or k in nuevas: continue
        if not NOMBRE.fullmatch(k): raise _mal(n, "la colección debe tener entre 1 y 60 caracteres, sin caracteres de control")
        r = c.execute("SELECT id, origen, juego FROM coleccion WHERE nombre=?", (k,)).fetchone()
        if r and r["origen"] != "propia": raise _mal(n, f"«{k}» es una colección de GatheRs (solo lectura)")
        if r and r["juego"] != "mtg": raise _mal(n, f"«{k}» es una colección de otro juego")
        if r: ids[k] = r["id"]
        else: nuevas.append(k)
    if nuevas and c.execute("SELECT COUNT(*) FROM coleccion").fetchone()[0] + len(nuevas) > MAX_COLECCIONES:
        raise _mal(0, f"como mucho {MAX_COLECCIONES} colecciones")
    # cartas: primero lo local; lo que falte, a Scryfall en lotes
    imp = {(f["s"], f["num"], f["sid"]): None for f in filas}
    imp = {x: _resolver(c, *x) for x in imp}
    faltan = [x for x, v in imp.items() if v is None]
    sin_red = None
    if len(faltan) > CSV_MAX_RED: raise _mal(0, f"{len(faltan)} cartas que Fortuna no conoce (máximo {CSV_MAX_RED} por importación): importa por partes")
    if faltan:
        try: sf.guardar(c, cliente.coleccion([{"id": sid} if sid else {"set": s, "collector_number": num} for s, num, sid in faltan])[0])
        except sf.ScryfallNoDisponible as e: sin_red = str(e)
        imp |= {x: _resolver(c, *x) for x in faltan}
    acc, compras = {}, []
    for f in filas:
        n, i = f["linea"], imp[(f["s"], f["num"], f["sid"])]
        if i is None: raise _mal(n, f"no se encuentra la carta {f['sid'] or f['s'].upper() + ' ' + f['num']}" + (f" (Scryfall no disponible: {sin_red})" if sin_red else ""))
        real = c.execute("SELECT nombre, set_code, collector, juego FROM impresion WHERE gathers_id=?", (i,)).fetchone()
        if real["juego"] != "mtg": raise _mal(n, "esa impresión no es de Magic")
        if f["sid"] and f["s"] and (f["s"], f["num"]) != (real["set_code"], real["collector"]):
            raise _mal(n, f"scryfall_id es de {real['set_code'].upper()} {real['collector']}, no de {f['s'].upper()} {f['num']}")
        nom = f["nombre"]
        if nom and db.sin_tildes(nom) not in [db.sin_tildes(real["nombre"])] + [db.sin_tildes(x) for x in real["nombre"].split(" // ")]:
            raise _mal(n, f"el nombre «{nom}» no cuadra con la carta ({real['nombre']})")
        a = acc.setdefault((f["k"], i, f["acabado"], f["estado"], f["idioma"]), [0, n]); a[0] += f["q"]; a[1] = n
        if f["precio"] is not None: compras.append((f["k"], i, f["acabado"], f["q"], f["precio"], f["moneda"]))
    for (k, i, a, e, idi), (q, n) in acc.items():
        previa = 0 if modo == "reemplazar" or k not in ids else (c.execute(
            "SELECT cantidad FROM copia WHERE coleccion_id=? AND impresion_id=? AND acabado=? AND estado=? AND idioma=?", (ids[k], i, a, e, idi)).fetchone() or (0,))[0]
        if previa + q > MAX_CANT: raise _mal(n, f"como mucho {MAX_CANT} copias por lote")
    t = db.ahora()
    try:
        with c:
            for k in nuevas: ids[k] = c.execute("INSERT INTO coleccion(nombre,origen,creado) VALUES (?,'propia',?)", (k, t)).lastrowid
            if modo == "reemplazar": c.executemany("DELETE FROM copia WHERE coleccion_id=?", [(x,) for x in set(ids.values())])
            c.executemany("INSERT INTO copia VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(coleccion_id,impresion_id,acabado,estado,idioma) DO UPDATE SET "
                          "cantidad=cantidad+excluded.cantidad, cambiado=excluded.cambiado",
                          [(ids[k], i, a, e, idi, q, t, t) for (k, i, a, e, idi), (q, _) in acc.items()])
            c.executemany("INSERT INTO compra(coleccion_id,impresion_id,acabado,cantidad,precio_unidad,moneda,fecha,origen) VALUES (?,?,?,?,?,?,?,'csv')",
                          [(ids[k], i, a, q, pr, mon, t[:10]) for k, i, a, q, pr, mon in compras])
            copias = sum(q for q, _ in acc.values())
            db.auditar(c, ip, "copias_importadas", f"{modo}: {len(acc)} lotes, {copias} copias en {len(set(ids.values()))} colecciones"
                       + (f", {len(compras)} compras" if compras else "") + (f"; nuevas: {', '.join(nuevas)}" if nuevas else ""))
    except sqlite3.IntegrityError as e: raise ColeccionError(422, f"no se aplica: {e}; no se ha cambiado nada", linea=0) from None
    return dict(filas=len(acc), copias=copias, compras=len(compras), aviso=f"colecciones nuevas: {', '.join(nuevas)}" if nuevas else None)
