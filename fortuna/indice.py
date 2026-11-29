"""Indexación perezosa de los ficheros de mazo de MTGJSON (comandantes y cartas) y búsqueda sobre la caché.
Solo por acción del usuario. Un único hilo, una descarga por segundo como máximo, secuencial y cancelable."""
import json, threading, time
from . import db, mtgjson as mj

INTERVALO = 1.0
ESPERAS = (1, 2, 4, 8)       # reintentos tras 429/5xx/red: 1 intento + 4 reintentos
MAX_ERRORES_SEGUIDOS = 5
TIPO_COMMANDER = "Commander Deck"
TOLERANCIA_COMMANDER = 0     # paso 1: los 206 Commander Deck reales suman 100 (1 comandante + 99)


class IndiceOcupado(Exception):
    pass


def indexar_uno(c, cli, file_name) -> dict:
    """Descarga, valida y guarda UN mazo (se guarda en cuanto se valida). MtgjsonError si no cuadra: no se guarda nada."""
    fila = c.execute("SELECT tipo FROM precon WHERE file_name=?", (file_name,)).fetchone()
    if not fila: raise mj.MtgjsonError("ese precon no está en la lista descargada")
    m = cli.mazo(file_name)
    if fila["tipo"] == TIPO_COMMANDER and abs(m["total"] - 100) > TOLERANCIA_COMMANDER:
        raise mj.MtgjsonError(f"{file_name}: un Commander Deck suma {m['total']} copias (esperado 100 ± {TOLERANCIA_COMMANDER}); no se indexa")
    nombres = "|" + "|".join(sorted({x["nombre"].casefold() for x in m["cartas"] if x["z"] != "side"} | {n.casefold() for n in m["comandantes"]})) + "|"
    with c:
        c.execute("INSERT OR REPLACE INTO precon_detalle VALUES (?,?,?,?,?,?)",
                  (file_name, json.dumps(m["comandantes"], ensure_ascii=False), json.dumps(m["cartas"], ensure_ascii=False), nombres, m["total"], db.ahora()))
    return m


def pendientes(c, alcance, file_name=None, code=None) -> list:
    """file_names a indexar. 'mazo' fuerza la descarga; 'set' y 'commander' solo piden los que faltan."""
    if alcance == "mazo":
        return [file_name] if c.execute("SELECT 1 FROM precon WHERE file_name=?", (file_name,)).fetchone() else []
    sql = "SELECT p.file_name FROM precon p LEFT JOIN precon_detalle d ON d.file_name=p.file_name WHERE d.file_name IS NULL AND "
    if alcance == "set": filas = c.execute(sql + "p.code=? COLLATE NOCASE ORDER BY p.file_name", (code,))
    else: filas = c.execute(sql + "p.tipo=? ORDER BY p.lanzamiento DESC, p.file_name", (TIPO_COMMANDER,))
    return [r[0] for r in filas]


class Indexador:
    def __init__(self, ruta_db, cliente, dormir=time.sleep, reloj=time.monotonic):
        self.ruta, self._cliente, self._dormir, self._reloj = str(ruta_db), cliente, dormir, reloj
        self._ultima = None; self._hilo = None; self._cancelar = threading.Event(); self._lock = threading.Lock()
        self._e = dict(estado="inactivo", alcance=None, hecho=0, total=0, actual=None, errores_seguidos=0, errores=[], error=None)

    def estado(self) -> dict:
        with self._lock: return dict(self._e, errores=list(self._e["errores"]))

    def _set(self, **kw):
        with self._lock: self._e.update(kw)

    def iniciar(self, alcance, lista) -> dict:
        with self._lock:
            if self._hilo and self._hilo.is_alive(): raise IndiceOcupado("ya se está indexando")
            self._cancelar.clear()
            self._e = dict(estado="corriendo", alcance=alcance, hecho=0, total=len(lista), actual=None, errores_seguidos=0, errores=[], error=None)
            self._hilo = threading.Thread(target=self._correr, args=(list(lista),), daemon=True); self._hilo.start()
        return self.estado()

    def cancelar(self) -> bool:
        vivo = bool(self._hilo and self._hilo.is_alive()); self._cancelar.set(); return vivo

    def esperar(self, seg=30):
        if self._hilo: self._hilo.join(seg)

    def _limitar(self):
        if self._ultima is not None:
            falta = INTERVALO - (self._reloj() - self._ultima)
            if falta > 0: self._dormir(falta)
        self._ultima = self._reloj()

    def _uno(self, c, fn):
        """Reintenta solo lo reintentable, con backoff; devuelve None si va bien o el MtgjsonError final."""
        for i in range(len(ESPERAS) + 1):
            self._limitar()
            try: indexar_uno(c, self._cliente(), fn); return None
            except mj.MtgjsonError as e:
                if not e.reintentable or i == len(ESPERAS) or self._cancelar.is_set(): return e
                self._dormir(ESPERAS[i])

    def _correr(self, lista):
        c = db.conectar(self.ruta); estado = "hecho"
        try:
            for fn in lista:
                if self._cancelar.is_set(): estado = "cancelado"; break
                self._set(actual=fn)
                e = self._uno(c, fn)
                if e is None: self._set(hecho=self._e["hecho"] + 1, errores_seguidos=0); continue
                with self._lock: self._e["errores"].append(f"{fn}: {e}"); self._e["errores_seguidos"] += 1; seguidos = self._e["errores_seguidos"]
                if seguidos >= MAX_ERRORES_SEGUIDOS:
                    estado = "abortado"; self._set(error=f"{seguidos} errores seguidos: se detiene. Último: {e}"); break
            else:
                if self._cancelar.is_set(): estado = "cancelado"
        except Exception as e:  # nunca dejar el estado en 'corriendo'
            estado = "abortado"; self._set(error=f"{type(e).__name__}: {e}")
        finally:
            c.close(); self._set(estado=estado, actual=None)


def buscar(c, q="", tipo="", set_="", indexado=None, limite=30, desde=0, excluidos=()) -> dict:
    """Busca en la caché de DeckList y, para los indexados, en comandantes y en cualquier carta del mazo.
    tipo='' = todos los jugables (todos menos `excluidos`). sin_indexar cuenta los no indexados dentro de tipo/set, sin mirar q."""
    q = q.strip().casefold(); set_ = set_.strip().upper()
    filas = c.execute("SELECT p.*, d.comandantes, d.nombres, d.total FROM precon p LEFT JOIN precon_detalle d ON d.file_name=p.file_name").fetchall()
    tipos = {}
    for f in filas: tipos[f["tipo"]] = tipos.get(f["tipo"], 0) + 1
    base = [f for f in filas if (f["tipo"] == tipo if tipo else f["tipo"] not in excluidos) and (not set_ or f["code"].upper() == set_)]
    out = []
    for f in base:
        idx = f["comandantes"] is not None; coms = json.loads(f["comandantes"]) if idx else []
        if indexado is not None and idx != indexado: continue
        coincide = None
        if q:
            if q in f["nombre"].casefold() or q in f["code"].casefold() or q in f["file_name"].casefold(): coincide = "nombre"
            elif any(q in x.casefold() for x in coms): coincide = "comandante"
            elif idx and q in f["nombres"]: coincide = "carta"
            else: continue
        out.append(dict(file_name=f["file_name"], code=f["code"], nombre=f["nombre"], tipo=f["tipo"], lanzamiento=f["lanzamiento"],
                        indexado=idx, comandantes=coms, copias=f["total"], coincide=coincide))
    out.sort(key=lambda x: (x["lanzamiento"] or "", x["nombre"]), reverse=True)
    return dict(total=len(out), filas=out[desde:desde + limite], sin_indexar=sum(f["comandantes"] is None for f in base),
                tipos=[dict(tipo=k, n=v) for k, v in sorted(tipos.items(), key=lambda kv: (-kv[1], kv[0]))],
                sets=sorted({f["code"] for f in filas}))
