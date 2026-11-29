"""Construye lo que la API entrega: estado de cada mazo, ficha de carta e inventario. Solo lectura sobre la BD."""
import json
from collections import Counter, defaultdict
from . import combos as cb, consistencia as cs, constructor, disponibilidad as disp, inventario as inv, juegos, mazos as mz, meta as mt, poder as pd, precios as pr
from .juegos import riftbound_mazos as rbm


def corto(titulo: str) -> str: return titulo.split(":")[0]


def conjunto(c, juego="mtg"):
    """own, mazos (disp.Mazo), resultado, filas de mazo y mapa nombre -> {SET: copias} (este, solo Magic), todo de UN juego: los
    mazos de otro juego no salen ni descuentan copias (sus cartas se cuentan por nombre o clave, que podrían coincidir)."""
    own = inv.own(c, juego)
    # una BD v2 (huella y migración la leen antes de migrar) no tiene mazo.juego: todo es de Magic
    j = "m.juego" if any(r[1] == "juego" for r in c.execute("PRAGMA table_info(mazo)")) else "'mtg'"
    filas = [dict(r, juego=juego) for r in c.execute(f"SELECT * FROM mazo m WHERE {j}=? ORDER BY id", (juego,))]
    cartas = defaultdict(dict)
    for r in c.execute(f"SELECT k.mazo_id,k.nombre,k.copias FROM mazo_carta k JOIN mazo m ON m.id=k.mazo_id WHERE {j}=?", (juego,)):
        cartas[r["mazo_id"]][r["nombre"]] = r["copias"]
    lista = [disp.Mazo(f["id"], cartas[f["id"]], bool(f["construido"])) for f in filas]
    sets = defaultdict(dict)
    for r in [] if juego != "mtg" else c.execute("SELECT i.nombre n, UPPER(i.set_code) s, SUM(f.cantidad+f.foil) q FROM fila_coleccion f "
                       "JOIN impresion i ON i.gathers_id=f.impresion_id GROUP BY i.nombre, i.set_code HAVING q>0"):
        sets[r["n"]][r["s"]] = r["q"]
    return own, lista, disp.calcular(own, lista, juegos.TODOS[juego].basicas), filas, sets


def _ok_total(m: disp.Mazo, res, own, bas=disp.BAS):
    """Cuenta todas las cartas; las básicas son ilimitadas y siempre cuentan como disponibles."""
    total = sum(m.cartas.values())
    basicas = sum(q for n, q in m.cartas.items() if n in bas)
    if m.construido:
        ok = sum(q for n, q in m.cartas.items() if n not in bas and own.get(n, 0) >= res.usado[n])
    else:
        ok = sum(min(q, max(0, res.libre.get(n, 0))) for n, q in m.cartas.items() if n not in bas)
    return ok + basicas, total


def resumen_mazo(f, m, res, own):
    reg = json.loads(f["registro"]); e = res.estados[f["id"]]
    ok, total = _ok_total(m, res, own, juegos.TODOS[f["juego"]].basicas)
    estado = "construido" if e.estado == "ok" else e.estado
    return dict(id=f["id"], t=f["titulo"], corto=corto(f["titulo"]), f=f["formato"], c=f["colores"] or "", th=f["tema"], o=f["origen"],
                cmd=f["comandante"], portada=reg.get("portada"), origen_t=reg.get("nombre_origen"), q=reg.get("q"), qe=f["origen"] == "generado", cr=reg.get("cr"), n=reg.get("n"),
                br=reg.get("br"), bracket=mz.frase_bracket(reg) if f["origen"] not in ("precon", "manual") and (reg.get("br") or f["formato"] == "com") else None,
                fmt=mz.formato_de(f, reg) if f["juego"] == "mtg" else reg.get("precon", {}).get("fmt"), sin_verificar=bool(reg.get("precon", {}).get("sin_verificar")),
                auto=bool(reg.get("auto")), opc=reg.get("opciones") if f["origen"] == "generado" else None, arq=reg.get("arq") if f["origen"] == "generado" else None, fav=bool(f["favorito"]), built=bool(f["construido"]), guardado=bool(f["guardado"]),
                estado=estado, ok=ok, total=total, nfalta=len(e.falta) or len(e.detalle),
                falta=e.falta if not m.construido else [dict(nombre=d["nombre"], necesito=m.cartas[d["nombre"]], tengo=d["tengo"], libres=0,
                                                              en_uso=d["usuarios"]) for d in e.detalle])


def lista(c, juego="mtg"):
    own, mazos, res, filas, _ = conjunto(c, juego)
    items = [resumen_mazo(f, m, res, own) for f, m in zip(filas, mazos) if f["guardado"] or f["origen"] == "generado"]
    ids = {i["id"] for i in items if i["f"] == "com"} if juego == "mtg" else set()
    jug = {f["id"]: _jugadas(f) or m.cartas for f, m in zip(filas, mazos) if f["id"] in ids}
    vis = {i["id"] for i in items}
    otros = {f["id"]: (_jugadas(f) or m.cartas, m.cartas) for f, m in zip(filas, mazos) if juego == "mtg" and f["id"] in vis}
    info = constructor._info(c, {n for p in [*jug.values(), *(t for _, t in otros.values())] for n in p})   # una consulta para poder y legalidad
    for i in items:
        # uno de comandante juega con su zona de mando: no se ofrece en otros formatos (100 cartas «caben» en Modern)
        if i["id"] in otros: i["legal"] = [] if i["fmt"] in cs.MANDO else [k for k in _legal_en(*otros[i["id"]], info) if k != i["fmt"]]
    if jug:   # poder y bracket sugerido de cada mazo de Commander, recalculados (una consulta, sin guardar): los datos de Scryfall cambian
        ix = cb.indice(cb.ruta_de(c))
        for i in items:
            if i["id"] in jug and i["total"]:
                p = _poder(jug[i["id"]], "com", info, ix); i["poder"] = {k: p[k] for k in ("poder", "etiqueta", "bracket", "con_combos")}
    for i in items:   # tier estimado de los de 60 cartas (fortuna/meta.py), con el mismo cálculo que la ficha
        if i["id"] in otros and i["total"] and i["fmt"] in TIER_FMT:
            jg, todas = otros[i["id"]]
            k = cs.analizar(jg, todas, info, [i["fmt"]]); t = _tier(c, jg, i["fmt"], k, _poder(jg, i["fmt"], info, None)["poder"])
            i["tier"] = dict(tier=t["tier"], poder=t["poder"], con_meta=t["con_meta"])
            if i["o"] == "generado": i["tier"]["mano"] = (k.get("mano") or {}).get("p_mano7"); i["tier"]["mana"] = [x["veredicto"] for x in k.get("colores", [])]
    imgs, cps = _imagenes(c, juego, items, filas), _copias(c, filas)
    for i in items: i["img"] = imgs.get(i["id"]); i["copia"] = cps.get(i["id"])
    cuenta = Counter(i["estado"] for i in items if i["guardado"])
    semilla = c.execute("SELECT COUNT(*) FROM mazo_borrado").fetchone()[0] if juego == "mtg" else 0   # las lápidas son de la semilla de Magic
    return dict(mazos=items, borrados_semilla=semilla, cuenta={k: cuenta.get(k, 0) for k in ("construible", "casi", "bloqueado", "inconsistente", "construido")})


def _legal_en(jugadas, cartas, info) -> list:
    """Formatos (consistencia.FORMATOS) en los que un mazo se puede jugar: lo que se juega (sin banquillo) encaja en tamaño y todas sus
    cartas no básicas (banquillo incluido) son legales según Scryfall, sin pasar de las copias del formato (restringida: 1); sin datos
    guardados, no es legal. shortcut: no mira identidad de color ni zona de mando; para eso está la legalidad de la ficha."""
    total = sum(jugadas.values())
    def vale(n, k, maxc):
        lg = (info.get(n) or {}).get("lg", {}).get(k)
        return cartas[n] <= (1 if lg == "restricted" else maxc) and lg in ("legal", "restricted")
    return [k for k, (_, minimo, exacto, maxc) in cs.FORMATOS.items() if ((total == minimo) if exacto else (total >= minimo))
            and all(n in disp.BAS or vale(n, k, maxc) for n in cartas)]


def _copias(c, filas) -> dict:
    """id de un plan copiado con «Duplicar» -> {id, t, precon, built} del mazo del que sale (precon: él o su origen es un precon)."""
    # shortcut: el origen sale de la auditoría («<id> (<juego>) <título>: copia de <origen>», sin poda); guardarlo en registro si se poda
    src = {d.split(" ", 1)[0]: d.rsplit(": copia de ", 1)[1] for (d,) in
           c.execute("SELECT detalle FROM auditoria WHERE accion='plan_creado' AND detalle LIKE '%: copia de %'")}
    por_id = {f["id"]: f for f in filas}
    def precon(i, n=0):
        f = por_id.get(i)
        if f is None: return i.startswith(("precon-", rbm.MAZO))   # el origen se borró: lo dice su id
        return f["origen"] == "precon" or (i in src and n < 20 and precon(src[i], n + 1))
    return {i: dict(id=o, t=corto(por_id[o]["titulo"]) if o in por_id else None, precon=precon(o), built=bool(o in por_id and por_id[o]["construido"]))
            for i, o in src.items() if i in por_id}


def _jugadas(f) -> dict:
    """nombre -> copias de lo que se juega en un mazo de Magic: en un plan, comandante y principal (sin banquillo); en otro, su lista."""
    reg = json.loads(f["registro"])
    if "plan" not in reg: return None
    out = dict(reg["plan"].get("cmd", {}))
    for n, q in reg["plan"].get("main", {}).items(): out[n] = out.get(n, 0) + q
    return out


def _poder(cartas, formato, info, ix):
    return pd.analizar([(q, info[n]) for n, q in cartas.items() if n in info], formato, ix,
                       [n for n in cartas if n not in info and n not in disp.BAS])


def poder_mazo(c, f, m) -> dict:
    """Poder y bracket sugerido (estimación) de un mazo de Magic, con los datos de Scryfall guardados y los combos descargados."""
    cartas = _jugadas(f) or m.cartas
    return _poder(cartas, mz.formato_de(f, json.loads(f["registro"])), constructor._info(c, cartas), cb.indice(cb.ruta_de(c)))


def consistencia_mazo(c, f, m, reg) -> dict:
    """Maná, mano inicial, legalidad y precio (estimación) de un mazo de Magic. Legalidad: la de su formato (mazos.formato_de); un
    «Otro», la de los cuatro formatos de 60 cartas de siempre."""
    jug = _jugadas(f) or m.cartas
    fmt = mz.formato_de(f, reg)
    fmts = [fmt] if fmt in cs.FORMATOS else ["std", "pio", "mod", "pau"]
    cmd = set(reg.get("plan", {}).get("cmd", {})) or ({f["comandante"]} if fmt in cs.MANDO and f["comandante"] else set())
    r = cs.analizar(jug, m.cartas, constructor._info(c, m.cartas), fmts, pr.precio_nombre(c), cmd); r["precio"]["moneda"] = pr.moneda()
    return r


TIER_FMT = [k for k in cs.FORMATOS if k not in cs.MANDO]   # los de 60 cartas sin zona de mando


def _tier(c, jug, fmt, cons, poder, detalle=False) -> dict:
    """Tier estimado (meta.tier) con el resumen del meta del formato si se ha descargado; detalle: con la tabla de cartas del índice."""
    res = mt.leer(mt.ruta_de(c, fmt))
    par = mt.parecido(jug, res) if res else []
    ix = mt.indice(jug, res) if res else None
    t = mt.tier(cons, poder, par[0] if par else None, ix["indice"] if ix else None, res is not None)
    out = dict(t, descripcion=mt.DESCRIPCION[t["tier"]], formato=fmt, poder=poder, con_meta=res is not None, meta_existe=fmt in mt.FORMATOS,
               parecido=par, indice=None if ix is None else ix["indice"],
               meta=None if res is None else {k: res.get(k) for k in ("nombre", "fecha_datos", "descargado", "ventana", "fuentes", "n_mazos", "n_unicos",
                                                                      "repetidas", "wr_medio", "creditos")},
               umbrales=dict(parecido=mt.PARECIDO_MIN, indice_t3=mt.INDICE_T3, indice_t4=mt.INDICE_T4, mano=mt.MANO_MIN, poder=mt.PODER_T4,
                             t1_cuota=mt.T1_CUOTA, t1_wr=mt.T1_WR, t2_cuota=mt.T2_CUOTA, t2_wr=mt.T2_WR, partidas=mt.MIN_PARTIDAS))
    if res: out["meta"]["viejo"] = mt.estado(mt.ruta_de(c, fmt))["viejo"]
    if detalle and ix:
        fotos = _fotos(c, {x["nombre"]: "" for x in ix["cartas"]}) if juegos.imagenes("mtg") else {}
        out["cartas"] = [dict(x, img=fotos.get(x["nombre"], {}).get("img")) for x in ix["cartas"]]
    return out


def tier_mazo(c, f, m, reg, poder, cons, detalle=False) -> dict | None:
    """Tier de un mazo de Magic de 60 cartas (sin zona de mando); None en los demás."""
    fmt = mz.formato_de(f, reg)
    return _tier(c, _jugadas(f) or m.cartas, fmt, cons, poder["poder"], detalle) if f["juego"] == "mtg" and fmt in TIER_FMT else None


def tier_de(c, id_) -> dict | None:
    """La página «Tier»: la ficha con el tier detallado (tabla de cartas con foto); None si no existe o no es de 60 cartas."""
    d = ficha_mazo(c, id_, tier_detalle=True)
    return d if d and d.get("tier") else None


def _imagenes(c, juego, items, filas) -> dict:
    """id del mazo -> URL ya guardada de su portada (la carta elegida) o, si no eligió, de su Leyenda (Riftbound) o de su
    comandante (Magic Commander); una consulta por lista, sin red. Con las imágenes del juego apagadas, {}."""
    if not juegos.imagenes(juego): return {}
    if juego == "riftbound":
        cat, reg = rbm.catalogo(c), {f["id"]: json.loads(f["registro"]) for f in filas}
        return {i["id"]: cat.get(i["portada"] or reg[i["id"]].get("rb", {}).get("leyenda"), (None, {}))[1].get("img") for i in items}
    # shortcut: en Magic sale una impresión cualquiera con foto de esa carta (no la que enseña la ficha); guardar impresion_id si molesta
    cmd = {i["id"]: i["portada"] or i["cmd"] for i in items if juego == "mtg" and (i["portada"] or i["f"] == "com" and i["cmd"])}
    if not cmd: return {}
    nombres = tuple(set(cmd.values()))
    url = dict(c.execute("SELECT json_extract(datos,'$.name'), MAX(json_extract(datos,'$.img')) FROM carta_scryfall "
                         f"WHERE json_extract(datos,'$.name') IN ({','.join('?' * len(nombres))}) GROUP BY 1", nombres).fetchall())
    return {k: url.get(n) for k, n in cmd.items()}


def en_mazos(c, juego) -> int:
    """Copias de `juego` que usan sus mazos construidos (las que tienes; las básicas no cuentan). 0 si el juego no tiene mazos."""
    if not juegos.TODOS[juego].mazos: return 0
    own, _, res, _, _ = conjunto(c, juego)
    return sum(min(own.get(n, 0), q) for n, q in res.usado.items())


def _juego(c, id_):
    r = c.execute("SELECT juego FROM mazo WHERE id=?", (id_,)).fetchone()
    return r[0] if r else "mtg"


def ficha_mazo(c, id_, tier_detalle=False):
    own, mazos, res, filas, sets = conjunto(c, _juego(c, id_))
    for f, m in zip(filas, mazos):
        if f["id"] != id_: continue
        reg = json.loads(f["registro"]); r = resumen_mazo(f, m, res, own); r["copia"] = _copias(c, filas).get(id_)
        if f["juego"] == "riftbound": return _ficha_rb(c, r, reg, res, own, filas)
        def tope(n): s = sets.get(n, {}); return max(sorted(s), key=lambda k: s[k]) if s else ""
        grupos = [dict(h=g["h"], n=g["n"], i=[[x[0], x[1], x[2], (tope(x[1]) or (x[3] if len(x) > 3 else "")) if x[1] not in disp.BAS else ""] for x in g["i"]]) for g in reg.get("g", [])]
        lineas = {n: dict(tengo=own.get(n, 0), libres=max(0, res.libre.get(n, 0)), en_uso=res.usuarios.get(n, [])) for n in m.cartas if n not in disp.BAS}
        if juegos.imagenes("mtg"):
            vistos = {x[1]: x[3] for g in grupos for x in g["i"]}
            if f["comandante"]: vistos[f["comandante"]] = tope(f["comandante"])
            for n, x in _fotos(c, {n: vistos.get(n, "") for n in lineas}).items(): lineas[n].update(x)
        titulos = {x["id"]: corto(x["titulo"]) for x in filas}
        tach = [x["nombre"] for x in c.execute("SELECT nombre FROM tachada WHERE mazo_id=?", (id_,))]
        r.update(pl=reg.get("pl"), key=reg.get("key", []), L=reg.get("L"), cmc=reg.get("cmc"), sub=reg.get("sub"), gd=reg.get("gd"),
                 tk=reg.get("tk", []), g=grupos, cs=tope(f["comandante"]) if f["comandante"] else "", lineas=lineas, titulos=titulos,
                 tachadas=tach, flags=reg.get("flags"), txt=reg["txt"], poder=poder_mazo(c, f, m), consistencia=consistencia_mazo(c, f, m, reg))
        r["tier"] = tier_mazo(c, f, m, reg, r["poder"], r["consistencia"], tier_detalle)
        return constructor.ficha_mtg(c, r, reg, res, own, lineas) if f["origen"] == "manual" else r
    return None


def _fotos(c, sets) -> dict:
    """nombre -> {impresion_id, img} de la impresión con foto ya guardada (sin red), una consulta por ficha: la del set que enseña la
    fila (si hay), y de ellas la que más copias tienes. Sin impresión con foto, el nombre no sale."""
    if not sets: return {}
    filas = c.execute("SELECT i.nombre, UPPER(i.set_code), i.gathers_id, json_extract(s.datos,'$.img'), COALESCE(SUM(f.cantidad+f.foil),0) "
                      "FROM impresion i JOIN carta_scryfall s ON s.set_code=i.set_code AND s.collector=i.collector "
                      "LEFT JOIN fila_coleccion f ON f.impresion_id=i.gathers_id "
                      f"WHERE i.juego='mtg' AND i.nombre IN ({','.join('?' * len(sets))}) AND json_extract(s.datos,'$.img') IS NOT NULL "
                      "GROUP BY i.gathers_id", tuple(sets)).fetchall()
    out = {}
    for n, s, gid, img, q in sorted(filas, key=lambda r: (r[1] != sets[r[0]], -r[4], r[2])): out.setdefault(n, dict(impresion_id=gid, img=img))
    return out


SECCION_RB = (("leyenda", "Legend"), ("mazo", "Main Deck"), ("campos", "Battlefields"), ("runas", "Runes"))


def _ficha_rb(c, r, reg, res, own, filas):
    """Un mazo guardado de Riftbound: sus zonas (del precon guardado en registro['rb']) con tengo/libres, validar() y lo que falta (r)."""
    cat = rbm.catalogo(c); p = rbm.ficha(reg["rb"], cat, own, juegos.imagenes("riftbound"))
    for x in p["lineas"]:
        x["libres"] = None if x["basica"] else max(0, res.libre.get(x["clave"], 0)); x["en_uso"] = res.usuarios.get(x["clave"], []); x["ref"] = x["rid"]
    r["txt"] = "\n\n".join(dict(SECCION_RB)[z] + "\n" + "\n".join(f"{x['n']} {x['nombre']}" for x in p["lineas"] if x["zona"] == z)
                           for z in rbm.ZONAS if any(x["zona"] == z for x in p["lineas"]))   # «Exportar lista»
    r.update(juego="riftbound", leyenda=p["leyenda"], img=p["img"], lineas=p["lineas"], errores=p["errores"], avisos=p["avisos"],
             precon=p["id"], titulos={x["id"]: corto(x["titulo"]) for x in filas}, tachadas=[], perfil=rbm.resumen(p["lineas"], cat))
    return r


def disputadas(c, id_):
    juego = _juego(c, id_)
    own, mazos, res, filas, _ = conjunto(c, juego)
    m = next((m for m in mazos if m.id == id_), None)
    return m, (disp.disputadas(res, m, own, juegos.TODOS[juego].basicas) if m else None), {f["id"]: corto(f["titulo"]) for f in filas}


def carta(c, nombre):
    own, mazos, res, filas, sets = conjunto(c)
    r = c.execute("SELECT datos FROM carta_scryfall WHERE json_extract(datos,'$.name')=? LIMIT 1", (nombre,)).fetchone()
    if not r and nombre not in own and nombre not in disp.BAS: return None
    f = disp.ficha(nombre, own, res, sets.get(nombre, {}))
    f["titulos"] = {x["id"]: corto(x["titulo"]) for x in filas}
    if r: d = json.loads(r[0]); f.update(tl=d["tl"], mc=d["mc"], ot=d["ot"])
    return f


def inventario(c, q="", modo="todas", limite=30, desde=0):
    own, mazos, res, filas, sets = conjunto(c)
    tit = {x["id"]: corto(x["titulo"]) for x in filas}
    tl = {r[0]: r[1] for r in c.execute("SELECT json_extract(datos,'$.name'), json_extract(datos,'$.tl') FROM carta_scryfall")}
    q = q.strip().lower(); out = []
    tot = dict(copias=0, distintas=0, en_uso=0, libres=0)
    for n in sorted(set(own) | set(res.usado), key=str.lower):
        if n in disp.BAS: continue
        o, u = own.get(n, 0), res.usado[n]; lib = o - u
        tot["distintas"] += o > 0; tot["en_uso"] += min(o, u); tot["libres"] += max(0, lib)
        if q and q not in n.lower(): continue
        if (modo == "libres" and lib <= 0) or (modo == "sinlibres" and lib > 0) or (modo == "uso" and not u): continue
        out.append(dict(n=n, o=o, u=u, lib=lib, tl=tl.get(n, ""), sets=sets.get(n, {}),
                        usuarios=[dict(id=i, t=tit[i], n=k) for i, k in res.usuarios.get(n, [])]))
    tot["copias"] = sum(own.values())  # incluye básicas
    return dict(total=len(out), filas=out[desde:desde + limite], **tot)


# Vista ampliada (Colección): campos de la ficha que tenga cada fuente, en este orden; los que falten no salen
FICHA = (("Rareza", "r"), ("Tipo", "tl"), ("Tipo", "t"), ("Coste", "mc"), ("Categoría", "cat"), ("Fase", "fase"), ("PS", "hp"),
         ("Tipos", "tipos"), ("Dominios", "dom"), ("Ataques", "atq"), ("Artista", "a"), ("Texto", "ot"), ("Texto", "tx"))


def carta_ampliada(c, impresion_id):
    """Una impresión para la vista ampliada: datos de su ficha, sus precios (cada uno con su moneda, fuente y fecha, nunca sumados), los
    lotes que tienes de esa carta (mismo nombre y juego) y, en Magic, cuántas están libres y en qué mazos construidos. None si no existe."""
    r = c.execute("SELECT i.juego, i.nombre, UPPER(i.set_code), i.collector, COALESCE(s.datos, e.datos) FROM impresion i "
                  "LEFT JOIN carta_scryfall s ON i.juego='mtg' AND s.set_code=i.set_code AND s.collector=i.collector "
                  "LEFT JOIN carta_ext e ON i.juego!='mtg' AND e.juego=i.juego AND e.ext_id=i.ext_id WHERE i.gathers_id=?", (impresion_id,)).fetchone()
    if not r: return None
    juego, nom, s, num, d = r; d = json.loads(d) if d else {}
    if juego == "riftbound" and "tx" in d:   # también al leer: lo guardado por una versión anterior (o a mano) sale igual de limpio
        from .juegos import riftbound as rb
        d["tx"] = rb._reglas(d["tx"])
    if isinstance(d.get("atq"), list): d["atq"] = [" ".join(str(y) for y in a if y not in (None, "")) for a in d["atq"] if isinstance(a, list)]
    campos = [[et, d[k]] for et, k in FICHA if d.get(k) not in (None, "", [])]
    precios = [dict(x) for x in c.execute("SELECT acabado, moneda, valor, fuente, fecha FROM precio WHERE impresion_id=? ORDER BY moneda, acabado", (impresion_id,))]
    lotes = [dict(x, editable=x["origen"] == "propia") for x in c.execute(
        "SELECT p.coleccion_id, k.nombre coleccion, k.origen, p.impresion_id, i.nombre, UPPER(i.set_code) AS 'set', i.collector numero, "
        "p.acabado, p.estado, p.idioma, p.cantidad FROM copia p JOIN coleccion k ON k.id=p.coleccion_id JOIN impresion i ON i.gathers_id=p.impresion_id "
        "WHERE i.juego=? AND i.nombre=? ORDER BY p.impresion_id!=?, i.set_code, i.collector, k.nombre, p.acabado, p.estado, p.idioma",
        (juego, nom, impresion_id))]
    out = dict(impresion_id=impresion_id, juego=juego, nombre=nom, set=s, set_nombre=d.get("set_nombre"), numero=num, img=d.get("img"), campos=campos, precios=precios, lotes=lotes, mazos=None)
    if juego == "mtg":
        f = carta(c, nom)
        if f and not f["basica"]:
            out["mazos"] = dict(tengo=f["tengo"], libres=f["libres"], en_uso=[dict(id=m, titulo=f["titulos"].get(m, m), copias=q) for m, q in f["en_uso"]])
    return out
