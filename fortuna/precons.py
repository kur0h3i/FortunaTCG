"""Ficha de un precon: líneas por zona, lo que ya tienes, y legalidad por formato (Scryfall, por scryfallId)."""
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from . import consistencia as cs, juegos, db, disponibilidad as disp, indice, inventario as inv, mazos as mz, mtgjson as mj, scryfall as sf, vistas

# formato -> (tamaño mínimo, exacto?). Los de 60 aceptan 60 o más; Commander, 100 exactos; Brawl y Oathbreaker, 60 exactos.
TAMANO = {k: (v[1], v[2]) for k, v in cs.FORMATOS.items()}
UMBRAL_YA_LO_TIENES = 0.8


def _datos_scryfall(c, sids):
    """sid -> datos (dict) de carta_scryfall si están frescos (<7 días)."""
    limite = (datetime.now(timezone.utc) - sf.CADUCA).isoformat(timespec="seconds"); out = {}
    for sid in sids:
        r = c.execute("SELECT datos, obtenido FROM carta_scryfall WHERE scryfall_id=?", (sid,)).fetchone()
        if r and r["obtenido"] >= limite: out[sid] = json.loads(r["datos"])
    return out


def resolver_scryfall(c, cliente_sf, sids):
    """(datos por sid, aviso|None). Solo pide lo que falta o caducó; si Scryfall falla, devuelve lo que haya en caché."""
    sids = sorted(set(sids)); datos = _datos_scryfall(c, sids)
    faltan = [s for s in sids if s not in datos]
    if not faltan: return datos, None
    try:
        cartas, _ = cliente_sf.coleccion([{"id": s} for s in faltan])
    except sf.ScryfallNoDisponible as e:
        return datos, f"Scryfall no disponible ({e}): sin legalidad y con nombres sin verificar; reintenta"
    sf.guardar(c, cartas)
    return _datos_scryfall(c, sids), None


def legalidad(lineas, datos):
    """Formatos en los que TODAS las cartas no básicas del mazo (comandante + principal) son legales y el tamaño encaja."""
    jugables = [x for x in lineas if x["zona"] != "side"]
    total = sum(x["n"] for x in jugables)
    por_formato = {}
    for k, (minimo, exacto) in TAMANO.items():
        if (total != minimo) if exacto else (total < minimo): continue
        malas = sorted({x["nombre"] for x in jugables if x["nombre"] not in disp.BAS and (datos.get(x["sid"]) or {}).get("lg", {}).get(k) != "legal"})
        por_formato[k] = malas
    return dict(legal_en=[k for k, v in por_formato.items() if not v], bloqueantes=por_formato)


def ficha(c, file_name, cliente_mtg, cliente_sf, nombres_coleccion):
    """Descarga el mazo si no está indexado. MtgjsonError si no se puede. nombres_coleccion: {id: nombre} (puede estar vacío)."""
    p = c.execute("SELECT * FROM precon WHERE file_name=?", (file_name,)).fetchone()
    if not p: return None
    d = c.execute("SELECT * FROM precon_detalle WHERE file_name=?", (file_name,)).fetchone()
    if not d:
        indice.indexar_uno(c, cliente_mtg, file_name)
        d = c.execute("SELECT * FROM precon_detalle WHERE file_name=?", (file_name,)).fetchone()
    cartas = json.loads(d["cartas"])
    datos, aviso = resolver_scryfall(c, cliente_sf, [x["sid"] for x in cartas if x["sid"]])
    own = inv.own(c)
    exactas = {(r[0], r[1]) for r in c.execute("SELECT DISTINCT i.set_code, i.collector FROM fila_coleccion f JOIN impresion i ON i.gathers_id=f.impresion_id WHERE f.cantidad+f.foil>0")}
    donde = defaultdict(list)
    for r in c.execute("SELECT i.nombre n, f.coleccion_id cid, SUM(f.cantidad+f.foil) q FROM fila_coleccion f JOIN impresion i ON i.gathers_id=f.impresion_id "
                       "GROUP BY i.nombre, f.coleccion_id HAVING q>0 ORDER BY q DESC"):
        donde[r["n"]].append(dict(id=r["cid"], nombre=nombres_coleccion.get(r["cid"], r["cid"]), copias=r["q"]))
    lineas = []
    for x in cartas:
        sc = datos.get(x["sid"]) if x["sid"] else None
        nombre = sc["name"] if sc else x["nombre"]
        lineas.append(dict(zona=x["z"], nombre=nombre, mc=(sc or {}).get("mc", ""), tl=(sc or {}).get("tl", ""), ci=(sc or {}).get("ci", ""), img=(sc or {}).get("img") if juegos.imagenes("mtg") else None, nombre_mtgjson=x["nombre"], n=x["n"], uuid=x["uuid"], sid=x["sid"], set=x["set"], num=x["num"],
                           foil=x["foil"], etched=x.get("etched", False), fin=x["fin"], verificado=sc is not None, basica=nombre in disp.BAS,
                           tengo=own.get(nombre, 0), exacta=(x["set"], x["num"]) in exactas, colecciones=donde.get(nombre, [])))
    # resumen sobre cartas no básicas del mazo jugable (comandante + principal), por nombre
    necesito = defaultdict(int); exacta = defaultdict(bool)
    for x in lineas:
        if x["zona"] != "side" and not x["basica"]: necesito[x["nombre"]] += x["n"]; exacta[x["nombre"]] |= x["exacta"]
    total = sum(necesito.values()); cubiertas = sum(min(q, own.get(n, 0)) for n, q in necesito.items())
    otras = sum(min(q, own.get(n, 0)) for n, q in necesito.items() if not exacta[n])
    ya = bool(total) and cubiertas / total > UMBRAL_YA_LO_TIENES
    ids = mazos_de(c, file_name)
    return dict(file_name=file_name, nombre=p["nombre"], code=p["code"], tipo=p["tipo"], lanzamiento=p["lanzamiento"], comandantes=json.loads(d["comandantes"]),
                total=d["total"], lineas=lineas, aviso_scryfall=aviso, sin_verificar=sum(not x["verificado"] for x in lineas),
                legalidad=None if aviso and not datos else legalidad(lineas, datos),
                resumen=dict(no_basicas=total, tengo=cubiertas, con_otras_impresiones=otras,
                             texto=f"Ya tienes {cubiertas} de {total} cartas ({otras} con otras impresiones)", ya_lo_tienes=ya,
                             aviso="Parece que ya lo tienes: añadirlo a Precons duplicaría copias" if ya else None),
                mazos_creados=ids)


def mazos_de(c, file_name):
    """Ids de los mazos creados desde ESTE fichero: precon-<f> o precon-<f>-<n>, y además con precon.file igual (otro fichero con prefijo común no cuenta)."""
    base = "precon-" + file_name
    return [r[0] for r in c.execute("SELECT id FROM mazo WHERE (id=? OR id GLOB ?) AND json_extract(registro,'$.precon.file')=? ORDER BY id", (base, base + "-[0-9]*", file_name))]


class ErrorCrear(Exception):
    def __init__(self, codigo, msg, **extra): super().__init__(msg); self.codigo, self.msg, self.extra = codigo, msg, extra


FORMATOS = tuple(TAMANO) + ("otro",)


def id_libre(c, file_name, otra_copia):
    """precon-<file_name>, o -2, -3... si es otra copia. ErrorCrear 409 si ya existe y no se pidió otra copia."""
    base = "precon-" + file_name
    existentes = mazos_de(c, file_name)
    if existentes and not otra_copia: raise ErrorCrear(409, "ya creaste este precon en Fortuna; marca «es otra copia» si quieres otro", ya_creado=existentes)
    libre = lambda i: not c.execute("SELECT 1 FROM mazo WHERE id=?", (i,)).fetchone()    # el id es único aunque lo ocupe otro fichero
    if libre(base): return base
    n = 2
    while not libre(f"{base}-{n}"): n += 1
    return f"{base}-{n}"


def validar_formato(f, formato):
    L = f["legalidad"]
    if formato not in FORMATOS: raise ErrorCrear(422, "formato no válido")
    if formato != "otro" and L is not None and formato not in L["legal_en"]: raise ErrorCrear(422, f"no es legal ni encaja en {FMT_NOMBRE[formato]}; elige otro formato")


def crear_mazo(c, f, formato, marcar_construido=False, confirmar=False, otra_copia=False, mazo_id=None, ip=None):
    """Crea el mazo local desde la ficha (nombres canónicos de Scryfall) en UNA transacción. Idempotente por id: si mazo_id
    ya existe lo devuelve. Con marcar_construido sigue el camino de /construido: si hay cartas disputadas y no hay `confirmar`,
    deshace todo y lanza 409 con ellas (el mazo no queda a medias)."""
    validar_formato(f, formato)
    if mazo_id and c.execute("SELECT 1 FROM mazo WHERE id=?", (mazo_id,)).fetchone(): return vistas.ficha_mazo(c, mazo_id)
    mid = mazo_id or id_libre(c, f["file_name"], otra_copia)
    jug = [x for x in f["lineas"] if x["zona"] != "side"]
    com = [x for x in jug if x["zona"] == "commander"]; main = [x for x in jug if x["zona"] == "main"]
    txt = ("Commander\n" + "\n".join(f"{x['n']} {x['nombre']}" for x in com) + "\n\n" if com else "") + "Deck\n" + "\n".join(f"{x['n']} {x['nombre']}" for x in main)
    colores = "".join(k for k in "WUBRG" if any(k in x["ci"] for x in jug))
    por_nombre = {}
    for x in main: por_nombre.setdefault(x["nombre"], [0, x["mc"], x["set"].upper()])[0] += x["n"]
    reg = dict(t=f["nombre"], c=colores, th=f"{f['tipo']} · {f['code']}", cmd=com[0]["nombre"] if com else None, txt=txt, n=sum(x["n"] for x in jug),
               L=sum(x["n"] for x in jug if "Land" in x["tl"]) or None, cr=sum(x["n"] for x in jug if "Creature" in x["tl"]) or None,
               pl=f"Precon de mtgjson.com: {f['nombre']} ({f['tipo']}, {f['code']}). Fortuna no calcula índice ni guía para los precons.",
               g=[dict(h="Mazo", n=sum(v[0] for v in por_nombre.values()), i=[[v[0], n, v[1], v[2]] for n, v in sorted(por_nombre.items())])],
               precon=dict(file=f["file_name"], code=f["code"], tipo=f["tipo"], fmt=formato, sin_verificar=f["sin_verificar"]),
               sb=[[x["n"], x["nombre"]] for x in f["lineas"] if x["zona"] == "side"])
    try:
        with c:
            mz._insertar(c, mid, "com" if formato == "com" else "mod" if formato == "mod" else "otro", reg, "precon")
            if marcar_construido:
                _, disputa, tit = vistas.disputadas(c, mid)
                if disputa and not confirmar: raise ErrorCrear(409, "hay cartas en conflicto", disputadas=disputa, titulos=tit)
                c.execute("UPDATE mazo SET construido=1, construido_en=? WHERE id=?", (db.ahora(), mid))
            db.auditar(c, ip, "precon_mazo_creado", f"{mid} desde {f['file_name']} formato={formato} construido={int(marcar_construido)}")
    except ErrorCrear: raise
    return vistas.ficha_mazo(c, mid)


FMT_NOMBRE = {k: v[0] for k, v in cs.FORMATOS.items()}
