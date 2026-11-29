"""Trabajos en segundo plano: lanza generador/run.py (lista de argumentos, nunca shell=True), uno a la vez, con huella,
tiempo máximo, cancelar y recuperación tras reinicio."""
import hashlib, json, os, shutil, sqlite3, subprocess, sys, threading, time
from collections import Counter
from pathlib import Path
from . import consistencia as cs, db, disponibilidad as disp, inventario, juegos, mazos as mz, meta as mt, precios as pr, scryfall as sf, vistas
from .mazos import GENERADOR
import temas   # generador/temas.py (puro): mazos.py ya puso generador/ en sys.path

MAX_SEG = 45 * 60


class TrabajoEnCurso(Exception):
    def __init__(self, t): super().__init__("ya hay un trabajo en curso"); self.trabajo = t


MAX_OBLIGATORIAS = 10


def libres(c, todas=False) -> dict:
    """Copias libres por nombre (≥0, sin básicas): las tuyas menos las de los mazos construidos (todas: sin restar)."""
    own = inventario.own(c)
    lista = [disp.Mazo(r["id"], mz.cartas_de(c, r["id"]), True) for r in c.execute("SELECT id FROM mazo WHERE construido=1 AND juego='mtg'")]
    res = disp.calcular(own, lista)
    return {n: max(0, q - (0 if todas else res.usado[n])) for n, q in own.items() if n not in disp.BAS}


def _redondeo(cen) -> dict:
    """Las copias de la lista media de un arquetipo tal como se montaría: las de ≥ 0,5 copias medias, redondeadas (como mínimo 1)."""
    return {n: max(1, int(q + .5)) for n, q in cen.items() if q >= .5 and n not in disp.BAS}


def _arquetipos(res) -> list:
    """Los arquetipos del resumen del meta con su tier y su lista media (centroide)."""
    cen = {a["nombre"]: a["centroide"] for a in res.get("arquetipos", [])}
    return [dict(nombre=a["nombre"], tier=a["tier"], cuota=a["cuota"], wr=a["wr"], centroide=cen[a["nombre"]]) for a in mt.arquetipos(res)]


def _datos(c, nombres) -> list:
    """Un registro de Scryfall por nombre (de la caché) de esos nombres."""
    ns = tuple(nombres)
    if not ns: return []
    return [json.loads(r[0]) for r in c.execute("SELECT MAX(datos) FROM carta_scryfall WHERE json_extract(datos,'$.name') IN "
                                                f"({','.join('?' * len(ns))}) GROUP BY json_extract(datos,'$.name') ORDER BY 1", ns)]


def construir_entrada(c, opciones=None, formato=None) -> dict:
    """cartas: registros de las impresiones poseídas (forma cards_full); libre: copias libres por nombre (≥0). opciones (las de Generar, ver
    comprobar): todas cuenta también las copias de los mazos construidos; sin_tener añade una impresión de cada carta de la caché de
    Scryfall; presupuesto lleva el precio por nombre (céntimos). Con el meta del formato descargado (fortuna/meta.py), meta lleva la presencia
    de cada carta en torneos y, con arquetipo o tier 1–3, las listas medias (y los datos de sus cartas, aunque no las tengas). Sin opciones
    ni meta, la entrada es la de siempre (misma huella)."""
    o = dict(opciones or {})
    cartas = [json.loads(r[0]) for r in c.execute(
        "SELECT DISTINCT s.datos FROM fila_coleccion f JOIN impresion i ON i.gathers_id=f.impresion_id "
        "JOIN carta_scryfall s ON s.set_code=i.set_code AND s.collector=i.collector WHERE f.cantidad+f.foil>0 ORDER BY s.set_code, s.collector")]
    libre = libres(c, o.get("todas"))
    if o.get("sin_tener"):
        vistos = {x["name"] for x in cartas}
        cartas += [d for d in (json.loads(r[0]) for r in c.execute("SELECT MAX(datos) FROM carta_scryfall GROUP BY json_extract(datos,'$.name') ORDER BY 1"))
                   if d.get("name") and d["name"] not in vistos]
    e = {"cartas": cartas, "libre": libre}
    if o: e["opciones"] = o
    if o.get("presupuesto") is not None: e["precios"] = pr.precio_nombre(c)
    res = mt.leer(mt.ruta_de(c, formato)) if formato in mt.FORMATOS else None
    if res:
        meta = {}
        if o.get("arquetipo") or (o.get("tier") or 9) <= 3:
            arqs = _arquetipos(res)
            if o.get("arquetipo"): meta["arquetipo"] = next((a for a in arqs if a["nombre"] == o["arquetipo"]), None)
            else: meta["arquetipos"] = arqs
            vistos = {x["name"] for x in cartas}
            cartas += _datos(c, sorted({n for a in ([meta["arquetipo"]] if o.get("arquetipo") else arqs) if a for n in a["centroide"]} - vistos))
        nombres = {x["name"] for x in cartas}
        meta["presencia"] = {n: p for n, p, _ in res.get("cartas", []) if n in nombres}
        e["meta"] = meta
    return e


def _nombre_ci(ci): return " y ".join(cs.NOMBRE_COLOR[x] for x in ci) or "incolora"


def comprobar(formato, entrada) -> None:
    """Lo que el generador no puede arreglar solo, dicho antes de lanzarlo (ValueError con la frase para la pantalla): obligatorias sin datos,
    que no tienes libres, no legales en el formato, fuera de los colores pedidos o de la identidad del comandante, o que ya no caben en el
    presupuesto; y un tema que no existe."""
    o = entrada.get("opciones") or {}; nf = cs.FORMATOS[formato][0]
    info = {}
    for x in entrada["cartas"]: info.setdefault(x["name"], x)
    if o.get("tema") and o["tema"] not in temas.nombres(): raise ValueError("ese tema no existe")
    obl = o.get("obligatorias") or []
    if (o.get("arquetipo") or o.get("tier")) and formato in cs.MANDO:
        raise ValueError(f"el tier y los arquetipos del meta son de los formatos de 60 cartas sin comandante, no de {nf}")
    if o.get("arquetipo"):
        if formato not in mt.FORMATOS: raise ValueError(f"Fortuna no tiene datos del meta de {nf}: no hay arquetipos con los que montar el mazo")
        if "meta" not in entrada: raise ValueError(f"no hay datos del meta de {nf}: actualiza el meta en Inventario")
        if not entrada["meta"].get("arquetipo"): raise ValueError(f"«{o['arquetipo']}» ya no está entre los arquetipos del meta de {nf}: vuelve a elegir uno")
        if obl or o.get("tema") or o.get("colores"):
            raise ValueError("con «Basado en un arquetipo del meta» las cartas, los colores y el plan salen del arquetipo: quita las cartas obligatorias, los colores y el tema")
    if (o.get("tier") or 9) <= 3 and "meta" not in entrada:
        raise ValueError(f"Tier {o['tier']} o mejor necesita los datos del meta de {nf}: actualiza el meta en Inventario")
    if len(obl) > MAX_OBLIGATORIAS: raise ValueError(f"como mucho {MAX_OBLIGATORIAS} cartas obligatorias")
    pedidos = "".join(x for x in "WUBRG" if x in (o.get("colores") or ""))
    for n in obl:
        d = info.get(n)
        if d is None:
            raise ValueError(f"«{n}»: " + ("Fortuna no tiene sus datos de Scryfall todavía" if o.get("sin_tener") else
                                            "no la tienes en la colección; marca «Incluir cartas que no tengo» para generar en torno a ella"))
        lg = d.get("lg", {}).get(formato)
        if lg is None: raise ValueError(f"«{n}»: su caché de Scryfall no dice si es legal en {nf}; actualiza los precios para refrescarla")
        if lg == "banned": raise ValueError(f"«{n}» está prohibida en {nf}")
        if lg not in ("legal", "restricted"): raise ValueError(f"«{n}» no es legal en {nf}")
        if n not in disp.BAS and not o.get("sin_tener") and entrada["libre"].get(n, 0) <= 0:
            raise ValueError(f"no te quedan copias libres de «{n}»: están en mazos construidos. Marca «Contar también las cartas de mazos "
                             "construidos» o «Incluir cartas que no tengo»")
        if o.get("colores") and not set(d.get("ci", "")) <= set(pedidos):
            raise ValueError(f"«{n}» es de color {_nombre_ci(d.get('ci', ''))} y no entra en los colores elegidos")
    if formato in cs.MANDO and obl:
        cmd = next((n for n in obl if _comandante(info[n], formato)), None)
        if cmd:
            for n in obl:
                if not set(info[n].get("ci", "")) <= set(info[cmd].get("ci", "")):
                    raise ValueError(f"«{n}» queda fuera de la identidad de color de «{cmd}» ({_nombre_ci(info[cmd].get('ci', ''))})")
            if o.get("colores") and o.get("modo") == "exacto" and set(info[cmd].get("ci", "")) != set(pedidos):
                raise ValueError(f"con «Exactamente» los colores tienen que ser los de «{cmd}» ({_nombre_ci(info[cmd].get('ci', ''))})")
    if o.get("presupuesto") is not None and o.get("sin_tener"):
        q = 1 if formato in cs.MANDO else cs.FORMATOS[formato][3]; precios = entrada.get("precios") or {}   # copias que pone barrido
        falta = {n: q - entrada["libre"].get(n, 0) for n in obl if n not in disp.BAS and entrada["libre"].get(n, 0) < q}
        if any(n not in precios for n in falta): raise ValueError("con presupuesto, las cartas obligatorias que te faltan necesitan precio: actualiza los precios")
        if sum(precios[n] * k for n, k in falta.items()) > o["presupuesto"]:
            raise ValueError("solo las cartas obligatorias que te faltan ya pasan del presupuesto")


def arquetipos_generar(c, formato, todas=False) -> dict:
    """Para «Basado en un arquetipo del meta»: los arquetipos del formato (mejor tier y más cuota primero) con tier, cuota, winrate, una carta
    representativa (con foto si Fortuna la tiene) y cuántas copias de su lista media tienes libres. con_meta False sin meta descargado."""
    if formato not in mt.FORMATOS: return dict(meta_existe=False, con_meta=False, arquetipos=[])
    ruta = mt.ruta_de(c, formato); res = mt.leer(ruta)
    if res is None: return dict(meta_existe=True, con_meta=False, arquetipos=[])
    libre, pres, out = libres(c, todas), {n: p for n, p, _ in res.get("cartas", [])}, []
    for a in _arquetipos(res):
        q, cen = _redondeo(a["centroide"]), a.pop("centroide")
        # la más suya: muchas copias en esta lista y poca presencia en el resto del meta (no la fetch que juega todo el mundo)
        rep = max(q, key=lambda n: (cen[n] * (1 - pres.get(n, 0)), n)) if q else None
        out.append(dict(a, carta=rep, tienes=sum(min(k, libre.get(n, 0)) for n, k in q.items()), total=sum(q.values())))
    fotos = {}
    if juegos.imagenes("mtg") and out:
        ns = tuple({a["carta"] for a in out if a["carta"]})
        fotos = dict(c.execute("SELECT json_extract(datos,'$.name'), MAX(json_extract(datos,'$.img')) FROM carta_scryfall "
                               f"WHERE json_extract(datos,'$.name') IN ({','.join('?' * len(ns))}) GROUP BY 1", ns).fetchall())
    for a in out: a["img"] = fotos.get(a["carta"])
    est = mt.estado(ruta)
    return dict(meta_existe=True, con_meta=True, nombre=res.get("nombre"), fecha_datos=est["fecha_datos"], viejo=est["viejo"],
                arquetipos=sorted(out, key=lambda a: (a["tier"], -a["cuota"], a["nombre"])))


def completar_datos(c, cliente, formato, arquetipo) -> int:
    """Antes de montar un arquetipo: pide a Scryfall (por nombre) los datos de las cartas de su lista media que Fortuna aún no conoce, para
    saber su tipo, colores y legalidad aunque no las tengas. Si Scryfall no responde, se sigue sin ellas. Devuelve cuántas guardó."""
    res = mt.leer(mt.ruta_de(c, formato)) if formato in mt.FORMATOS else None
    a = next((x for x in (res or {}).get("arquetipos", []) if x["nombre"] == arquetipo), None)
    if not a: return 0
    faltan = sorted(set(a["centroide"]) - {x["name"] for x in _datos(c, a["centroide"])})
    if not faltan: return 0
    try: cartas, _ = cliente.coleccion([{"name": n} for n in faltan])
    except sf.ScryfallNoDisponible: return 0
    sf.guardar(c, cartas)
    return len(cartas)


def _comandante(d, formato):
    """Lo mismo que barrido.es_comandante, sin cargar el generador."""
    t = (d.get("tl") or "").split(" // ")[0]
    if formato == "oat": return "Planeswalker" in t
    return ("Legendary" in t and ("Creature" in t or (formato == "bra" and "Planeswalker" in t))) or "can be your commander" in (d.get("ot") or "").lower()


def huella(entrada: dict, formato: str) -> str:
    fuentes = hashlib.sha256()
    for f in sorted(GENERADOR.glob("*.py")): fuentes.update(f.name.encode() + f.read_bytes())
    e = hashlib.sha256(json.dumps([formato, entrada], sort_keys=True, ensure_ascii=False).encode())
    return e.hexdigest() + fuentes.hexdigest()


def comando(formato, entrada, salida):
    return ["nice", "-n", "10", sys.executable, "run.py", "--formato", formato, "--entrada", str(entrada), "--salida", str(salida)]


class Gestor:
    def __init__(self, ruta_db, dir_trabajos, cmd=comando, max_seg=MAX_SEG):
        self.ruta, self.dir, self.cmd, self.max_seg = str(ruta_db), Path(dir_trabajos), cmd, max_seg
        self._procs, self._razon = {}, {}
        self.gracia = 5  # s entre terminate y kill
        self._hilos = {}

    def recuperar(self):
        """Al arrancar: lo que quedó vivo pasa a fallido (el proceso hijo murió con el contenedor)."""
        c = db.conectar(self.ruta)
        with c:
            c.execute("UPDATE trabajo SET estado='fallido', error='reinicio del contenedor', fin=? WHERE estado IN ('en_cola','corriendo')", (db.ahora(),))

    def vivo(self, c):
        r = c.execute("SELECT * FROM trabajo WHERE estado IN ('en_cola','corriendo')").fetchone()
        return dict(r) if r else None

    def lanzar(self, c, formato, opciones=None):
        """Devuelve (trabajo, desde_cache). Lanza TrabajoEnCurso si ya hay uno vivo y ValueError (con la frase) si las opciones no valen."""
        if formato not in cs.FORMATOS: raise ValueError("formato")
        entrada = construir_entrada(c, opciones, formato); comprobar(formato, entrada); h = huella(entrada, formato)
        previo = c.execute("SELECT * FROM trabajo WHERE estado='hecho' AND huella=? AND formato=? ORDER BY id DESC LIMIT 1", (h, formato)).fetchone()
        if previo and c.execute("SELECT 1 FROM mazo WHERE trabajo_id=?", (previo["id"],)).fetchone():
            return dict(previo), True
        try:
            with c:
                cur = c.execute("INSERT INTO trabajo(formato,huella,estado,inicio) VALUES (?,?,'en_cola',?)", (formato, h, db.ahora()))
        except sqlite3.IntegrityError:
            raise TrabajoEnCurso(self.vivo(c))
        id_ = cur.lastrowid; d = self.dir / str(id_); d.mkdir(parents=True, exist_ok=True)
        (d / "entrada.json").write_text(json.dumps(entrada, ensure_ascii=False), encoding="utf-8")
        try:
            with open(d / "stderr.txt", "w") as err:  # el hijo hereda su copia; la nuestra se cierra aquí
                proc = subprocess.Popen(self.cmd(formato, d / "entrada.json", d / "salida.json"), cwd=GENERADOR, text=True,
                                        stdout=subprocess.PIPE, stderr=err,
                                        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "FORTUNA_ENTRADA": str(d / "entrada.json"),
                                             **{k: os.environ[k] for k in ("SYSTEMROOT",) if k in os.environ}})   # Windows: sin SYSTEMROOT el hijo puede no arrancar
        except OSError as e:
            with c: c.execute("UPDATE trabajo SET estado='fallido', error=?, fin=? WHERE id=?", (f"no arranca: {e}", db.ahora(), id_))
            return dict(c.execute("SELECT * FROM trabajo WHERE id=?", (id_,)).fetchone()), False
        self._procs[id_] = proc
        with c: c.execute("UPDATE trabajo SET estado='corriendo', pid=? WHERE id=?", (proc.pid, id_))
        t = threading.Thread(target=self._vigilar, args=(id_, formato, proc, d, entrada), daemon=True)
        self._hilos[id_] = t; t.start()
        return dict(c.execute("SELECT * FROM trabajo WHERE id=?", (id_,)).fetchone()), False

    def esperar(self, id_, seg=60):
        t = self._hilos.get(id_)
        if t: t.join(seg)

    def cancelar(self, id_):
        p = self._procs.get(id_)
        if p and p.poll() is None:
            self._razon[id_] = "cancelado"; self._terminar(p); return True
        return False

    def _terminar(self, proc):
        proc.terminate()
        t = threading.Timer(self.gracia, lambda: proc.poll() is None and proc.kill()); t.daemon = True; t.start()

    def _matar(self, id_, proc):
        if proc.poll() is None:
            self._razon[id_] = "tiempo máximo"; self._terminar(proc)

    def _vigilar(self, id_, formato, proc, d, entrada):
        c = db.conectar(self.ruta); rss = None
        timer = threading.Timer(self.max_seg, self._matar, (id_, proc)); timer.start()
        try:
            for linea in proc.stdout:
                try: m = json.loads(linea)
                except ValueError: continue
                if "hecho" in m:
                    with c: c.execute("UPDATE trabajo SET hecho=?, total=? WHERE id=? AND estado='corriendo'", (int(m["hecho"]), int(m["total"]), id_))
                if "rss_max_kb" in m: rss = int(m["rss_max_kb"])
            rc = proc.wait()
        finally:
            timer.cancel()
        razon = self._razon.pop(id_, None)
        try:
            if razon == "cancelado":
                estado, error = "cancelado", None
            elif razon:
                estado, error = "fallido", razon
            elif rc != 0:
                cola = (d / "stderr.txt").read_text(errors="replace")[-500:]
                estado, error = "fallido", f"el generador terminó con código {rc}: {cola}"
            else:
                guardados, desc, notas = self._guardar(c, id_, formato, d / "salida.json", entrada)
                o = entrada.get("opciones") or {}
                estado, error = "hecho", "; ".join(([f"{desc} mazos descartados por no pasar la validación"] if desc else []) + notas) or None
                if not guardados and o.get("arquetipo"):
                    error = (f"No se ha podido montar «{o['arquetipo']}»: no hay bastantes cartas legales de sus colores" + ("" if o.get("sin_tener") else
                             " entre las que tienes libres. Prueba con «Incluir cartas que no tengo»") + (f" ({error})" if error else ""))
                elif not guardados:
                    error = ("No ha salido ningún mazo con estas opciones: no hay bastantes cartas legales en ese formato y esos colores"
                             + ("" if (entrada.get("opciones") or {}).get("sin_tener") else " entre las que tienes libres") + ". Prueba con más colores, sin tema o con «Incluir cartas que no tengo»"
                             + (f" ({error})" if error else ""))
        except Exception as e:  # nunca dejar el trabajo en 'corriendo'
            estado, error = "fallido", f"{type(e).__name__}: {e}"
        with c:
            c.execute("UPDATE trabajo SET estado=?, error=?, fin=?, rss_max_kb=? WHERE id=?", (estado, error, db.ahora(), rss, id_))
        self._procs.pop(id_, None); shutil.rmtree(d, ignore_errors=True)

    def _guardar(self, c, id_, formato, salida, entrada):
        """Valida cada mazo (validar_mazo con las copias LIBRES); descarta los que no pasan. Sustituye solo las
        sugerencias no guardadas del mismo formato; guardadas, favoritas y construidas no se tocan."""
        recs = json.loads(Path(salida).read_text(encoding="utf-8"))["mazos"]
        o = entrada.get("opciones") or {}; info = {x["name"]: x for x in entrada["cartas"]}; label = cs.FORMATOS[formato][0]
        libre = Counter({n: 10**6 for n in info}) if o.get("sin_tener") else Counter(entrada["libre"])   # sin_tener: «Qué te falta» lo dice la ficha
        col_ = mz.columna("mtg", formato)
        buenos, descartados = [], 0
        for r in recs:
            probs, _ = mz.validar_mazo(r["t"], label, r["txt"], info, libre)
            if probs: descartados += 1; print(f"trabajo {id_}: mazo {r['t']!r} descartado: {probs[:3]}", file=sys.stderr)
            else: buenos.append(r)
        buenos, notas = self._por_tier(c, formato, buenos, info, entrada)
        with c:
            c.execute("DELETE FROM mazo WHERE origen='generado' AND guardado=0 AND favorito=0 AND construido=0 AND juego='mtg' "
                      "AND (formato=? OR trabajo_id IN (SELECT id FROM trabajo WHERE formato=?))", (formato, formato) if col_ == formato else ("", formato))
            for i, r in enumerate(buenos, 1):
                if all("gc" in info[n] for s in mz.parse(r["txt"]).values() for n in s if n in info):
                    r["verificado_en"] = db.ahora()
                if col_ != formato: r["formato_real"] = formato
                if o: r["opciones"] = o
                mz._insertar(c, f"gen-{id_}-{i}", col_, r, "generado", trabajo_id=id_, guardado=0)
        return len(buenos), descartados, notas

    def _por_tier(self, c, formato, recs, info, entrada):
        """Formatos de 60 cartas: tier estimado de cada propuesta (el de la ficha, meta.tier). Fuera las de Tier 6 (no funcionan); con tier
        objetivo, solo las que llegan (si alguna llega), las mejores primero y como mucho 10. A las de un arquetipo les pone su parecido real
        con la lista media y «Te falta para clavarlo» (cartas y precio). Devuelve (propuestas, notas para la pantalla)."""
        if formato not in vistas.TIER_FMT: return recs, []
        o = entrada.get("opciones") or {}; m = entrada.get("meta") or {}; notas = []
        cen = {a["nombre"]: a["centroide"] for a in [m.get("arquetipo"), *(m.get("arquetipos") or [])] if a}
        con = []
        for r in recs:
            cartas = Counter()
            for s in mz.parse(r["txt"]).values(): cartas.update(s)
            cons = cs.analizar(cartas, cartas, info, [formato])
            con.append((r, vistas._tier(c, cartas, formato, cons, vistas._poder(cartas, formato, info, None)["poder"]), cartas))
        t6 = sum(t["tier"] == 6 for _, t, _ in con); con = [x for x in con if x[1]["tier"] < 6]
        if t6: notas.append(f"{t6} descartados por Tier 6 (no funcionan: maná o mano inicial)")
        if o.get("tier"):
            llegan = [x for x in con if x[1]["tier"] <= o["tier"]]
            if llegan: con = llegan
            elif con: notas.append(f"Ninguna propuesta llega a Tier {o['tier']} con estas cartas; la mejor es Tier {min(t['tier'] for _, t, _ in con)}")
            con = sorted(con, key=lambda x: (x[1]["tier"], -(x[0].get("q") or 0)))[:10]
        precios = None
        for r, t, cartas in con:
            a = r.get("arq")
            if not a or a["nombre"] not in cen: continue
            if precios is None: precios = pr.precio_nombre(c)
            quiere = _redondeo(cen[a["nombre"]]); pres = m.get("presencia") or {}
            falta = sorted(((n, k - entrada["libre"].get(n, 0)) for n, k in quiere.items() if k > entrada["libre"].get(n, 0)), key=lambda x: (-pres.get(x[0], 0), x[0]))
            a.update(parecido=round(mt.jaccard({n: q for n, q in cartas.items() if n not in mt.BASICAS}, cen[a["nombre"]]), 3),
                     faltan=[dict(nombre=n, copias=k, precio=precios.get(n)) for n, k in falta], moneda=pr.moneda(),
                     total=sum(k * precios[n] for n, k in falta if n in precios), sin_precio=sum(k for n, k in falta if n not in precios))
        return [r for r, _, _ in con], notas
