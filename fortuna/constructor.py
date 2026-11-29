"""Constructor de mazos: planes de mazo (origen 'manual') de Magic y Riftbound que se montan a mano, sin exigir tener las cartas. Se
guardan como los demás mazos (mazos._insertar y mazo_carta por nombre o clave de propiedad), así que estado, «Qué te falta» y «Marcar
como construido» salen igual que en un precon. Magic guarda sus zonas en registro['plan'] ({cmd, main, side}: {nombre: copias}) y el
texto de la lista en registro['txt']; Riftbound, la forma de un precon en registro['rb'] (riftbound_mazos.lineas la lee). Mientras un
plan está construido no se edita: sus copias están descontadas de las libres."""
import json, re, uuid
from collections import Counter, defaultdict
from . import coleccion as col, consistencia as cs, db, disponibilidad as disp, inventario as inv, juegos, mazos as mz
from .juegos import riftbound as rb, riftbound_mazos as rbm

ZONAS = {"mtg": ("cmd", "main", "side"), "riftbound": rbm.ZONAS}
SECCION = {"cmd": "Commander", "main": "Deck", "side": "Sideboard"}
REGLAS = {k: v[0] for k, v in cs.FORMATOS.items()}     # formato de Magic -> etiqueta de generador/reglas.RULE ('otro' no se valida)
MANDO = ("Commander", "Brawl", "Oathbreaker")           # singleton con zona de mando: «copias» ya lo dice «singleton»
MAX_COPIAS, MAX_DISTINTAS, MAX_TEXTO = 250, 400, 40_000
TIPOS = (("Creature", "Criaturas"), ("Land", "Tierras"), ("Planeswalker", "Planeswalkers"), ("Battle", "Batallas"), ("Instant", "Instantáneos"),
         ("Sorcery", "Conjuros"), ("Artifact", "Artefactos"), ("Enchantment", "Encantamientos"))


def _mal(cod, msg, **k): return col.ColeccionError(cod, msg, **k)


def _mazo(c, id_, editable=True):
    f = c.execute("SELECT * FROM mazo WHERE id=?", (id_,)).fetchone()
    if not f: raise _mal(404, "no existe ese mazo")
    if f["juego"] not in ZONAS: raise _mal(422, "en este juego los mazos no se editan a mano")
    if editable and f["origen"] != "manual": raise _mal(409, "solo se editan los planes de mazo: usa «Duplicar» para editar una copia")
    if editable and f["construido"]: raise _mal(409, "desmárcalo como construido para editarlo")
    return f


def _titulo(nombre):
    n = " ".join((nombre or "").split())
    if not 1 <= len(n) <= 100: raise _mal(422, "el nombre del mazo tiene que tener de 1 a 100 caracteres")
    return n


# ---------- Magic ----------
def _info(c, nombres) -> dict:
    """nombre -> datos de Scryfall ya guardados (sin red); los que no estén no salen."""
    nombres = tuple(nombres)
    if not nombres: return {}
    return {json.loads(d)["name"]: json.loads(d) for (d,) in c.execute(
        f"SELECT MAX(datos) FROM carta_scryfall WHERE json_extract(datos,'$.name') IN ({','.join('?' * len(nombres))}) GROUP BY json_extract(datos,'$.name')", nombres)}


def _reg_mtg(c, titulo, plan):
    """registro y cartas (para mazo_carta) de un plan de Magic; el banquillo también cuenta: son cartas que hay que tener para montarlo."""
    plan = {z: {n: q for n, q in plan.get(z, {}).items() if q > 0} for z in ZONAS["mtg"]}
    info, cartas = _info(c, {n for z in plan.values() for n in z}), {}
    for z, ns in plan.items():
        for n, q in ns.items(): e = cartas.setdefault(n, [0, 0]); e[0] += q; e[1] |= int(z == "cmd")
    txt = "\n\n".join(SECCION[z] + "\n" + "\n".join(f"{q} {n}" for n, q in sorted(ns.items())) for z, ns in plan.items() if ns)
    ci = {x for n in cartas for x in (info.get(n) or {}).get("ci", "")}
    jugadas = {**plan["cmd"], **{n: plan["cmd"].get(n, 0) + q for n, q in plan["main"].items()}}
    tl = lambda n: (info.get(n) or {}).get("tl", "")
    cmd = min(plan["cmd"], default=None)
    return dict(t=titulo, c="".join(x for x in "WUBRG" if x in ci), th="Plan de mazo", cmd=cmd, plan=plan, txt=txt, n=sum(jugadas.values()),
                cr=sum(q for n, q in jugadas.items() if "Creature" in tl(n)), L=sum(q for n, q in jugadas.items() if "Land" in tl(n))), cartas


def _frase(p, label):
    k = p[1]
    if k == "tamaño": return f"tiene {p[2]} cartas (sin banquillo): {label} pide {p[3]}"
    if k == "copias": return f"{p[2]}: {p[3]} copias (máximo 4)"
    if k == "restringida": return f"{p[2]}: {p[3]} copias (restringida en {label}: máximo 1)"
    if k.startswith("no legal"): return f"{p[2]}: no es legal en {label}"
    if k == "singleton": return f"{p[2]}: {p[3]} copias (en {label} solo 1 de cada)"
    if k == "sin comandante": return "falta el comandante"
    if k == "identidad de color": return f"{p[2]}: fuera de la identidad de color de {p[5]} ({p[6] or 'incoloro'})"
    return " ".join(map(str, p[1:]))


def validar_mtg(formato, plan, info) -> dict:
    """Las reglas del generador (generador/reglas.validar_mazo) sin mirar si tienes las cartas: eso lo dice «Te faltan». Nada bloquea."""
    label, avisos = REGLAS.get(formato), []
    nombres = {n for z in ("cmd", "main", "side") for n in plan.get(z, {})}
    # sin datos: la carta no está en la caché o su caché es de antes de este formato (validar_mazo no la marca)
    if sin := sorted(n for n in nombres if n not in disp.BAS and (n not in info or (label and formato not in info[n].get("lg", {})))):
        avisos.append(f"sin datos de Scryfall (legalidad sin comprobar): {', '.join(sin[:12])}" + (f" y {len(sin) - 12} más" if len(sin) > 12 else ""))
    if not label: return dict(errores=[], avisos=avisos)
    inf, cmd = dict(info), min(plan.get("cmd", {}), default=None)
    if label in ("Commander", "Brawl") and cmd and cmd not in inf:   # validar_mazo necesita la identidad del comandante: sin datos, no se comprueba
        inf[cmd] = dict(ci="WUBRG", lg={}); avisos.append(f"sin datos de {cmd}: identidad de color sin comprobar")
    txt = "\n\n".join(SECCION[z] + "\n" + "\n".join(f"{q} {n}" for n, q in plan.get(z, {}).items()) for z in ("cmd", "main") if plan.get(z))
    probs, _ = mz.validar_mazo("plan", label, txt, inf, defaultdict(lambda: 10**6))
    return dict(errores=[_frase(p, label) for p in probs if not (label in MANDO and p[1] == "copias")], avisos=avisos)


def ficha_mtg(c, r, reg, res, own, fotos):
    """Lo que añade la ficha de un plan de Magic: sus líneas por zona (con lo que tienes y libres) y la validación."""
    plan = reg.get("plan", {}); info = _info(c, {n for z in plan.values() for n in z})
    lineas = []
    for z in ZONAS["mtg"]:
        for n, q in sorted(plan.get(z, {}).items()):
            d, f, bas = info.get(n) or {}, fotos.get(n) or {}, n in disp.BAS
            lineas.append(dict(zona=z, ref=n, n=q, nombre=n, t=d.get("tl"), en=None if "Land" in (d.get("tl") or "") else d.get("cmc"), mc=d.get("mc"),
                               img=f.get("img"), impresion_id=f.get("impresion_id"), basica=bas, tengo=own.get(n, 0),
                               libres=None if bas else max(0, res.libre.get(n, 0))))
    r.update(lineas_plan=lineas, **validar_mtg(r["fmt"], plan, info))
    return r


# ---------- Riftbound ----------
def _unica(cat) -> dict:
    """clave de propiedad -> rid: una impresión por carta (la primera por rid; las variantes cuentan como la misma carta)."""
    out = {}
    for rid, (_, d) in sorted(cat.items()): out.setdefault(rb.clave_propiedad(d["name"]), rid)
    return out


def _zonas_rb(p) -> dict:
    z = {k: Counter() for k in rbm.ZONAS}
    for zona, q, rid in rbm.lineas(p): z[zona][rid] += q
    return z


def _p_rb(titulo, z) -> dict:
    return dict(mazo=titulo, leyenda=next(iter(z["leyenda"])), main40=[[q, r] for r, q in sorted(z["mazo"].items()) if q > 0],
                campos=[r for r, q in sorted(z["campos"].items()) for _ in range(q)], runas=[[q, r] for r, q in sorted(z["runas"].items()) if q > 0])


def _reg_rb(c, titulo, p, cat=None):
    cat = cat or rbm.catalogo(c)
    if faltan := sorted({rid for _, _, rid in rbm.lineas(p) if rid not in cat}):
        raise _mal(422, f"{len(faltan)} cartas sin impresión en el catálogo local de Riftbound", sin_resolver=faltan)
    cartas = {}
    for z, q, rid in rbm.lineas(p):
        e = cartas.setdefault(rb.clave_propiedad(cat[rid][1]["name"]), [0, 0]); e[0] += q; e[1] |= int(z == "leyenda")
    ley = rb.clave_propiedad(cat[p["leyenda"]][1]["name"])
    return dict(t=titulo, th="Leyenda: " + ley, cmd=ley, rb=dict(p, mazo=titulo)), cartas


def _runas_de(cat, dominios) -> list:
    """Las 12 runas repartidas 6 y 6 entre los dominios de la Leyenda (con 1 dominio, las 12), si el catálogo tiene esas runas."""
    runa = {d["dom"][0]: rid for rid, (_, d) in sorted(cat.items()) if d.get("t") == "Rune" and len(d.get("dom") or []) == 1}
    ds = [d for d in dominios if d in runa][:2]
    return [[rb.RUNAS // len(ds) + (i < rb.RUNAS % len(ds)), runa[d]] for i, d in enumerate(ds)] if ds else []


# ---------- comunes ----------
def _registro(c, juego, titulo, contenido, cat=None):
    return _reg_mtg(c, titulo, contenido) if juego == "mtg" else _reg_rb(c, titulo, contenido, cat)


def _contenido(f):
    """Lo editable de un mazo guardado: el plan (Magic) o el precon (Riftbound). Un mazo de Magic que no es plan sale de su texto."""
    reg = json.loads(f["registro"])
    if f["juego"] == "riftbound": return reg["rb"]
    if "plan" in reg: return reg["plan"]
    plan = {z: {} for z in ZONAS["mtg"]}
    for sec, cnt in mz.parse(reg.get("txt", "")).items():
        z = "cmd" if sec == "Commander" else "side" if sec.lower() in ("sideboard", "banquillo") else "main"
        for n, q in cnt.items(): plan[z][n] = plan[z].get(n, 0) + q
    return plan


def _crear(c, juego, formato, titulo, contenido, ip, nota, cat=None) -> str:
    """formato: uno de los elegibles del juego; si la columna no lo admite, entra como «otro» con registro['formato_real']."""
    reg, cartas = _registro(c, juego, titulo, contenido, cat)
    id_, col_ = "man-" + uuid.uuid4().hex[:10], mz.columna(juego, formato)
    if col_ != formato: reg["formato_real"] = formato
    with c:
        mz._insertar(c, id_, col_, reg, "manual", juego=juego, cartas=cartas)
        db.auditar(c, ip, "plan_creado", f"{id_} ({juego}) {titulo}: {nota}")
    return id_


def _refs(juego, reg, cartas) -> set:
    """Lo que puede ser portada de un mazo: el riftbound_id de cualquiera de sus líneas (Riftbound) o el nombre de una de sus cartas (Magic)."""
    return {r for _, _, r in rbm.lineas(reg["rb"])} if juego == "riftbound" else set(cartas)


def _guardar(c, f, titulo, contenido, ip, nota, cat=None):
    reg, cartas = _registro(c, f["juego"], titulo, contenido, cat)
    ant = json.loads(f["registro"]); p = ant.get("portada")   # la portada elegida sigue mientras la carta siga en el mazo
    if p in _refs(f["juego"], reg, cartas): reg["portada"] = p
    if "formato_real" in ant: reg["formato_real"] = ant["formato_real"]
    with c:
        c.execute("UPDATE mazo SET titulo=?, colores=?, tema=?, comandante=?, registro=? WHERE id=?",
                  (titulo, reg.get("c"), reg.get("th"), reg.get("cmd"), json.dumps(reg, ensure_ascii=False), f["id"]))
        c.execute("DELETE FROM mazo_carta WHERE mazo_id=?", (f["id"],))
        c.executemany("INSERT INTO mazo_carta VALUES (?,?,?,?)", [(f["id"], n, q, k) for n, (q, k) in cartas.items()])
        c.execute("DELETE FROM tachada WHERE mazo_id=? AND nombre NOT IN (SELECT nombre FROM mazo_carta WHERE mazo_id=?)", (f["id"], f["id"]))
        db.auditar(c, ip, "plan_editado", f"{f['id']}: {nota}"[:2000])


def crear(c, juego, nombre, formato, leyenda=None, ip=None) -> str:
    """Plan vacío (Magic) o con su Leyenda y 12 runas de sus dominios (Riftbound: el mazo no existe sin Leyenda). Devuelve el id."""
    titulo = _titulo(nombre)
    if juego not in ZONAS: raise _mal(422, "el constructor es de Magic y Riftbound")
    if formato not in juegos.TODOS[juego].formatos: raise _mal(422, f"formato no válido para {juego}: {formato}")
    if juego == "mtg": return _crear(c, juego, formato, titulo, {}, ip, "vacío")
    cat = rbm.catalogo(c); d = cat.get(leyenda or "", (None, None))[1]
    if not d or d.get("t") != "Legend": raise _mal(422, "elige una Leyenda del catálogo de Riftbound")
    p = dict(mazo=titulo, leyenda=leyenda, main40=[], campos=[], runas=_runas_de(cat, d.get("dom") or []))
    return _crear(c, juego, formato, titulo, p, ip, "con la Leyenda " + d["name"], cat)


def renombrar(c, id_, nombre, ip=None):
    """Cualquier mazo guardado de Magic o Riftbound, construido o no. Un plan rehace su registro; los demás (precon, demo...) solo
    cambian de título y guardan el de origen en registro['nombre_origen'] (se quita si vuelve a llamarse así)."""
    f = _mazo(c, id_, editable=False); titulo = _titulo(nombre)
    if f["origen"] == "manual": return _guardar(c, f, titulo, _contenido(f), ip, f"renombrado: {f['titulo']} -> {titulo}")
    if not f["guardado"]: raise _mal(409, "guarda la propuesta en Mazos antes de renombrarla")
    reg = json.loads(f["registro"])
    if reg.setdefault("nombre_origen", f["titulo"]) == titulo: reg.pop("nombre_origen")
    with c:
        c.execute("UPDATE mazo SET titulo=?, registro=? WHERE id=?", (titulo, json.dumps(reg, ensure_ascii=False), id_))
        db.auditar(c, ip, "mazo_renombrado", f"{id_}: {f['titulo']} -> {titulo}")


def portada(c, id_, ref, ip=None):
    """Elige la carta que sale de miniatura del mazo en la lista (ref: nombre en Magic, riftbound_id en Riftbound) o, con None, vuelve a la de
    siempre (comandante o Leyenda). Vale para cualquier mazo guardado de Magic o Riftbound, construido o no: no cambia sus cartas."""
    f = _mazo(c, id_, editable=False); reg = json.loads(f["registro"])
    if ref is None: reg.pop("portada", None)
    elif ref in _refs(f["juego"], reg, mz.cartas_de(c, id_)): reg["portada"] = ref
    else: raise _mal(404, "esa carta no está en el mazo")
    with c:
        c.execute("UPDATE mazo SET registro=? WHERE id=?", (json.dumps(reg, ensure_ascii=False), id_))
        db.auditar(c, ip, "portada", f"{id_}: {ref}")


def duplicar(c, id_, nombre=None, ip=None) -> str:
    """Una copia editable (plan) de cualquier mazo de Magic o Riftbound: no toca el original."""
    f = _mazo(c, id_, editable=False)
    fmt = mz.formato_de(f, json.loads(f["registro"])) if f["juego"] == "mtg" else f["formato"]
    return _crear(c, f["juego"], fmt if fmt in juegos.TODOS[f["juego"]].formatos else "otro",
                  _titulo(nombre or f"{f['titulo']} (copia)"[:100]), _contenido(f), ip, f"copia de {id_}")


def cambiar(c, id_, cambios, ip=None):
    """cambios: [{zona, ref, copias}] con copias absolutas (0 quita la carta de esa zona); mover es quitar de una y poner en otra, en
    la misma llamada. Todo o nada. ref es el nombre (Magic) o el riftbound_id (Riftbound)."""
    f = _mazo(c, id_); j = f["juego"]; cont = _contenido(f); cat = None
    if j == "mtg":
        z = {k: dict(cont.get(k, {})) for k in ZONAS["mtg"]}
    else:
        cat = rbm.catalogo(c); z = _zonas_rb(cont)
    for x in cambios:
        zona, ref, q = x["zona"], " ".join(str(x["ref"]).split()), x["copias"]
        if zona not in ZONAS[j]: raise _mal(422, f"zona no válida: {zona}")
        if not ref: raise _mal(422, "falta la carta")
        if j == "riftbound":
            d = cat.get(ref, (None, None))[1]
            if d is None: raise _mal(422, f"{ref}: no está en el catálogo local de Riftbound")
            if zona == "leyenda":
                if q == 0: raise _mal(422, "un mazo de Riftbound necesita su Leyenda: elige otra en su lugar")
                if d.get("t") != "Legend": raise _mal(422, f"{d['name']} no es una Leyenda")
                z["leyenda"] = Counter({ref: 1}); continue
        if q: z[zona][ref] = q
        else: z[zona].pop(ref, None)
    if sum(len(v) for v in z.values()) > MAX_DISTINTAS: raise _mal(422, f"un plan admite como mucho {MAX_DISTINTAS} cartas distintas")
    _guardar(c, f, f["titulo"], z if j == "mtg" else _p_rb(f["titulo"], z), ip, json.dumps(cambios, ensure_ascii=False), cat)


# ---------- importar una lista de texto ----------
CABECERAS = {"mtg": {"commander": "cmd", "comandante": "cmd", "deck": "main", "mainboard": "main", "main": "main", "mazo": "main", "principal": "main",
                     "sideboard": "side", "side": "side", "banquillo": "side"}}
_LINEA = re.compile(r"^(\d{1,3})\s*[xX]?\s+(.+)$")
_SUFIJO_MTG = re.compile(r"(\s+\([A-Za-z0-9]{2,6}\)(\s+[A-Za-z0-9★*-]+)?)?(\s+\*[A-Z]\*)?\s*$")   # «(NEO) 123 *F*» de Arena/Moxfield


def importar(c, id_, texto, reemplazar=False, ip=None) -> dict:
    """Pega una lista («4 Nombre» por línea; cabeceras Commander/Deck/Sideboard en Magic). Magic acepta cualquier nombre (si Fortuna no lo
    conoce, lo avisa la validación); Riftbound solo los del catálogo, y la zona sale del tipo de carta. Devuelve lo que no entendió."""
    if len(texto) > MAX_TEXTO: raise _mal(413, "la lista es demasiado larga")
    f = _mazo(c, id_); j = f["juego"]; cont = _contenido(f); cat = None
    if j == "mtg":
        z = {k: ({} if reemplazar else dict(cont.get(k, {}))) for k in ZONAS["mtg"]}
        nombres = {db.sin_tildes(n): n for (n,) in c.execute("SELECT DISTINCT json_extract(datos,'$.name') FROM carta_scryfall") if n}
        caras = {db.sin_tildes(n.split(" // ")[0]): n for n in nombres.values() if " // " in n}
    else:
        cat = rbm.catalogo(c); z = _zonas_rb(cont); uni = _unica(cat)
        if reemplazar: z = {k: Counter() if k != "leyenda" else z["leyenda"] for k in rbm.ZONAS}
        por = {db.sin_tildes(k): r for k, r in uni.items()} | {db.sin_tildes(cat[r][1]["name"]): r for r in uni.values()}
    zona, malas, n = "main", [], 0
    for ln in texto.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith(("#", "//")): continue
        m = _LINEA.match(ln)
        if not m:
            zona = CABECERAS.get(j, {}).get(ln.rstrip(":").strip().lower(), zona); continue
        q, nom = int(m[1]), m[2].strip()
        if j == "mtg":
            nom = _SUFIJO_MTG.sub("", nom).strip(); k = db.sin_tildes(nom)
            nom = nombres.get(k) or caras.get(k) or nom
            if not 1 <= len(nom) <= 200 or not q: malas.append(ln[:80]); continue
            z[zona][nom] = min(MAX_COPIAS, z[zona].get(nom, 0) + q); n += q
        else:
            rid = por.get(db.sin_tildes(nom)) or por.get(db.sin_tildes(rb.clave_propiedad(nom)))
            if not rid or not q: malas.append(ln[:80]); continue
            t = cat[rid][1].get("t")
            if t == "Legend": z["leyenda"] = Counter({rid: 1}); n += 1; continue
            zn = "campos" if t == "Battlefield" else "runas" if t == "Rune" else "mazo"
            z[zn][rid] = min(MAX_COPIAS, z[zn][rid] + q); n += q
    if sum(len(v) for v in z.values()) > MAX_DISTINTAS: raise _mal(422, f"un plan admite como mucho {MAX_DISTINTAS} cartas distintas")
    _guardar(c, f, f["titulo"], z if j == "mtg" else _p_rb(f["titulo"], z), ip, f"importadas {n} cartas" + (" (reemplazando)" if reemplazar else ""), cat)
    return dict(cartas=n, no_entendidas=malas[:50])


# ---------- buscador del catálogo ----------
def buscar(c, cliente, juego, q="", color="", tipo="", coste=None, limite=60) -> dict:
    """Cartas del catálogo del juego (no solo de la colección) con miniatura, tipo, coste y cuántas tienes. Magic: las que Fortuna ya
    conoce (caché de Scryfall) y, si salen pocas por nombre, los nombres que sugiere Scryfall (sin datos hasta que se añaden). Riftbound:
    su catálogo local entero, una por carta (sin variantes)."""
    if juego == "riftbound":
        cat, own = rbm.catalogo(c), inv.own(c, "riftbound"); out = []
        for k, rid in sorted(_unica(cat).items(), key=lambda x: x[0].casefold()):
            g, d = cat[rid]
            if q and db.sin_tildes(q.strip()) not in db.sin_tildes(d["name"]): continue
            if color and color not in (d.get("dom") or []): continue
            if tipo and d.get("t") != tipo: continue
            if coste is not None and (d.get("en") is None or (min(d["en"], 7) != coste)): continue
            out.append(dict(ref=rid, nombre=d["name"], t=d.get("t"), dom=d.get("dom") or [], en=d.get("en"), img=d.get("img"), impresion_id=g,
                            tengo=own.get(k, 0), st=d.get("st")))
            if len(out) >= limite: break
        return dict(cartas=out, sugeridas=[], aviso=None if cat else "El catálogo de Riftbound está vacío: pulsa «Actualizar precios» en Colección, que lo descarga.")
    w, a = ["json_extract(s.datos,'$.name') IS NOT NULL"], []
    if q.strip(): w.append("sin_tildes(json_extract(s.datos,'$.name')) LIKE ? ESCAPE '\\'"); a.append(col.like(q))
    for letra in color.upper():
        if letra == "C": w.append("json_extract(s.datos,'$.ci')=''")
        else: w.append("instr(json_extract(s.datos,'$.ci'), ?)>0"); a.append(letra)
    if tipo: w.append("json_extract(s.datos,'$.tl') LIKE ?"); a.append(f"%{tipo}%")
    if coste is not None: w.append("json_extract(s.datos,'$.cmc')" + (">=?" if coste >= 7 else "=?")); a.append(coste)
    filas = c.execute("SELECT json_extract(s.datos,'$.name') n, MAX(json_extract(s.datos,'$.img')), MAX(i.gathers_id), MAX(s.datos) FROM carta_scryfall s "
                      "LEFT JOIN impresion i ON i.juego='mtg' AND i.set_code=s.set_code AND i.collector=s.collector "
                      f"WHERE {' AND '.join(w)} GROUP BY n ORDER BY n COLLATE NOCASE LIMIT ?", (*a, limite)).fetchall()
    own = inv.own(c)
    out = [dict(ref=n, nombre=n, img=img, impresion_id=g, t=json.loads(d).get("tl"), en=json.loads(d).get("cmc"), mc=json.loads(d).get("mc"),
                ci=json.loads(d).get("ci"), tengo=own.get(n, 0)) for n, img, g, d in filas]
    sugeridas, aviso = [], None
    if q.strip() and len(q.strip()) >= 2 and len(out) < 5 and not (color or tipo or coste is not None):
        from . import buscador as bs
        r = bs.buscar(c, cliente, q)
        vistos = {x["nombre"] for x in out}
        sugeridas = [n for n in r["nombres"] if n not in vistos][:20]
        if r["sin_red"]: aviso = "Sin conexión con Scryfall: solo salen las cartas que Fortuna ya conoce."
    return dict(cartas=out, sugeridas=sugeridas, aviso=aviso)
