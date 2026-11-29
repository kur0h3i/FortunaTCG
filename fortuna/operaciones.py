"""Alta de un precon en la colección Precons de GatheRs + mazo en Fortuna: vista previa congelada, confirmación con token de
un solo uso, reanudar y deshacer. Todo se apoya en Escritor.fijar (idempotente y verificado por lectura)."""
import json, secrets
from datetime import datetime, timedelta, timezone
from . import db, escritura as esc, inventario as inv, precons as pc, vistas
from .gathers import GathersInvalido, GathersNoResponde
from .gathers_escritura import EscrituraNoPermitida, FijarFallo, MAX_CANT

MAX_FILAS, MAX_COPIAS, MAX_OPS_DIA, TTL_TOKEN = 150, 400, 10, timedelta(minutes=10)
MAX_PREVIAS, GRACIA_CADUCADAS = 20, timedelta(hours=1)
FALLOS_RED = (GathersNoResponde, GathersInvalido, FijarFallo, EscrituraNoPermitida)


class OpError(Exception):
    def __init__(self, codigo, msg, **extra): super().__init__(msg); self.codigo, self.msg, self.extra = codigo, msg, extra


def _iso(dt): return dt.isoformat(timespec="seconds")
def _destino(escritor): return "interno" if getattr(escritor, "interno", False) else "gathers"


def _mismo_destino(plan, escritor):
    """Una operación se reanuda o deshace donde se escribió: GatheRs o la colección Precons de Fortuna."""
    if plan.get("destino", "gathers") != _destino(escritor):
        donde = {"gathers": "en GatheRs", "interno": "en la colección Precons de Fortuna"}
        raise OpError(409, f"esta operación se escribió {donde[plan.get('destino', 'gathers')]} y ahora se escribe {donde[_destino(escritor)]}: "
                           "no se puede hacer desde aquí")


def _fijar(escritor, g, x, q, f):
    """El escritor interno recibe la línea del plan (crea la impresión y lleva etched a su lote); el de GatheRs, solo cantidades."""
    return escritor.fijar(g, x["uuid"], q, f, x) if getattr(escritor, "interno", False) else escritor.fijar(g, x["uuid"], q, f)
def _ahora(): return datetime.now(timezone.utc)


def recuperar(c):
    """Al arrancar: lo que estaba aplicándose o deshaciéndose queda parcial (se puede reanudar o deshacer); las vistas previas caducan."""
    with c:
        c.execute("UPDATE escritura SET estado='parcial', error='interrumpida por un reinicio', fin=? WHERE estado IN ('aplicando','deshaciendo')", (db.ahora(),))
        _limpiar_previas(c)


def operacion(c, id_):
    r = c.execute("SELECT id,file_name,modo,estado,mazo_id,creado,fin,error,plan FROM escritura WHERE id=?", (id_,)).fetchone()
    if not r: return None
    plan = json.loads(r["plan"]); n = c.execute("SELECT COUNT(*), COALESCE(SUM(hecho),0), COALESCE(SUM(destino_q+destino_f-previo_q-previo_f),0) FROM escritura_linea WHERE escritura_id=?", (id_,)).fetchone()
    mid = r["mazo_id"] or plan.get("mazo_id")
    construido = bool(mid and c.execute("SELECT 1 FROM mazo WHERE id=? AND construido=1", (mid,)).fetchone())
    return dict(id=r["id"], file_name=r["file_name"], nombre=plan.get("nombre"), modo=r["modo"], estado=r["estado"], mazo_id=mid, creado=r["creado"],
                fin=r["fin"], error=r["error"], filas=n[0], hechas=n[1], copias=n[2], mazo_construido=construido)


def historial(c, limite=50):
    return [operacion(c, r[0]) for r in c.execute("SELECT id FROM escritura WHERE estado!='vista_previa' AND estado!='caducada' ORDER BY id DESC LIMIT ?", (limite,))]


def _filas_del_mazo(f, incluir_banquillo):
    """Una fila por uuid (las líneas con el mismo uuid se SUMAN). foil (etched incluido) va a foilQuantity: GatheRs no tiene campo de acabado."""
    filas = {}
    for x in f["lineas"]:
        if x["zona"] == "side" and not incluir_banquillo: continue
        r = filas.setdefault(x["uuid"], dict(uuid=x["uuid"], nombre=x["nombre"], set=x["set"], num=x["num"], q=0, fo=0, etched=False))
        r["fo" if x["foil"] else "q"] += x["n"]; r["etched"] |= bool(x.get("etched"))
    return filas


def _ficha_min(f):
    return dict(file_name=f["file_name"], nombre=f["nombre"], tipo=f["tipo"], code=f["code"], sin_verificar=f["sin_verificar"],
                legalidad=None if f["legalidad"] is None else dict(legal_en=f["legalidad"]["legal_en"]),
                lineas=[{k: x[k] for k in ("zona", "nombre", "n", "mc", "tl", "ci", "set", "num")} for x in f["lineas"]])


def vista_previa(c, f, g, escritor, b, ip):
    """Calcula lo que se enviaría y lo congela en `escritura` con un token de un solo uso. En «solo_mazo» no hay escritura ni token."""
    pc.validar_formato(f, b.formato)
    avisos = []
    previa = None
    if b.modo == "gathers_y_mazo":    # primero lo que ya se escribió en GatheRs: es el aviso más importante
        previa = c.execute("SELECT id, creado FROM escritura WHERE file_name=? AND estado IN ('aplicando','hecha','parcial') ORDER BY id DESC LIMIT 1", (f["file_name"],)).fetchone()
        if previa and not b.otra_copia: raise OpError(409, "ya añadiste este precon a GatheRs", ya_importado=dict(id=previa["id"], fecha=previa["creado"]))
    mazo_id = pc.id_libre(c, f["file_name"], b.otra_copia)
    if f["sin_verificar"]: avisos.append("Hay nombres sin verificar contra Scryfall: no conviene marcarlo como construido.")
    if b.modo == "solo_mazo":
        return dict(modo="solo_mazo", mazo_id=mazo_id, nombre=f["nombre"], formato=b.formato, avisos=avisos, token=None, lineas=[])
    if escritor is None: raise OpError(503, "La escritura en GatheRs está apagada (FORTUNA_GATHERS_ESCRITURA). Puedes crear solo el mazo en Fortuna.")
    if g is None: raise OpError(503, "GatheRs no está configurado")
    if _ops_hoy(c) >= MAX_OPS_DIA: raise OpError(429, f"máximo {MAX_OPS_DIA} operaciones por día")
    try:
        pid = esc.localizar(c, g)
        actuales = {str(r.id): (r.quantity, r.foilQuantity) for r in g.filas(pid, 'Precons')} if pid else {}
        filas = _filas_del_mazo(f, b.incluir_banquillo)
        conocidas = g.cartas(sorted(filas))
    except (GathersNoResponde, GathersInvalido) as e: raise OpError(502, f"GatheRs: {e}")
    excluidas = [dict(uuid=u, nombre=r["nombre"]) for u, r in filas.items() if u not in conocidas]
    lineas = []
    for u, r in sorted(filas.items(), key=lambda kv: kv[1]["nombre"]):
        if u in conocidas:
            pq, pf = actuales.get(u, (0, 0))
            lineas.append(dict(uuid=u, nombre=r["nombre"], set=r["set"], num=r["num"], q=r["q"], fo=r["fo"], etched=r["etched"], previo_q=pq, previo_f=pf, destino_q=pq + r["q"], destino_f=pf + r["fo"]))
    if excluidas: avisos.append(f"{len(excluidas)} cartas no las reconoce GatheRs y no se escribirán: {', '.join(x['nombre'] for x in excluidas[:5])}")
    if any(x["etched"] for x in lineas) and _destino(escritor) == "gathers": avisos.append("Hay cartas grabadas (etched): GatheRs no tiene campo de acabado y se cuentan como foil.")
    copias = sum(x["q"] + x["fo"] for x in lineas)
    if not lineas: raise OpError(422, "no queda ninguna carta que escribir")
    if len(lineas) > MAX_FILAS or copias > MAX_COPIAS: raise OpError(422, f"supera el tope por operación ({MAX_FILAS} filas y {MAX_COPIAS} copias): {len(lineas)} filas, {copias} copias")
    for x in lineas:
        if x["previo_q"] < 0 or x["previo_f"] < 0: raise OpError(409, f"«{x['nombre']}» tiene una cantidad negativa en Precons: revisar a mano")
        if x["destino_q"] > MAX_CANT or x["destino_f"] > MAX_CANT:
            raise OpError(409, f"«{x['nombre']}» quedaría en {x['destino_q']} normales y {x['destino_f']} foil en Precons: el máximo por fila es {MAX_CANT}")
    if pid is None: avisos.append("Se creará la colección «Precons» en " + ("Fortuna." if _destino(escritor) == "interno" else "GatheRs."))
    token = secrets.token_urlsafe(32); caduca = _iso(_ahora() + TTL_TOKEN)
    plan = dict(file_name=f["file_name"], nombre=f["nombre"], formato=b.formato, marcar_construido=b.marcar_construido, otra_copia=b.otra_copia, incluir_banquillo=b.incluir_banquillo,
                mazo_id=mazo_id, creara_coleccion=pid is None, destino=_destino(escritor), precons_id=pid, lineas=lineas, excluidas=excluidas, avisos=avisos, ficha=_ficha_min(f))
    with c:
        _limpiar_previas(c)
        cur = c.execute("INSERT INTO escritura(file_name,token,token_caduca,modo,estado,plan,creado,ip) VALUES (?,?,?,?,?,?,?,?)",
                        (f["file_name"], token, caduca, "gathers_y_mazo", "vista_previa", json.dumps(plan, ensure_ascii=False), db.ahora(), ip))
        c.executemany("INSERT INTO escritura_linea(escritura_id,uuid,nombre,previo_q,previo_f,destino_q,destino_f) VALUES (?,?,?,?,?,?,?)",
                      [(cur.lastrowid, x["uuid"], x["nombre"], x["previo_q"], x["previo_f"], x["destino_q"], x["destino_f"]) for x in lineas])
    resumen = {k: v for k, v in plan.items() if k != "ficha"}
    return dict(resumen, id=cur.lastrowid, modo="gathers_y_mazo", token=token, caduca=caduca, totales=dict(filas=len(lineas), copias=copias, nuevas=sum(1 for x in lineas if not (x["previo_q"] or x["previo_f"]))))


def _limpiar_previas(c):
    """Las vistas previas caducadas pasan a 'caducada' (se conservan 1 h para decir «caducó»), después se borran; y no hay más de MAX_PREVIAS vivas."""
    ahora = db.ahora()
    c.execute("UPDATE escritura SET estado='caducada' WHERE estado='vista_previa' AND token_caduca<?", (ahora,))
    c.execute("DELETE FROM escritura WHERE estado='caducada' AND token_caduca<?", (_iso(_ahora() - GRACIA_CADUCADAS),))   # escritura_linea cae en cascada
    c.execute("UPDATE escritura SET estado='caducada' WHERE estado='vista_previa' AND id NOT IN (SELECT id FROM escritura WHERE estado='vista_previa' ORDER BY id DESC LIMIT ?)", (MAX_PREVIAS - 1,))


def _ops_hoy(c):
    desde = _iso(_ahora() - timedelta(days=1))
    return c.execute("SELECT COUNT(*) FROM escritura WHERE estado NOT IN ('vista_previa','caducada') AND creado>=?", (desde,)).fetchone()[0]


def _actuales(g, pid): return {str(r.id): (r.quantity, r.foilQuantity) for r in g.filas(pid, 'Precons')} if pid else {}


def _marcar(c, id_, estado, error=None, fin=False):
    with c: c.execute("UPDATE escritura SET estado=?, error=?, fin=? WHERE id=?", (estado, error, db.ahora() if fin else None, id_))


def _token_gastado(c, r):
    o = operacion(c, r["id"])
    if r["estado"] == "caducada": return OpError(410, "la vista previa caducó: rehazla", operacion=o)
    if r["estado"] == "fallida": return OpError(409, f"esa vista previa ya falló ({o['error']}): rehazla", operacion=o)
    return OpError(409, f"esa vista previa ya se usó: la operación {o['id']} está «{r['estado']}». Mira el historial; no se vuelve a escribir.", operacion=o)


def confirmar(c, token, g, escritor, ip, confirmar_conflicto=False, sync=None):
    """Aplica EXACTAMENTE lo congelado en la vista previa (no acepta líneas del cliente). `sync` es la función que sincroniza (lectura)."""
    if escritor is None: raise OpError(503, "La escritura en GatheRs está apagada (FORTUNA_GATHERS_ESCRITURA).")
    r = c.execute("SELECT id, estado, token_caduca FROM escritura WHERE token=?", (token,)).fetchone()
    if not r:
        with c: db.auditar(c, ip, "precon_token_invalido", "token desconocido")
        raise OpError(404, "token no válido")
    if r["estado"] != "vista_previa": raise _token_gastado(c, r)      # un solo uso: no escribe otra vez
    if r["token_caduca"] < db.ahora():
        _marcar(c, r["id"], "caducada"); raise OpError(410, "la vista previa caducó (10 min): rehazla")
    if _ops_hoy(c) >= MAX_OPS_DIA: raise OpError(429, f"máximo {MAX_OPS_DIA} operaciones por día")
    try:
        with c: n = c.execute("UPDATE escritura SET estado='aplicando' WHERE id=? AND estado='vista_previa'", (r["id"],)).rowcount
    except Exception as e:   # índice un_escritura_viva: ya hay otra operación escribiendo
        raise OpError(409, "hay otra operación en curso") from e
    if n == 0: raise _token_gastado(c, c.execute("SELECT id, estado FROM escritura WHERE id=?", (r["id"],)).fetchone())
    plan = json.loads(c.execute("SELECT plan FROM escritura WHERE id=?", (r["id"],)).fetchone()[0])
    try: _mismo_destino(plan, escritor)
    except OpError: _marcar(c, r["id"], "fallida", "el destino de la escritura cambió desde la vista previa", fin=True); raise
    try:
        try:
            pid = esc.localizar(c, g)
            act = _actuales(g, pid)
            if plan["creara_coleccion"] != (pid is None) or any(act.get(x["uuid"], (0, 0)) != (x["previo_q"], x["previo_f"]) for x in plan["lineas"]):
                _marcar(c, r["id"], "fallida", "la colección cambió desde la vista previa", fin=True)
                raise OpError(409, "la colección Precons cambió: rehaz la vista previa", operacion=operacion(c, r["id"]))
        except (GathersNoResponde, GathersInvalido) as e:
            _marcar(c, r["id"], "fallida", f"GatheRs: {e}", fin=True); raise OpError(502, f"GatheRs: {e}", operacion=operacion(c, r["id"]))
        return _aplicar(c, r["id"], plan, pid, g, escritor, ip, confirmar_conflicto, sync)
    except OpError: raise
    except Exception as e: _salvar(c, r["id"], e); raise


def _aplicar(c, id_, plan, pid, g, escritor, ip, confirmar_conflicto, sync):
    """Escribe las líneas con hecho=0, crea el mazo, sincroniza y (si se pidió) marca construido. Cualquier fallo deja 'parcial'."""
    try:
        if pid is None:
            pid = escritor.crear_coleccion()
            if _destino(escritor) == "gathers": esc.guardar_id(c, pid)
        else: escritor.usar(pid)
        for x in plan["lineas"]:
            if c.execute("SELECT hecho FROM escritura_linea WHERE escritura_id=? AND uuid=?", (id_, x["uuid"])).fetchone()[0]: continue
            _fijar(escritor, g, x, x["destino_q"], x["destino_f"])
            with c: c.execute("UPDATE escritura_linea SET hecho=1 WHERE escritura_id=? AND uuid=?", (id_, x["uuid"]))
    except FALLOS_RED as e:
        _marcar(c, id_, "parcial", f"{type(e).__name__}: {e}", fin=True)
        with c: db.auditar(c, ip, "precon_escritura_parcial", f"op {id_}: {e}")
        raise OpError(502, f"se detuvo a medias: {e}. Puedes reanudar o deshacer.", operacion=operacion(c, id_))
    aviso = None
    try:
        pc.crear_mazo(c, plan["ficha"], plan["formato"], False, False, plan["otra_copia"], mazo_id=plan["mazo_id"], ip=ip)
    except pc.ErrorCrear as e:
        _marcar(c, id_, "parcial", f"el mazo no se pudo crear: {e.msg}", fin=True)
        raise OpError(409, f"las cartas están en GatheRs pero el mazo no se creó: {e.msg}. Puedes reanudar o deshacer.", operacion=operacion(c, id_))
    with c: c.execute("UPDATE escritura SET estado='hecha', mazo_id=?, error=NULL, fin=? WHERE id=?", (plan["mazo_id"], db.ahora(), id_))
    if sync:
        try: sync()
        except Exception as e: aviso = f"El mazo y las cartas están, pero la sincronización falló ({e}); sincroniza a mano."
    construido = False; conflicto = None
    if plan["marcar_construido"]:
        _, disputa, tit = vistas.disputadas(c, plan["mazo_id"])
        if disputa and not confirmar_conflicto: conflicto = dict(disputadas=disputa, titulos=tit)
        else:
            with c: c.execute("UPDATE mazo SET construido=1, construido_en=? WHERE id=?", (db.ahora(), plan["mazo_id"])); construido = True
    with c: db.auditar(c, ip, "precon_escritura_aplicada", f"op {id_} {plan['file_name']} -> {plan['mazo_id']}, {len(plan['lineas'])} filas, construido={int(construido)}")
    return dict(operacion=operacion(c, id_), repetida=False, construido=construido, conflicto=conflicto, aviso=aviso, mazo=vistas.ficha_mazo(c, plan["mazo_id"]))


def _salvar(c, id_, e):
    """Una excepción inesperada con la operación en 'aplicando'/'deshaciendo' la deja 'parcial' (reanudable) en vez de bloquearlo todo."""
    if c.execute("SELECT estado FROM escritura WHERE id=?", (id_,)).fetchone()[0] in ("aplicando", "deshaciendo"):
        _marcar(c, id_, "parcial", f"error inesperado: {type(e).__name__}: {e}", fin=True)


def _cargar(c, id_, estados):
    r = c.execute("SELECT estado, plan FROM escritura WHERE id=?", (id_,)).fetchone()
    if not r: raise OpError(404, "no existe esa operación")
    if r["estado"] not in estados: raise OpError(409, f"la operación está «{r['estado']}»: no se puede hacer eso")
    return json.loads(r["plan"])


def _empezar(c, id_, estado, estados_origen):
    try:
        with c: n = c.execute(f"UPDATE escritura SET estado=?, error=NULL, fin=NULL WHERE id=? AND estado IN ({','.join('?' * len(estados_origen))})", (estado, id_, *estados_origen)).rowcount
    except Exception as e: raise OpError(409, "hay otra operación en curso") from e
    if n == 0: raise OpError(409, "la operación ya no está en un estado que lo permita")


def reanudar(c, id_, g, escritor, ip, confirmar_conflicto=False, sync=None):
    """Vuelve a aplicar las líneas con hecho=0 (las que ya están en destino se marcan sin escribir). Solo desde 'parcial'."""
    if escritor is None: raise OpError(503, "La escritura en GatheRs está apagada (FORTUNA_GATHERS_ESCRITURA).")
    plan = _cargar(c, id_, ("parcial",)); _mismo_destino(plan, escritor); _empezar(c, id_, "aplicando", ("parcial",))
    try: return _reanudar(c, id_, plan, g, escritor, ip, confirmar_conflicto, sync)
    except OpError: raise
    except Exception as e: _salvar(c, id_, e); raise


def _reanudar(c, id_, plan, g, escritor, ip, confirmar_conflicto, sync):
    try:
        pid = esc.localizar(c, g); act = _actuales(g, pid)
        for x in plan["lineas"]:
            if c.execute("SELECT hecho FROM escritura_linea WHERE escritura_id=? AND uuid=?", (id_, x["uuid"])).fetchone()[0]: continue
            if act.get(x["uuid"], (0, 0)) not in ((x["previo_q"], x["previo_f"]), (x["destino_q"], x["destino_f"]), (0, 0)):
                _marcar(c, id_, "parcial", f"{x['nombre']} cambió fuera de Fortuna", fin=True)
                raise OpError(409, f"la colección Precons cambió en «{x['nombre']}»: no se reanuda a ciegas", operacion=operacion(c, id_))
    except (GathersNoResponde, GathersInvalido) as e:
        _marcar(c, id_, "parcial", f"GatheRs: {e}", fin=True); raise OpError(502, f"GatheRs: {e}", operacion=operacion(c, id_))
    return _aplicar(c, id_, plan, pid, g, escritor, ip, confirmar_conflicto, sync)


def deshacer(c, id_, g, escritor, ip, sync=None):
    """Devuelve cada línea de ESTA operación a su `previo`. Si alguna fila ya no está ni en previo ni en destino (ni a medias, 0/0),
    alguien la tocó después: no se deshace nada a ciegas. El mazo local no se borra."""
    if escritor is None: raise OpError(503, "La escritura en GatheRs está apagada (FORTUNA_GATHERS_ESCRITURA).")
    plan = _cargar(c, id_, ("hecha", "parcial")); _mismo_destino(plan, escritor); antes = tuple(c.execute("SELECT estado, error, fin FROM escritura WHERE id=?", (id_,)).fetchone())
    _empezar(c, id_, "deshaciendo", ("hecha", "parcial"))
    try: return _deshacer(c, id_, plan, g, escritor, ip, sync)
    except OpError:
        if c.execute("SELECT estado FROM escritura WHERE id=?", (id_,)).fetchone()[0] == "deshaciendo":   # rechazada sin haber escrito nada: el estado no cambia
            with c: c.execute("UPDATE escritura SET estado=?, error=?, fin=? WHERE id=?", (*antes, id_))
        raise
    except Exception as e: _salvar(c, id_, e); raise


def _deshacer(c, id_, plan, g, escritor, ip, sync):
    try:
        pid = esc.localizar(c, g)
        if pid is None: raise OpError(409, "la colección Precons ya no existe")
        escritor.usar(pid); act = _actuales(g, pid)
        cambiadas = [x["nombre"] for x in plan["lineas"] if act.get(x["uuid"], (0, 0)) not in ((x["previo_q"], x["previo_f"]), (x["destino_q"], x["destino_f"]), (0, 0))]
        if cambiadas:
            raise OpError(409, "la colección cambió después de esta operación (" + ", ".join(cambiadas[:5]) + "): no se deshace a ciegas", operacion=operacion(c, id_))
        for x in plan["lineas"]:
            _fijar(escritor, g, x, x["previo_q"], x["previo_f"])
            with c: c.execute("UPDATE escritura_linea SET hecho=0 WHERE escritura_id=? AND uuid=?", (id_, x["uuid"]))
    except OpError:
        raise
    except FALLOS_RED as e:
        _marcar(c, id_, "parcial", f"al deshacer: {type(e).__name__}: {e}", fin=True)
        raise OpError(502, f"se detuvo a medias al deshacer: {e}. Vuelve a pulsar Deshacer.", operacion=operacion(c, id_))
    _marcar(c, id_, "deshecha", fin=True)
    with c: db.auditar(c, ip, "precon_escritura_deshecha", f"op {id_} {plan['file_name']}, {len(plan['lineas'])} filas")
    aviso = None
    if sync:
        try: sync()
        except Exception as e: aviso = f"Se deshizo, pero la sincronización falló ({e})."
    mid = plan["mazo_id"]; existe = bool(c.execute("SELECT 1 FROM mazo WHERE id=?", (mid,)).fetchone())
    if existe and c.execute("SELECT construido FROM mazo WHERE id=?", (mid,)).fetchone()[0]:
        aviso = (aviso + " " if aviso else "") + f"El mazo «{plan['nombre']}» está marcado como construido y sus cartas ya no están en Precons: pasará a «inconsistente» hasta que lo desmarques o repongas las cartas."
    return dict(operacion=operacion(c, id_), aviso=aviso or (f"El mazo «{plan['nombre']}» sigue en Fortuna ({mid}); elimínalo si ya no lo quieres." if existe else None))
