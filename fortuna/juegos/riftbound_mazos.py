"""Riftbound, mazos (R2/R3 y R5): los precons oficiales de datos/riftbound_precons.json comparados con la colección (y «Tengo este mazo»: anadir), y un
generador puro sobre las cartas que tienes. Todo por la clave de propiedad (nombre sin variante); las runas básicas no se poseen."""
import hashlib, json, re
from collections import Counter
from .. import coleccion as col, db, disponibilidad as disp, mazos as mz
from ..db import DATOS
from . import riftbound as rb

ZONAS = ("leyenda", "mazo", "campos", "runas")


def _id(nombre): return re.sub(r"[^a-z0-9]+", "-", nombre.lower()).strip("-")


def cargar(ruta=None) -> list:
    """El JSON curado tal cual; si falta o no se puede leer, lista vacía (la pantalla lo dice, no rompe)."""
    try: return json.loads((ruta or DATOS / "riftbound_precons.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return []


def catalogo(c) -> dict:
    """riftbound_id -> (impresión elegida, datos). Con varias del mismo riftbound_id, la base que dice rb._elegir (y si aún quedan varias,
    la que tiene tcgplayer_id)."""
    por = {}
    for g, nom, tcg, d in c.execute("SELECT i.gathers_id, i.nombre, i.tcgplayer_id, e.datos FROM impresion i JOIN carta_ext e "
                                    "ON e.juego='riftbound' AND e.ext_id=i.ext_id WHERE i.juego='riftbound' ORDER BY i.gathers_id"):
        d = json.loads(d)
        if d.get("rid"): por.setdefault(d["rid"], []).append(dict(g=g, nombre=nom, tcg=tcg, rid=d["rid"], alt=d.get("alt") is True, sig=d.get("sig") is True, suf="", d=d))
    out = {}
    for rid, cand in por.items():
        r = rb._elegir(cand, "") or cand
        x = next((y for y in r if y["tcg"]), r[0])
        out[rid] = (x["g"], x["d"])
    return out


def lineas(p) -> list:
    """Un precon del JSON -> [(zona, copias, riftbound_id)]. Formatos: main40 | campeon_opciones + main_resto; campo (1) | campos (3)."""
    out = [("leyenda", 1, p["leyenda"])]
    out += [("mazo", n, r) for n, r in p.get("main40", []) + p.get("campeon_opciones", []) + p.get("main_resto", [])]
    out += [("campos", 1, r) for r in ([p["campo"]] if p.get("campo") else p.get("campos", []))]
    return out + [("runas", n, r) for n, r in p.get("runas", [])]


def ficha(p, cat, own, img=True, construidos=()) -> dict:
    """El precon resuelto contra el catálogo local y comparado con own (Counter por clave), sin las copias que ya usan tus mazos de
    Riftbound construidos (construidos: [disp.Mazo]). Un id que no está en el catálogo sale como aviso y como carta que falta; validar()
    solo da errores si no falta ninguna (si no, dirían lo mismo otra vez)."""
    ls, avisos, cartas = [], [], Counter()
    for z, n, rid in lineas(p):
        g, d = cat.get(rid, (None, None))
        nom = d["name"] if d else rid
        k = rb.clave_propiedad(nom)
        basica = k in rb.basicas
        if d is None: avisos.append(f"{rid}: no está en el catálogo local de Riftbound (actualízalo con «Actualizar precios»)")
        if not basica: cartas[k] += n
        ls.append(dict(zona=z, n=n, rid=rid, nombre=nom, clave=k, impresion_id=g, basica=basica, t=(d or {}).get("t"), en=(d or {}).get("en"),
                       img=(d or {}).get("img") if img else None, tengo=own.get(k, 0)))
    v = rb.validar([(x["n"], cat[x["rid"]][1]) for x in ls if x["rid"] in cat]) if not avisos else dict(errores=[], avisos=[])
    if p.get("campo"):   # Proving Grounds: el producto trae 1 campo de batalla; no es un error del mazo
        v["errores"] = [e for e in v["errores"] if not e.startswith("tiene que haber 3 campos")]
        v["avisos"].append("mazo de producto: trae 1 campo de batalla; para un mazo de torneo hacen falta 3 distintos")
    e = disp.calcular(own, list(construidos) + [disp.Mazo(_id(p["mazo"]), dict(cartas))], basicas=rb.basicas).estados[_id(p["mazo"])]
    total = sum(cartas.values()); falta = sum(x["necesito"] - x["libres"] for x in e.falta)
    ley = ls[0]
    return dict(id=_id(p["mazo"]), nombre=p["mazo"], leyenda=ley["nombre"], img=ley["img"], lineas=ls, estado=e.estado, falta=e.falta,
                elegibles=p.get("campeon_elegible", []), errores=v["errores"], avisos=avisos + v["avisos"],
                resumen=dict(total=total, tengo=total - falta, texto=f"Tienes {total - falta} de {total} cartas (las runas no cuentan: son ilimitadas)"))


TIPOS_RB = (("Unit", "Unidades"), ("Spell", "Hechizos"), ("Gear", "Equipo"))


def resumen(ls, cat) -> dict:
    """«Resumen del mazo» de Riftbound (sin «poder»: no hay brackets ni calculadoras oficiales): curva de energía (0..7+) y media del mazo
    principal, proporción de tipos, cuántas cartas distintas van a 1, 2 o 3 copias, unidades con might ≥ 4 y dominios del mazo frente a runas."""
    mazo = [(x, cat.get(x["rid"], (None, {}))[1]) for x in ls if x["zona"] == "mazo"]
    curva, tipos, por, dom, runas = [0] * 8, Counter(), Counter(), Counter(), Counter()
    for x, d in mazo:
        if d.get("en") is not None: curva[min(int(d["en"]), 7)] += x["n"]
        tipos[d.get("t") or "?"] += x["n"]; por[x["clave"]] += x["n"]
        for k in d.get("dom") or []: dom[k] += x["n"]
    for x in ls:
        if x["zona"] == "runas":
            for k in cat.get(x["rid"], (None, {}))[1].get("dom") or []: runas[k] += x["n"]
    con = sum(curva)
    return dict(curva=curva, media=round(sum(i * q for i, q in enumerate(curva)) / con, 2) if con else None, cartas=sum(x["n"] for x, _ in mazo),
                tipos=[[et, tipos.pop(t, 0)] for t, et in TIPOS_RB] + ([["Otras", sum(tipos.values())]] if sum(tipos.values()) else []),
                copias={str(k): sum(1 for q in por.values() if min(q, 3) == k) for k in (1, 2, 3)},
                might=sum(x["n"] for x, d in mazo if d.get("t") == "Unit" and (d.get("mi") or 0) >= 4),
                dominios=[dict(dominio=k, cartas=dom.get(k, 0), runas=runas.get(k, 0)) for k in sorted(set(dom) | set(runas), key=lambda k: (-dom.get(k, 0), k))])


def _uso(c):
    """own de Riftbound, sus mazos construidos y lo libre (disp.calcular con las runas como básicas), como en Magic."""
    from .. import vistas   # aquí dentro: vistas importa este módulo
    own, mazos, res, _, _ = vistas.conjunto(c, "riftbound")
    return own, [m for m in mazos if m.construido], res


def lista(c, img=True, ruta=None) -> list:
    """Cada precon con lo que tienes libre y, si ya lo guardaste como mazo, su id (mazo) y si está construido (montado)."""
    cat, (own, hechos, _) = catalogo(c), _uso(c)
    hay = dict(c.execute("SELECT id, construido FROM mazo WHERE juego='riftbound'").fetchall())
    return [dict(f, mazo=MAZO + f["id"] if MAZO + f["id"] in hay else None, montado=bool(hay.get(MAZO + f["id"])))
            for f in (ficha(p, cat, own, img, hechos) for p in cargar(ruta))]


MAZO = "rb-"   # id del mazo guardado desde un precon: rb-<id del precon>


def guardar(c, id_, ip=None, ruta=None) -> str:
    """«Guardar como posible mazo»: el precon pasa a ser un mazo de Riftbound (juego riftbound, origen precon, formato std) que se puede
    marcar como construido. mazo_carta lleva las copias por clave de propiedad (las 4 zonas; la Leyenda con es_comandante=1) y el
    registro, el precon tal cual (registro['rb']) para pintar las zonas y validarlo. Si ya existe, no toca nada. Todo o nada: con algún
    id sin impresión en el catálogo no se guarda nada (422). Devuelve el id del mazo."""
    p = next((p for p in cargar(ruta) if _id(p["mazo"]) == id_), None)
    if p is None: raise col.ColeccionError(404, "no existe ese precon")
    return _guardar(c, p, MAZO + id_, "precon", ip, f"desde el precon {p['mazo']}")


def _guardar(c, p, id_mazo, origen, ip, nota) -> str:
    cat, cartas = catalogo(c), {}
    if faltan := sorted({rid for _, _, rid in lineas(p) if rid not in cat}):
        raise col.ColeccionError(422, f"{len(faltan)} cartas sin impresión en el catálogo local (actualízalo con «Actualizar precios»); "
                                      "no se ha guardado nada", sin_resolver=faltan)
    for z, q, rid in lineas(p):
        e = cartas.setdefault(rb.clave_propiedad(cat[rid][1]["name"]), [0, 0]); e[0] += q; e[1] |= int(z == "leyenda")
    ley = rb.clave_propiedad(cat[p["leyenda"]][1]["name"])
    with c:
        if mz._insertar(c, id_mazo, "std", dict(t=p["mazo"], th="Leyenda: " + ley, cmd=ley, rb=p), origen, juego="riftbound", cartas=cartas):
            db.auditar(c, ip, "mazo_riftbound", f"{id_mazo} {nota}")
    return id_mazo


GENERADO = "rbg-"   # id de una propuesta guardada: rbg-<huella de sus cartas> (la misma propuesta dos veces, un solo mazo)


def guardar_generado(c, ip=None, todas=False, leyenda=None, dominios=(), sin_tener=False) -> str:
    """«Guardar como posible mazo» de la propuesta del generador (con las mismas opciones): la misma forma que un precon (registro['rb']),
    origen 'generado'. Solo una propuesta completa y con todas sus cartas en el catálogo (409/422 si no). Devuelve el id del mazo."""
    g = generar_desde(c, img=False, todas=todas, leyenda=leyenda, dominios=dominios, sin_tener=sin_tener)
    if not g["completo"]: raise col.ColeccionError(409, "solo se guarda una propuesta completa: " + "; ".join(g["falta"] + g["errores"]))
    runa = {d.get("dom", [None])[0]: rid for rid, (_, d) in sorted(catalogo(c).items()) if d.get("t") == "Rune" and len(d.get("dom") or []) == 1}
    for x in g["lineas"]:   # una runa que no tienes sale sin ficha («Fury Rune»): la del catálogo de ese dominio
        if not x.get("rid") and x["zona"] == "runas": x["rid"] = runa.get(x["nombre"].removesuffix(" Rune"))
    if faltan := sorted({x["nombre"] for x in g["lineas"] if not x.get("rid")}):
        raise col.ColeccionError(422, f"{len(faltan)} cartas sin impresión en el catálogo local; no se ha guardado nada", sin_resolver=faltan)
    z = {k: [x for x in g["lineas"] if x["zona"] == k] for k in ZONAS}
    p = dict(mazo=f"{g['leyenda']} (generado)", leyenda=z["leyenda"][0]["rid"], main40=[[x["n"], x["rid"]] for x in z["mazo"]],
             campos=[x["rid"] for x in z["campos"]], runas=[[x["n"], x["rid"]] for x in z["runas"]])
    huella = hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest()[:10]
    return _guardar(c, p, GENERADO + huella, "generado", ip, "desde el generador")


def anadir(c, id_, coleccion_id, ip=None, ruta=None, montar=False) -> dict:
    """«Tengo este mazo»: TODAS sus cartas (Leyenda, mazo, campos y también las 12 runas, que son cartas físicas del producto) se suman,
    acabado normal, a una colección propia de Riftbound, con la impresión que elige catalogo(). Todo o nada: con algún id sin impresión
    no se añade nada y el error lleva la lista (sin_resolver). montar=True (tener el precon = tenerlo montado): además lo guarda en Mis
    mazos marcado como construido y devuelve su id en mazo (si lo borraste, se vuelve a crear: los precons no dejan lápida)."""
    p = next((p for p in cargar(ruta) if _id(p["mazo"]) == id_), None)
    if p is None: raise col.ColeccionError(404, "no existe ese precon")
    cat, n, faltan = catalogo(c), Counter(), []
    for _, q, rid in lineas(p):
        if rid in cat: n[cat[rid][0]] += q
        elif rid not in faltan: faltan.append(rid)
    if faltan: raise col.ColeccionError(422, f"{len(faltan)} cartas sin impresión en el catálogo local (actualízalo con «Actualizar precios»); "
                                             "no se ha añadido nada", sin_resolver=faltan)
    r = col.sumar_lotes(c, coleccion_id, dict(n), ip, f"precon de Riftbound: {p['mazo']}")
    if not montar: return r
    # después de sumar: lo que puede fallar (colección, topes, catálogo) ya se comprobó, así que guardar y marcar no deja nada a medias.
    # Sin aviso de conflicto: las copias recién sumadas cubren justo este mazo, no quitan libres a ningún otro.
    m = _guardar(c, p, MAZO + id_, "precon", ip, f"desde el precon {p['mazo']}")
    with c: c.execute("UPDATE mazo SET guardado=1, construido=1, construido_en=COALESCE(construido_en, ?) WHERE id=?", (db.ahora(), m))
    return dict(r, mazo=m)


# ---------- R5: generador ----------
JUGABLES = ("Unit", "Spell", "Gear")
CURVA = ((2, 14), (3, 10), (4, 8), (99, 8))   # energía hasta N -> cuántas cartas: 14 + 10 + 8 + 8 = 40 (heurística, no competitiva)


def _tramo(d):
    en = d.get("en") if d.get("en") is not None else 3   # sin coste en el catálogo: a media curva
    return next(i for i, (tope, _) in enumerate(CURVA) if en <= tope)


def _con_dominios(d, ds) -> bool:
    """Filtro «Dominios» de Generar: con uno, las Leyendas que lo tienen; con dos o más, las que solo usan los elegidos."""
    dom = set(d.get("dom") or [])
    return not ds or (set(ds) <= dom if len(ds) == 1 else dom <= set(ds))


def generar(libres, fichas, ocupadas=(), leyenda=None, dominios=(), tengo=None) -> dict:
    """Función pura. libres: {clave: copias libres}; fichas: {clave: datos de carta_ext}. Elige la Leyenda (la pedida, por su clave, o la
    que tiene más cartas jugables en sus dominios entre las que pasan el filtro de dominios), su Campeón, rellena 40 por la curva (≤3
    copias, solo dominios de la Leyenda o incoloras), 12 runas repartidas por lo que pide el mazo y 3 campos de batalla distintos. tengo:
    {clave: copias que tienes de verdad} cuando libres incluye cartas que no tienes: se prefieren las tuyas y lo demás sale en `faltan`.
    Si no alcanza, devuelve lo que hay y `falta`, sin inventar cartas."""
    tengo = libres if tengo is None else tengo
    pool = {k: (min(n, rb.COPIAS), fichas[k]) for k, n in libres.items() if n > 0 and k in fichas}
    def dentro(d, dom): return set(d.get("dom") or []) - {"Colorless"} <= dom
    def jugables(ley):
        dom = set(ley.get("dom") or [])
        return {k: (n, d) for k, (n, d) in pool.items() if d.get("t") in JUGABLES and dentro(d, dom)
                and ("Signature" not in (d.get("st") or "") or rb._campeon(d) == rb._campeon(ley))}
    leyendas = sorted((d for k, (n, d) in pool.items() if d.get("t") == "Legend" and (k == leyenda if leyenda else _con_dominios(d, dominios))), key=lambda d: d["name"])
    vacia = dict(completo=False, leyenda=None, campeon=None, errores=[], avisos=[], total=0, lineas=[], faltan=[])
    if leyenda and not leyendas:
        nom = (fichas.get(leyenda) or {}).get("name", leyenda)
        return dict(vacia, falta=[f"la Leyenda {nom}: " + ("está usada en un mazo construido; desmárcalo o marca «Contar también las cartas de mazos construidos»"
                                                       if leyenda in ocupadas else "no la tienes; marca «Incluir cartas que no tengo» para generar con ella")])
    if not leyendas and dominios:
        return dict(vacia, falta=["una Leyenda de " + " + ".join(dominios) + ": no tienes ninguna libre con esos dominios; quita el filtro o marca «Incluir cartas que no tengo»"])
    if not leyendas:   # ocupadas: Leyendas que tienes pero están en mazos construidos
        falta = (f"una Leyenda: tus Leyendas ({', '.join(ocupadas[:3])}{'…' if len(ocupadas) > 3 else ''}) están usadas en mazos construidos: "
                 "desmarca uno o genera con «Contar también las cartas de mazos construidos»") if ocupadas else "una Leyenda: no tienes ninguna"
        return dict(vacia, falta=[falta])
    ley = max(leyendas, key=lambda d: (tengo.get(rb.clave_propiedad(d["name"]), 0) > 0, sum(min(n, tengo.get(k, 0)) for k, (n, _) in jugables(d).items()),
                                       sum(n for n, _ in jugables(d).values())))
    jug, falta, elegido = jugables(ley), [], Counter()
    camp = sorted((k for k, (n, d) in jug.items() if "Champion" in (d.get("st") or "") and rb._campeon(d) == rb._campeon(ley)),
                  key=lambda k: (-min(jug[k][0], tengo.get(k, 0)), -jug[k][0], k))
    if camp: elegido[camp[0]] = jug[camp[0]][0]
    else: falta.append(f"el Campeón de {ley['name']}: una unidad Campeón con su nombre")
    orden = sorted(jug, key=lambda k: (-min(jug[k][0], tengo.get(k, 0)), -jug[k][0], k))   # primero las que tienes en más copias
    por_tramo = Counter(_tramo(jug[k][1]) for k in elegido for _ in range(elegido[k]))
    for i, (_, cupo) in enumerate(CURVA):
        for k in orden:
            if _tramo(jug[k][1]) != i or k in elegido: continue
            q = min(jug[k][0], cupo - por_tramo[i])
            if q <= 0: break
            elegido[k] += q; por_tramo[i] += q
    for k in sorted(jug, key=lambda k: (jug[k][1].get("en") or 0, k)):   # si un tramo se quedó corto, lo que sobre, de más barato a más caro
        if (resto := rb.MAZO_MIN - sum(elegido.values())) <= 0: break
        elegido[k] += min(jug[k][0] - elegido[k], resto)
    if (n := sum(elegido.values())) < rb.MAZO_MIN: falta.append(f"{rb.MAZO_MIN - n} cartas jugables de {', '.join(ley.get('dom') or [])} o incoloras")
    campos = sorted(k for k, (n, d) in pool.items() if d.get("t") == "Battlefield")[:rb.CAMPOS]
    if len(campos) < rb.CAMPOS: falta.append(f"{rb.CAMPOS - len(campos)} campos de batalla distintos")
    doms = list(ley.get("dom") or [])[:2]
    peso = Counter(x for k, q in elegido.items() for x in (jug[k][1].get("dom") or []) if x in doms for _ in range(q))
    runas = []
    if len(doms) == 2:
        a = min(8, max(4, round(rb.RUNAS * peso[doms[0]] / max(1, sum(peso.values()))))) if peso else rb.RUNAS // 2   # 6-6 a 8-4, como el primer
        runas = [(a, doms[0]), (rb.RUNAS - a, doms[1])]
    else: falta.append("una Leyenda con 2 dominios")
    ls = [("leyenda", 1, rb.clave_propiedad(ley["name"]), ley)] + [("mazo", q, k, jug[k][1]) for k, q in sorted(elegido.items()) if q]
    ls += [("campos", 1, k, pool[k][1]) for k in campos]
    ls += [("runas", n, d + " Rune", fichas.get(d + " Rune") or dict(name=d + " Rune", t="Rune", dom=[d], st="Basic")) for n, d in runas]
    v = rb.validar([(n, d) for _, n, _, d in ls])
    faltan = [f"{n - tengo.get(k, 0)}× {d.get('name') or k}" for z, n, k, d in ls if z != "runas" and tengo.get(k, 0) < n]
    return dict(completo=not falta and not v["errores"], leyenda=ley["name"], campeon=camp[0] if camp else None, falta=falta,
                errores=v["errores"], avisos=v["avisos"], total=sum(elegido.values()), faltan=faltan,
                lineas=[dict(zona=z, n=n, nombre=d.get("name") or k, en=d.get("en"), img=d.get("img"), rid=d.get("rid"),
                             tengo=None if z == "runas" else tengo.get(k, 0), basica=z == "runas") for z, n, k, d in ls])


def generar_desde(c, img=True, todas=False, leyenda=None, dominios=(), sin_tener=False) -> dict:
    """generar() sobre tu colección de Riftbound: una ficha por clave (la primera impresión del catálogo que la tenga) y solo las copias
    libres (las de tus mazos de Riftbound construidos no), o todas las que tienes con todas=True; con sin_tener, cualquier carta del
    catálogo (3 copias), prefiriendo las tuyas. leyenda: riftbound_id de la Leyenda elegida; dominios: filtro de Leyendas si no se elige."""
    fichas = {}
    for k, d in c.execute("SELECT COALESCE(i.clave, i.nombre), e.datos FROM impresion i JOIN carta_ext e ON e.juego='riftbound' AND e.ext_id=i.ext_id "
                          "WHERE i.juego='riftbound' ORDER BY i.gathers_id"):
        fichas.setdefault(k, json.loads(d))
    clave = None
    if leyenda:
        d = catalogo(c).get(leyenda, (None, None))[1]
        if not d or d.get("t") != "Legend": raise col.ColeccionError(422, "elige una Leyenda del catálogo de Riftbound")
        clave = rb.clave_propiedad(d["name"])
    own, _, res = _uso(c)
    pool = dict(own if todas else res.libre)
    ocupadas = sorted(k for k, q in own.items() if q > 0 and res.libre.get(k, 0) <= 0 and (fichas.get(k) or {}).get("t") == "Legend")
    if todas: ocupadas = []
    tengo = {k: q for k, q in pool.items() if q > 0}
    if sin_tener: pool = {k: rb.COPIAS for k in fichas if k not in rb.basicas}
    r = generar({k: q for k, q in pool.items() if q > 0}, fichas, ocupadas, clave, tuple(dominios), tengo)
    if not img:
        for x in r["lineas"]: x["img"] = None
    return r
