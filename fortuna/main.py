"""API de Fortuna. Solo responde JSON; la web (static/) pinta todo con textContent."""
import ipaddress, json, os, threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Path as Ruta, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .juegos import pokemon_mazos as pkm, riftbound_mazos as rbm
from . import juegos, combos as cb, meta as mt, constructor as ks, compras as cp, deseos as ds, precios as pr, precons_interno as pi, buscador as bs, cli, coleccion as col, db, escritura as esc, operaciones as op, gathers as gt, gathers_escritura as ge, indice, precons as pc, inventario as inv, mazos as mz, mtgjson as mj, nombres as nm, reportes as rp, scryfall as sf, trabajos as tr, vistas
from .gathers import GathersInvalido, GathersNoResponde

RAIZ = Path(__file__).resolve().parent.parent
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:{img}; font-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def imagenes(juego="mtg") -> bool:
    """FORTUNA_IMAGENES=0 apaga las imágenes de cartas (el navegador deja de pedir nada a Scryfall ni a otro CDN); ver juegos.imagenes."""
    return juegos.imagenes(juego)


def csp() -> str:
    """img-src con un host por cada juego activo con imágenes encendidas (solo Magic: el mismo de siempre)."""
    return CSP.format(img="".join(" " + h for k, m in juegos.activos().items() if imagenes(k) for h in m.img_hosts))
ESCRIBE = {"POST", "PUT", "PATCH", "DELETE"}
MAX_ID = 2**63 - 1   # INTEGER de SQLite: un número mayor daba OverflowError (500) en vez de 422
Id = Annotated[int, Ruta(ge=0, le=MAX_ID)]
SUFIJOS_LAN = (".local", ".lan", ".home.arpa", ".ts.net", ".internal")


def host_permitido(host: str, extra=()) -> bool:
    """Frena el DNS rebinding: solo IP, localhost, nombres sin punto (LAN), sufijos de red local/tailnet o FORTUNA_HOSTS."""
    h = (host or "").lower()
    h = h[1:h.index("]")] if h.startswith("[") and "]" in h else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
    if not h: return False
    try: ipaddress.ip_address(h); return True
    except ValueError: pass
    return "." not in h or h.endswith(SUFIJOS_LAN) or h in extra or h == "localhost"


class Cuerpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Confirmar(Cuerpo): confirmar: bool = False
class Borrar(Cuerpo): confirmar: bool = False; acepto_importado: bool = False
class Valor(Cuerpo): valor: bool
class Tachada(Cuerpo): nombre: str = Field(max_length=200); valor: bool
FORMATOS_MTG = Literal["std", "pio", "his", "tim", "mod", "leg", "vin", "pau", "bra", "com", "oat"]   # los de consistencia.FORMATOS
class NuevoTrabajo(Cuerpo):
    """Generar de Magic: el formato y las «Opciones extra» (trabajos.comprobar dice en una frase lo que no vale)."""
    formato: FORMATOS_MTG
    colores: str = Field("", pattern=r"^[WUBRGC]{0,6}$")   # C = incoloro
    modo: Literal["exacto", "maximo"] = "maximo"
    obligatorias: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field([], max_length=10)
    tema: str | None = Field(None, max_length=60)
    todas: bool = False          # contar también las copias de mazos construidos
    sin_tener: bool = False      # incluir cartas que no tengo (el resultado es un plan de compra)
    presupuesto: StrictInt | None = Field(None, ge=0, le=100_000_000)   # céntimos máximos de lo que falta; solo con sin_tener
    arquetipo: str | None = Field(None, min_length=1, max_length=120)   # «Basado en un arquetipo del meta»: su nombre en meta_<formato>.json
    tier: StrictInt | None = Field(None, ge=1, le=5)   # tier objetivo: «intenta llegar a Tier N o mejor»
class Vacio(Cuerpo): pass
class MetaFormato(Cuerpo): formato: Literal["mod", "std", "pio", "leg", "pau", "vin"] = "mod"   # los de meta.FORMATOS
JUEGO = r"^[a-z]{2,12}$"   # que esté activo lo comprueba juego_() (422)
class Forzar(Cuerpo): forzar: bool = False; juego: str = Field("mtg", pattern=JUEGO)
class DeJuego(Cuerpo): juego: str = Field("mtg", pattern=JUEGO)
class Preparar(DeJuego):
    nombre: str = Field(min_length=1, max_length=200)
    set: str | None = Field(None, pattern=r"^[A-Za-z0-9.-]{1,20}$")
    numero: str | None = Field(None, pattern=r"^[A-Za-z0-9.!*★-]{1,15}$")
    impresion_id: str | None = Field(None, min_length=1, max_length=100)
class CrearPrecon(Cuerpo):
    formato: Literal[pc.FORMATOS]
    marcar_construido: bool = False
    confirmar: bool = False
    otra_copia: bool = False
class VistaPrevia(Cuerpo):
    modo: Literal["gathers_y_mazo", "solo_mazo"]
    formato: Literal[pc.FORMATOS]
    incluir_banquillo: bool = True
    marcar_construido: bool = False
    otra_copia: bool = False
class ConfirmarOp(Cuerpo):
    token: str = Field(min_length=20, max_length=100)
    confirmar: bool = False
class NombreColeccion(Cuerpo): nombre: str = Field(max_length=200)
class NuevaColeccion(NombreColeccion): juego: str = Field("mtg", pattern=JUEGO)
Acabado = Literal["normal", "foil", "etched", "holo", "reverse"]   # los de cada juego los valida coleccion.lote
Estado = Literal["", "NM", "LP", "MP", "HP", "DMG"]
Idioma = Annotated[str, Field(pattern=r"^([a-z]{2,3})?$")]
class Lote(Cuerpo):
    coleccion_id: StrictInt = Field(ge=0, le=MAX_ID)
    impresion_id: str = Field(min_length=1, max_length=100)
    acabado: Acabado = "normal"
    estado: Estado = ""
    idioma: Idioma = ""
class GenerarRb(Cuerpo):
    todas: bool = False   # contar también las copias de mazos construidos
    leyenda: str | None = Field(None, min_length=1, max_length=40)   # riftbound_id; sin ella, la que más cartas jugables tiene
    dominios: list[Literal["Fury", "Calm", "Mind", "Body", "Chaos", "Order"]] = Field([], max_length=6)
    sin_tener: bool = False   # incluir cartas que no tengo (todas las del catálogo)
class AnadirPrecon(Cuerpo):
    coleccion_id: StrictInt = Field(ge=0, le=MAX_ID)
    montar: bool = False


class PonerCopia(Cuerpo):
    coleccion_id: StrictInt = Field(ge=0, le=MAX_ID)
    scryfall_id: str | None = Field(None, max_length=36)
    impresion_id: str | None = Field(None, min_length=1, max_length=100)
    cantidad: StrictInt = Field(0, ge=0, le=col.MAX_CANT)
    acabado: Acabado = "normal"
    estado: Estado = ""
    idioma: Idioma = ""
    modo: Literal["fijar", "sumar", "restar"] = "fijar"
    precio_unidad: StrictInt | None = Field(None, ge=0, le=100_000_000)
    moneda: Literal["EUR", "USD"] | None = None
QuitarCopia = Lote
class LoteParte(Lote): cantidad: StrictInt | None = Field(None, ge=1, le=col.MAX_CANT)
class Mover(Cuerpo):
    lotes: list[LoteParte] = Field(min_length=1, max_length=col.MAX_LOTES)
    destino: StrictInt = Field(ge=0, le=MAX_ID)
class EditarLotes(Cuerpo):
    lotes: list[Lote] = Field(min_length=1, max_length=col.MAX_LOTES)
    accion: Literal["estado", "idioma", "borrar"]
    estado: Estado | None = None
    idioma: Idioma | None = None
class BorrarColeccion(Cuerpo):
    confirmar: bool = False
    mover_a: StrictInt | None = Field(None, ge=0, le=MAX_ID)
Nota = Annotated[str, Field(max_length=200)]
class NuevoDeseo(Cuerpo):
    nombre: str = Field(min_length=1, max_length=200)
    cantidad: StrictInt = Field(1, ge=1, le=col.MAX_CANT)
    impresion_id: str | None = Field(None, min_length=1, max_length=100)
    acabado: Literal["normal", "foil", "etched"] | None = None   # deseos: solo Magic por ahora
    nota: Nota | None = None
class EditarCompra(Cuerpo):
    cantidad: StrictInt | None = Field(None, ge=1, le=col.MAX_CANT)
    precio_unidad: StrictInt | None = Field(None, ge=0, le=100_000_000)
    moneda: Literal["EUR", "USD"] | None = None
    fecha: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    nota: Nota | None = None
class EditarDeseo(Cuerpo):
    cantidad: StrictInt | None = Field(None, ge=1, le=col.MAX_CANT)
    nota: Nota | None = None
class NuevoMazo(Cuerpo):
    juego: str = Field(pattern=JUEGO)
    nombre: str = Field(max_length=200)
    formato: str = Field(pattern=r"^[a-z]{2,6}$")   # los de cada juego los valida constructor.crear
    leyenda: str | None = Field(None, max_length=40)
class NombreMazo(Cuerpo): nombre: str = Field(max_length=200)
class Portada(Cuerpo): ref: str | None = Field(None, min_length=1, max_length=200)
class Duplicar(Cuerpo): nombre: str | None = Field(None, max_length=200)
class CambioCarta(Cuerpo):
    zona: str = Field(pattern=r"^[a-z]{2,10}$")
    ref: str = Field(min_length=1, max_length=200)
    copias: StrictInt = Field(ge=0, le=ks.MAX_COPIAS)
class CambiarCartas(Cuerpo): cambios: list[CambioCarta] = Field(min_length=1, max_length=60)
class ImportarLista(Cuerpo):
    texto: str = Field(max_length=ks.MAX_TEXTO)
    reemplazar: bool = False
Linea = Annotated[str, Field(max_length=300)]
class Diagnostico(Cuerpo):
    """Lo único que admite «Incluir datos técnicos»: campos fijos, cortos y sin ids (la pantalla es #/<juego>/<vista>)."""
    version: str = Field(max_length=40)
    pantalla: str = Field(pattern=r"^#/[a-z]{2,12}/[a-z]{2,12}$")
    navegador: Linea
    ventana: str = Field(pattern=r"^\d{1,5}×\d{1,5}$")
    juego: str = Field(pattern=JUEGO)
    errores: list[Linea] = Field([], max_length=10)
class NuevoReporte(Cuerpo):
    que: str = Field(min_length=1, max_length=2000)
    esperaba: str = Field("", max_length=1000)
    diagnostico: Diagnostico | None = None
IdReporte = Annotated[str, Ruta(pattern=r"^[0-9a-f]{8}$")]
class Indexar(Cuerpo):
    alcance: Literal["mazo", "set", "commander"]
    file_name: str | None = Field(None, pattern=mj.FILE_NAME.pattern)
    code: str | None = Field(None, pattern=r"^[A-Za-z0-9]{1,10}$")


def crear_app(ruta_db=None, gathers=None, colecciones=None, scryfall=None, gestor=None, dir_trabajos=None, mtgjson=None, indexador=None, escritor=None, escritura=None, clientes=None) -> FastAPI:
    """Todo lo externo se inyecta: los tests pasan un GatheRs/Scryfall simulado y un motor falso."""
    @asynccontextmanager
    async def vida(app):
        s = app.state
        s.ruta = str(ruta_db or os.environ.get("FORTUNA_DB", RAIZ / "data" / "fortuna.db"))
        c = db.conectar(s.ruta); mz_importar(c); c.close()
        if s.gathers is None and os.environ.get("GATHERS_URL"):
            s.gathers = gt.Gathers(os.environ["GATHERS_URL"])
        if s.colecciones is None:
            s.colecciones = [x.strip() for x in os.environ.get("FORTUNA_COLECCIONES", "").split(",") if x.strip()]
        s.gestor = gestor or tr.Gestor(s.ruta, dir_trabajos or Path(s.ruta).parent / "trabajos")
        s.gestor.recuperar()
        c = db.conectar(s.ruta); op.recuperar(c); c.close()
        if os.environ.get("FORTUNA_PRECIOS", "1") != "0":   # al arrancar, en segundo plano, si los precios tienen más de 24 h (FORTUNA_PRECIOS_<JUEGO>=0 apaga uno)
            threading.Thread(target=precios_fondo, args=(app,), daemon=True, name="precios").start()
        yield

    def precios_fondo(app):
        s = app.state
        if not s.cerrojo_precios.acquire(blocking=False): return
        try:
            c = db.conectar(s.ruta)
            try:
                for k, m in juegos.activos().items():   # cada juego con su propio error: si uno falla, los demás siguen
                    if os.environ.get("FORTUNA_PRECIOS_" + k.upper(), "1") == "0": continue
                    try: r = m.actualizar_precios(c, cliente(app, k))
                    except Exception: pr.log.exception("no se pudieron actualizar los precios de %s al arrancar", k); continue
                    if r["aviso"]: pr.log.warning(r["aviso"])
            finally: c.close()
        except Exception: pr.log.exception("no se pudieron actualizar los precios al arrancar")
        finally: s.cerrojo_precios.release()

    app = FastAPI(title="Fortuna", docs_url=None, redoc_url=None, lifespan=vida)
    app.state.cerrojo_precios = threading.Lock(); app.state.cerrojo_combos = threading.Lock(); app.state.cerrojo_nombres = threading.Lock(); app.state.cerrojo_meta = threading.Lock()
    app.state.reportes_ip = {}   # límite de informes por IP (reportes.permitir)
    app.state.gathers, app.state.colecciones = gathers, colecciones
    app.state.scryfall = scryfall; app.state.cerrojo = threading.Lock(); app.state.clientes = dict(clientes or {})
    app.state.mtgjson = mtgjson; app.state.cerrojo_mtg = threading.Lock(); app.state.indexador = indexador
    app.state.escritor, app.state.escritura = escritor, escritura   # escritura None = leer FORTUNA_GATHERS_ESCRITURA

    def cliente_sf(req):  # un único cliente por app: el limitador de 2 req/s es global
        s = req.app.state
        if s.scryfall is None: s.scryfall = sf.Scryfall()
        return s.scryfall

    def cliente(app, juego):
        """El cliente de red de cada juego, uno por app (Magic: Scryfall; los demás, el que da su módulo)."""
        s = app.state
        if juego == "mtg":
            if s.scryfall is None: s.scryfall = sf.Scryfall()
            return s.scryfall
        if juego not in s.clientes: s.clientes[juego] = juegos.TODOS[juego].Cliente()
        return s.clientes[juego]

    def juego_(j):
        """El módulo de un juego activo; si no está activo, ColeccionError 422."""
        m = juegos.activos().get(j)
        if m is None: raise col.ColeccionError(422, f"juego no activo: {j} (FORTUNA_JUEGOS)")
        return m

    @app.middleware("http")
    async def seguridad(req: Request, call_next):
        extra = {x.strip().lower() for x in os.environ.get("FORTUNA_HOSTS", "").split(",") if x.strip()}
        if not host_permitido(req.headers.get("host", ""), extra):
            return JSONResponse({"error": "host no permitido"}, 400)
        if req.method in ESCRIBE:
            tipo = req.headers.get("content-type", "").split(";")[0].strip().lower()
            ok = tipo == "application/json" or (tipo == "text/csv" and req.url.path in ("/api/inventario/csv", "/api/copias/importar"))
            if not ok:
                return JSONResponse({"error": "Content-Type no admitido"}, 415)
            origen = req.headers.get("origin")
            if origen and urlparse(origen).netloc != req.headers.get("host"):
                return JSONResponse({"error": "origen no permitido"}, 403)
        r = await call_next(req)
        r.headers["Content-Security-Policy"] = csp()
        r.headers["X-Content-Type-Options"] = "nosniff"; r.headers["Referrer-Policy"] = "no-referrer"
        if req.url.path == "/" or req.url.path.startswith("/static/"): r.headers["Cache-Control"] = "no-cache"   # revalidar siempre: tras un despliegue no se ve la versión vieja
        return r

    def conexion(req: Request):
        c = db.conectar(req.app.state.ruta)
        try: yield c
        finally: c.close()
    C = Depends(conexion)

    def error(msg, codigo, **extra): return JSONResponse({"error": msg, **extra}, codigo)

    @app.get("/api/salud")
    def salud(): return {"ok": True}

    @app.get("/api/estado")
    def estado(req: Request, c=C):
        ult = inv.ultima(c); fallo = c.execute("SELECT * FROM sincronizacion ORDER BY id DESC LIMIT 1").fetchone()
        vivo = req.app.state.gestor.vivo(c)
        por = dict(c.execute("SELECT k.origen, SUM(p.cantidad) FROM copia p JOIN coleccion k ON k.id=p.coleccion_id GROUP BY 1").fetchall())
        por_juego = dict(c.execute("SELECT k.juego, SUM(p.cantidad) FROM copia p JOIN coleccion k ON k.id=p.coleccion_id GROUP BY 1").fetchall())   # el chip cuenta solo el juego activo
        return dict(sincronizacion=ult, ultimo_intento=dict(fallo) if fallo else None, fallo_actual=bool(fallo and fallo["estado"] == "error"),
                    gathers_configurado=req.app.state.gathers is not None, colecciones=len(esc.efectivas(c, req.app.state.colecciones)), trabajo=vivo,
                    copias=sum(por.values()), copias_juego=por_juego, fuente="ambas" if len(por) == 2 else next(iter(por), None), aviso_csv_doble=inv.aviso_csv_doble(c))

    def colecciones_(fn):
        try: return fn()
        except col.ColeccionError as e: return error(e.msg, e.codigo, **e.extra)

    @app.get("/api/config")
    def config(): return dict(version=rp.version(), reportar=rp.config())

    @app.get("/api/reportes")
    def reportes(req: Request): return dict(reportes=rp.listar(req.app.state.ruta))

    @app.post("/api/reportes", status_code=201)
    def reporte_nuevo(b: NuevoReporte, req: Request, c=C):
        if not b.que.strip(): return error("cuenta qué ha pasado", 422)
        if not rp.permitir(req.app.state.reportes_ip, _ip(req)): return error("Demasiados informes seguidos: espera unos minutos y prueba otra vez.", 429)
        return colecciones_(lambda: rp.guardar(c, req.app.state.ruta, _ip(req), b.que.strip(), b.esperaba.strip(), b.diagnostico and b.diagnostico.model_dump()))

    @app.post("/api/reportes/{id}/resuelto")
    def reporte_resuelto(id: IdReporte, b: Valor, req: Request, c=C): return colecciones_(lambda: rp.cambiar(c, req.app.state.ruta, _ip(req), id, resuelto=b.valor))

    @app.post("/api/reportes/{id}/borrar")
    def reporte_borrar(id: IdReporte, b: Vacio, req: Request, c=C): return colecciones_(lambda: rp.cambiar(c, req.app.state.ruta, _ip(req), id, borrar=True))

    @app.get("/api/juegos")
    def juegos_(): return dict(juegos=[dict(juegos.descriptor(m), **({"temas": tr.temas.nombres()} if m.clave == "mtg" else {})) for m in juegos.activos().values()])

    def _valoradas(c, juego):
        """Colecciones de un juego con su valor, coste y beneficio, todo en la moneda de ese juego."""
        m = juego_(juego); mon = m.moneda(); r = col.listar(c, juego); v = pr.valor(c, mon); cs = cp.coste(c, mon)
        for k in r["colecciones"]:
            k.update(v.get(k["id"], dict(valor=0, sin_precio=0)), **cs.get(k["id"], dict(coste=None, aviso=None)))
            k["beneficio"] = None if k["coste"] is None else k["valor"] - k["coste"]   # el valor no incluye lo «sin precio»
        return r, mon

    @app.get("/api/colecciones")
    def colecciones(juego: str = Query("mtg", pattern=JUEGO), c=C):
        def hacer():
            r, mon = _valoradas(c, juego); m = juegos.TODOS[juego]
            tot = dict(copias=sum(k["copias"] for k in r["colecciones"]), valor=sum(k["valor"] for k in r["colecciones"]),
                       sin_precio=sum(k["sin_precio"] for k in r["colecciones"]))
            totales, resumen = {}, []   # global de todos los juegos activos, por moneda: nunca se suman dos monedas
            for j, mod in juegos.activos().items():
                cols, mj_ = (r, mon) if j == juego else _valoradas(c, j)
                t = totales.setdefault(mj_, dict(moneda=mj_, valor=0, sin_precio=0, copias=0))
                for k in cols["colecciones"]: t["valor"] += k["valor"]; t["sin_precio"] += k["sin_precio"]; t["copias"] += k["copias"]
                resumen.append(dict(juego=j, nombre=mod.nombre, moneda=mj_, colecciones=[{f: k[f] for f in ("id", "nombre", "origen", "copias", "valor", "sin_precio")}
                                                                                        for k in cols["colecciones"]]))
            return dict(r, juego=juego, precios=pr.resumen(c, juego, mon, m.fuente), total=tot, en_mazos=vistas.en_mazos(c, juego), totales=list(totales.values()), resumen=resumen,
                        imagenes=imagenes(juego))
        return colecciones_(hacer)

    @app.post("/api/precios/actualizar")
    def precios_actualizar(req: Request, b: Forzar, c=C):
        if not req.app.state.cerrojo_precios.acquire(blocking=False): return error("ya se están actualizando los precios", 409)
        try:
            try: m = juego_(b.juego)
            except col.ColeccionError as e: return error(e.msg, e.codigo)
            r = m.actualizar_precios(c, cliente(req.app, b.juego), forzar=b.forzar)
            with c: db.auditar(c, _ip(req), "precios", f"{b.juego}: pedidas={r['pedidas']} aviso={r['aviso']}")
            return dict(r, precios=pr.resumen(c, b.juego, m.moneda(), m.fuente))
        finally: req.app.state.cerrojo_precios.release()

    @app.post("/api/colecciones")
    def coleccion_crear(req: Request, b: NuevaColeccion, c=C):
        return colecciones_(lambda: juego_(b.juego) and JSONResponse(col.crear(c, b.nombre, _ip(req), b.juego), 201))

    @app.post("/api/colecciones/{id}/renombrar")
    def coleccion_renombrar(id: Id, req: Request, b: NombreColeccion, c=C):
        return colecciones_(lambda: col.renombrar(c, id, b.nombre, _ip(req)))

    @app.post("/api/colecciones/{id}/borrar")
    def coleccion_borrar(id: Id, req: Request, b: BorrarColeccion, c=C):
        return colecciones_(lambda: col.borrar(c, id, b.confirmar, _ip(req), b.mover_a))

    @app.post("/api/copias/mover")
    def copias_mover(req: Request, b: Mover, c=C):
        return colecciones_(lambda: col.en_lote(c, [x.model_dump() for x in b.lotes], "mover", destino=b.destino, ip=_ip(req)))

    @app.post("/api/copias/editar")
    def copias_editar(req: Request, b: EditarLotes, c=C):
        if (b.accion == "estado" and b.estado is None) or (b.accion == "idioma" and b.idioma is None): return error(f"falta {b.accion}", 422)
        return colecciones_(lambda: col.en_lote(c, [x.model_dump() for x in b.lotes], b.accion, estado=b.estado, idioma=b.idioma, ip=_ip(req)))

    @app.get("/api/copias")
    def copias(coleccion: int | None = Query(None, ge=0, le=MAX_ID), q: str = Query("", max_length=100), set: str = Query("", pattern=r"^[A-Za-z0-9]{0,6}$"),
               acabado: Acabado | None = None, estado: Estado | None = None, idioma: str | None = Query(None, pattern=r"^([a-z]{2,3})?$"),
               limite: int = Query(50, ge=1, le=200), desde: int = Query(0, ge=0, le=MAX_ID),
               orden: Literal[tuple(col.ORDEN)] = "nombre",
               color: str = Query("", pattern=r"^([WUBRG]{1,5}|C)?$"), tipo: str = Query("", max_length=60),
               rareza: Literal["common", "uncommon", "rare", "mythic", "special", "bonus"] | None = None,
               cmc_min: int | None = Query(None, ge=0, le=30), cmc_max: int | None = Query(None, ge=0, le=30),
               legal: Literal[tuple(sf.LG)] | None = None,
               precio_min: int | None = Query(None, ge=0, le=100_000_000), precio_max: int | None = Query(None, ge=0, le=100_000_000),
               con_precio: bool | None = None, juego: str = Query("mtg", pattern=JUEGO), c=C):
        f = dict(color=color, tipo=tipo, rareza=rareza, cmc_min=cmc_min, cmc_max=cmc_max, legal=legal, precio_min=precio_min, precio_max=precio_max, con_precio=con_precio)
        def hacer():
            m = juego_(juego)
            if acabado and acabado not in m.acabados: raise col.ColeccionError(422, f"acabado debe ser uno de: {', '.join(m.acabados)}")
            r = col.copias(c, coleccion, q, set, acabado, estado, idioma, limite, desde, orden, m.moneda(), f, juego)
            if juego == "mtg":   # insignia «N libres» de la rejilla: lo que no está en mazos construidos
                own, _, res, _, _ = vistas.conjunto(c)
                for x in r["filas"]: x["en_mazos"] = res.usado.get(x["nombre"], 0); x["libres"] = max(0, own.get(x["nombre"], 0) - x["en_mazos"])
            if not imagenes(juego):
                for x in r["filas"]: x["img"] = None
            return r
        return colecciones_(hacer)

    @app.post("/api/copias")
    def copia_poner(req: Request, b: PonerCopia, c=C):
        return colecciones_(lambda: col.poner(c, b.coleccion_id, b.impresion_id, b.cantidad, b.acabado, b.estado, b.idioma, b.modo, b.scryfall_id, _ip(req),
                                                   b.precio_unidad, b.moneda))

    @app.get("/api/compras")
    def compras(coleccion: int | None = Query(None, ge=0, le=MAX_ID), limite: int = Query(200, ge=1, le=500), desde: int = Query(0, ge=0, le=MAX_ID),
                impresion_id: str | None = Query(None, min_length=1, max_length=80), c=C):
        return cp.listar(c, coleccion, limite, desde, impresion_id)

    @app.post("/api/compras/{id}")
    def compra_editar(id: Id, req: Request, b: EditarCompra, c=C):
        return colecciones_(lambda: cp.editar(c, id, _ip(req), **b.model_dump()))

    @app.post("/api/compras/{id}/borrar")
    def compra_borrar(id: Id, req: Request, b: Vacio, c=C): return colecciones_(lambda: cp.borrar(c, id, _ip(req)))

    @app.post("/api/copias/borrar")
    def copia_quitar(req: Request, b: QuitarCopia, c=C):
        return colecciones_(lambda: col.quitar(c, b.coleccion_id, b.impresion_id, b.acabado, b.estado, b.idioma, _ip(req)))

    @app.get("/api/copias/exportar")
    def copias_exportar(coleccion: int | None = Query(None, ge=0, le=MAX_ID), c=C):
        try: texto = col.exportar_csv(c, coleccion)
        except col.ColeccionError as e: return error(e.msg, e.codigo)
        return Response(texto.encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="fortuna-copias.csv"'})

    @app.post("/api/copias/importar")
    async def copias_importar(req: Request, modo: Literal["anadir", "reemplazar"] = "anadir", destino: int | None = Query(None, ge=0, le=MAX_ID),
                             simular: bool = False):
        cuerpo = b""
        async for trozo in req.stream():
            cuerpo += trozo
            if len(cuerpo) > col.CSV_MAX_BYTES: return error("el CSV pesa más de 5 MB", 413)
        try: texto = cuerpo.decode("utf-8")
        except UnicodeDecodeError: return error("el CSV no es UTF-8", 422, linea=0)
        def hacer():   # en un hilo: puede pedir cartas a Scryfall
            c = db.conectar(req.app.state.ruta)
            try: return colecciones_(lambda: col.importar_csv(c, cliente_sf(req), texto, modo, destino, _ip(req), simular))
            finally: c.close()
        return await run_in_threadpool(hacer)

    @app.get("/api/cartas/buscar")
    def cartas_buscar(req: Request, q: str = Query(min_length=2, max_length=100), juego: str = Query("mtg", pattern=JUEGO), c=C):
        if len(q.strip()) < 2: return error("escribe al menos 2 letras", 422)
        def hacer():
            r = juego_(juego).buscar(c, cliente(req.app, juego), q)
            if juego != "mtg" and imagenes(juego) and isinstance(r, dict) and r.get("nombres"):   # miniatura por nombre (la primera impresión que la tenga)
                falta, ims = {db.sin_tildes(n): n for n in r["nombres"]}, {}
                for nom, d in c.execute("SELECT i.nombre, e.datos FROM impresion i JOIN carta_ext e ON e.juego=i.juego AND e.ext_id=i.ext_id WHERE i.juego=?", (juego,)):
                    k = db.sin_tildes(nom)
                    if k in falta and falta[k] not in ims and d and json.loads(d).get("img"): ims[falta[k]] = json.loads(d)["img"]
                r["imagenes"] = ims
            return r
        return colecciones_(hacer)

    @app.get("/api/buscador")
    def buscador(req: Request, q: str = Query(min_length=1, max_length=100), juego: str = Query("mtg", pattern=JUEGO),
                 limite: int = Query(20, ge=1, le=nm.MAX_LIMITE), remoto: bool = True, c=C):
        """Buscador global: la carta por su nombre en cualquier idioma del que haya datos (nombres_<juego>.json) y en el de Fortuna."""
        def hacer():
            m = juego_(juego)
            try: r = nm.buscar(c, juego, q, limite, (lambda x: m.buscar(c, cliente(req.app, juego), x)) if remoto else None)
            except ValueError as e: raise col.ColeccionError(422, str(e)) from None
            if not imagenes(juego):
                for x in r["cartas"]: x["img"] = None
            return r
        return colecciones_(hacer)

    @app.get("/api/buscador/impresiones")
    def buscador_impresiones(req: Request, nombre: str = Query(min_length=1, max_length=200), juego: str = Query("mtg", pattern=JUEGO),
                             limite: int = Query(60, ge=1, le=200), c=C):
        """Todas las impresiones de una carta del buscador global, con rareza, precio si se conoce y tus copias."""
        if not nombre.strip(): return error("falta el nombre", 422)
        def hacer():
            r = nm.impresiones(c, juego, nombre.strip(), juego_(juego), cliente(req.app, juego), limite)
            if not imagenes(juego):
                for x in r["impresiones"]: x["img"] = None
            return r
        return colecciones_(hacer)

    @app.post("/api/cartas/preparar")
    def cartas_preparar(req: Request, b: Preparar, c=C):
        """Buscador global: deja lista para la vista ampliada una carta que quizá no está en ninguna colección (impresión y precio de la
        fuente del juego, guardados como caché). Riftbound no lo necesita: su catálogo y sus precios ya están en local."""
        def hacer():
            m = juego_(b.juego)
            if not hasattr(m, "preparar"): raise col.ColeccionError(422, "este juego ya tiene todo su catálogo en local")
            r = m.preparar(c, cliente(req.app, b.juego), b.nombre, b.set, b.numero, b.impresion_id)
            if r["impresion_id"] is None: raise col.ColeccionError(404, "Fortuna aún no tiene ninguna impresión de esa carta" + (" (sin conexión)" if r["sin_red"] else ""), sin_red=r["sin_red"])
            return r
        return colecciones_(hacer)

    @app.get("/api/buscador/nombres")
    def buscador_nombres(juego: str = Query("mtg", pattern=JUEGO), c=C):
        return colecciones_(lambda: juego_(juego) and nm.estado(c, juego))

    @app.post("/api/buscador/nombres")
    def buscador_nombres_descargar(req: Request, b: DeJuego, c=C):
        """Descarga (red real, solo cuando lo pide el usuario) los nombres en otros idiomas: AtomicCards de MTGJSON o las listas de TCGdex."""
        s = req.app.state
        try: juego_(b.juego)
        except col.ColeccionError as e: return error(e.msg, e.codigo)
        if not s.cerrojo_nombres.acquire(blocking=False): return error("ya se están descargando los nombres", 409)
        try:
            try: r = nm.descargar(c, b.juego, getattr(s, "transporte_nombres", None), cliente(req.app, b.juego) if b.juego != "mtg" else None)
            except nm.NombresError as e: return error(str(e), 422 if b.juego not in nm.DESCARGABLE else 502, nombres=nm.estado(c, b.juego))
            with c: db.auditar(c, _ip(req), "nombres", f"{b.juego}: {r['cartas']} cartas, idiomas {','.join(r['idiomas'])}")
            return r
        finally: s.cerrojo_nombres.release()

    @app.get("/api/cartas/impresiones")
    def cartas_impresiones(req: Request, nombre: str = Query(min_length=1, max_length=200), juego: str = Query("mtg", pattern=JUEGO), c=C):
        if not nombre.strip(): return error("falta el nombre", 422)
        def hacer():
            r = juego_(juego).impresiones(c, cliente(req.app, juego), nombre)
            if not imagenes(juego):
                for x in r["impresiones"]: x["img"] = None
            return r
        return colecciones_(hacer)

    @app.get("/api/cartas/ampliada")
    def carta_ampliada(impresion_id: str = Query(min_length=1, max_length=80), c=C):
        r = vistas.carta_ampliada(c, impresion_id)
        if r is None: return error("carta desconocida", 404)
        if r["juego"] not in juegos.activos(): return error(f"juego no activo: {r['juego']} (FORTUNA_JUEGOS)", 422)
        if not imagenes(r["juego"]): r["img"] = None
        return r

    @app.get("/api/mazos")
    def mazos(juego: str = Query("mtg", pattern=JUEGO), c=C):
        """Los mazos de un juego: los de otro no salen ni cuentan en los estados."""
        return colecciones_(lambda: juego_(juego) and vistas.lista(c, juego))

    @app.get("/api/mazos/{id}")
    def mazo(id: str, c=C):
        f = vistas.ficha_mazo(c, id)
        if f and not f["built"] and f.get("juego", "mtg") == "mtg": f["falta_precio"] = ds.precio_falta(c, f["falta"])   # precios de Magic por nombre
        return f or error("no existe ese mazo", 404)

    # ---------- constructor: planes de mazo (origen 'manual') de Magic y Riftbound ----------
    def plan_(c, fn):
        """Hace fn() y devuelve la ficha del mazo que toca (fn devuelve su id o None para el de la ruta)."""
        return colecciones_(lambda: vistas.ficha_mazo(c, fn()))

    @app.post("/api/mazos/nuevo", status_code=201)
    def mazo_nuevo(req: Request, b: NuevoMazo, c=C):
        return colecciones_(lambda: juego_(b.juego) and JSONResponse(vistas.ficha_mazo(c, ks.crear(c, b.juego, b.nombre, b.formato, b.leyenda, _ip(req))), 201))

    @app.post("/api/mazos/{id}/renombrar")
    def mazo_renombrar(id: str, req: Request, b: NombreMazo, c=C):
        return plan_(c, lambda: ks.renombrar(c, id, b.nombre, _ip(req)) or id)

    @app.post("/api/mazos/{id}/cartas")
    def mazo_cartas(id: str, req: Request, b: CambiarCartas, c=C):
        return plan_(c, lambda: ks.cambiar(c, id, [x.model_dump() for x in b.cambios], _ip(req)) or id)

    @app.post("/api/mazos/{id}/portada")
    def mazo_portada(id: str, req: Request, b: Portada, c=C):
        return plan_(c, lambda: ks.portada(c, id, b.ref, _ip(req)) or id)

    @app.post("/api/mazos/{id}/duplicar", status_code=201)
    def mazo_duplicar(id: str, req: Request, b: Duplicar, c=C):
        return colecciones_(lambda: JSONResponse(vistas.ficha_mazo(c, ks.duplicar(c, id, b.nombre, _ip(req))), 201))

    @app.post("/api/mazos/{id}/importar")
    def mazo_importar(id: str, req: Request, b: ImportarLista, c=C):
        def hacer():
            r = ks.importar(c, id, b.texto, b.reemplazar, _ip(req))
            return dict(vistas.ficha_mazo(c, id), importadas=r["cartas"], no_entendidas=r["no_entendidas"])
        return colecciones_(hacer)

    @app.get("/api/constructor/cartas")
    def constructor_cartas(req: Request, juego: str = Query("mtg", pattern=JUEGO), q: str = Query("", max_length=100),
                           color: str = Query("", pattern=r"^([WUBRGC]{1,5}|Fury|Calm|Mind|Body|Chaos|Order|Colorless)?$"),
                           tipo: str = Query("", pattern=r"^[A-Za-z]{0,20}$"), coste: int | None = Query(None, ge=0, le=7),
                           limite: int = Query(60, ge=1, le=300), c=C):
        def hacer():
            juego_(juego)
            if juego not in ks.ZONAS: raise col.ColeccionError(422, "el constructor es de Magic y Riftbound")
            r = ks.buscar(c, cliente(req.app, juego), juego, q, color, tipo, coste, limite)
            if not imagenes(juego):
                for x in r["cartas"]: x["img"] = None
            return r
        return colecciones_(hacer)

    @app.post("/api/mazos/{id}/deseos")
    def mazo_deseos(id: str, b: Vacio, c=C): return colecciones_(lambda: ds.desde_mazo(c, id))

    @app.get("/api/deseos")
    def deseos(c=C): return ds.listar(c)

    @app.post("/api/deseos", status_code=201)
    def deseo_nuevo(b: NuevoDeseo, c=C):
        return colecciones_(lambda: ds.anadir(c, b.nombre, b.cantidad, b.impresion_id, b.acabado, nota=b.nota))

    @app.post("/api/deseos/{id}")
    def deseo_editar(id: Id, b: EditarDeseo, c=C): return colecciones_(lambda: ds.editar(c, id, b.cantidad, b.nota))

    @app.post("/api/deseos/{id}/borrar")
    def deseo_borrar(id: Id, b: Vacio, c=C): return colecciones_(lambda: ds.borrar(c, id))

    def _existe(c, id): return c.execute("SELECT * FROM mazo WHERE id=?", (id,)).fetchone()

    def _ip(req): return req.client.host if req.client else None

    @app.post("/api/mazos/{id}/borrar")
    def borrar(id: str, req: Request, b: Borrar, c=C):
        cod, cuerpo = mz.borrar(c, id, _ip(req), b.confirmar, b.acepto_importado)
        return JSONResponse(cuerpo, cod)

    @app.post("/api/mazos/restaurar-semilla")
    def restaurar_semilla(req: Request, b: Confirmar, c=C):
        if not b.confirmar: return error("falta confirmar", 400)
        return {"vueltos": mz.restaurar_semilla(c, _ip(req))}

    @app.post("/api/mazos/{id}/construido")
    def construido(id: str, b: Confirmar, c=C):
        f = _existe(c, id)
        if not f: return error("no existe ese mazo", 404)
        if not f["guardado"]: return error("guarda la propuesta antes de marcarla como construida", 409)
        if f["construido"]: return vistas.ficha_mazo(c, id)
        _, disputa, tit = vistas.disputadas(c, id)
        if disputa and not b.confirmar:
            return error("hay cartas en conflicto", 409, disputadas=disputa, titulos=tit)
        with c: c.execute("UPDATE mazo SET construido=1, construido_en=? WHERE id=?", (db.ahora(), id))
        return vistas.ficha_mazo(c, id)

    @app.post("/api/mazos/{id}/desmarcar")
    def desmarcar(id: str, b: Vacio, c=C):
        if not _existe(c, id): return error("no existe ese mazo", 404)
        with c: c.execute("UPDATE mazo SET construido=0, construido_en=NULL WHERE id=?", (id,))
        return vistas.ficha_mazo(c, id)

    @app.post("/api/mazos/{id}/favorito")
    def favorito(id: str, b: Valor, c=C):
        if not _existe(c, id): return error("no existe ese mazo", 404)
        with c: c.execute("UPDATE mazo SET favorito=? WHERE id=?", (int(b.valor), id))
        return {"fav": b.valor}

    @app.post("/api/mazos/{id}/tachada")
    def tachada(id: str, b: Tachada, c=C):
        if not c.execute("SELECT 1 FROM mazo_carta WHERE mazo_id=? AND nombre=?", (id, b.nombre)).fetchone():
            return error("esa carta no está en el mazo", 404)
        with c:
            if b.valor: c.execute("INSERT OR IGNORE INTO tachada VALUES (?,?)", (id, b.nombre))
            else: c.execute("DELETE FROM tachada WHERE mazo_id=? AND nombre=?", (id, b.nombre))
        return {"ok": True}

    @app.post("/api/mazos/{id}/tachadas/limpiar")
    def limpiar(id: str, b: Vacio, c=C):
        with c: c.execute("DELETE FROM tachada WHERE mazo_id=?", (id,))
        return {"ok": True}

    @app.post("/api/mazos/{id}/guardar")
    def guardar(id: str, b: Vacio, c=C):
        if not _existe(c, id): return error("no existe ese mazo", 404)
        with c: c.execute("UPDATE mazo SET guardado=1 WHERE id=?", (id,))
        return vistas.ficha_mazo(c, id)

    @app.post("/api/mazos/{id}/descartar")
    def descartar(id: str, b: Vacio, c=C):
        f = _existe(c, id)
        if not f: return error("no existe ese mazo", 404)
        if f["origen"] != "generado" or f["guardado"] or f["construido"] or f["favorito"]:
            return error("solo se descartan propuestas sin guardar", 409)
        with c: c.execute("DELETE FROM mazo WHERE id=?", (id,))
        return {"ok": True}

    def cliente_mtg(req=None):  # perezoso: el arranque no hace ninguna petición a MTGJSON
        s = app.state
        if s.mtgjson is None: s.mtgjson = mj.Mtgjson()
        return s.mtgjson

    def ix(req):
        s = req.app.state
        if s.indexador is None: s.indexador = indice.Indexador(s.ruta, cliente_mtg)
        return s.indexador

    def excluidos(): return mj.TIPOS_NO_JUGABLES + tuple(x.strip() for x in os.environ.get("FORTUNA_TIPOS_EXCLUIDOS", "").split(",") if x.strip())

    @app.get("/api/riftbound/precons")
    def rb_precons(c=C):
        """Los precons oficiales de Riftbound (datos/riftbound_precons.json) con lo que ya tienes de cada uno."""
        return colecciones_(lambda: juego_("riftbound") and dict(precons=rbm.lista(c, imagenes("riftbound"))))

    @app.get("/api/riftbound/precons/{id}")
    def rb_precon(id: str, c=C):
        def hacer():
            juego_("riftbound")
            return next((p for p in rbm.lista(c, imagenes("riftbound")) if p["id"] == id), None) or error("no existe ese precon", 404)
        return colecciones_(hacer)

    @app.post("/api/riftbound/precons/{id}/anadir")
    def rb_precon_anadir(id: str, req: Request, b: AnadirPrecon, c=C):
        """«Tengo este mazo»: suma todas sus cartas (runas incluidas) a una colección propia de Riftbound, en una transacción; con montar, además
        lo guarda en Mis mazos marcado como construido (mazo: su id). Devuelve la ficha al día."""
        def hacer():
            juego_("riftbound"); r = rbm.anadir(c, id, b.coleccion_id, _ip(req), montar=b.montar)
            return dict(r, precon=next(p for p in rbm.lista(c, imagenes("riftbound")) if p["id"] == id))
        return colecciones_(hacer)

    @app.post("/api/riftbound/precons/{id}/guardar")
    def rb_precon_guardar(id: str, req: Request, b: Vacio, c=C):
        """«Guardar como posible mazo»: crea (una vez) el mazo de Riftbound de ese precon y devuelve su ficha; marcarlo construido es /api/mazos/{id}/construido."""
        return colecciones_(lambda: juego_("riftbound") and vistas.ficha_mazo(c, rbm.guardar(c, id, _ip(req))))

    @app.post("/api/riftbound/generar")
    def rb_generar(b: GenerarRb, c=C):
        """Propone un mazo con tus cartas de Riftbound libres, o todas con todas=True (no guarda nada)."""
        return colecciones_(lambda: juego_("riftbound") and rbm.generar_desde(c, imagenes("riftbound"), b.todas, b.leyenda, b.dominios, b.sin_tener))

    @app.post("/api/riftbound/generar/guardar")
    def rb_generar_guardar(req: Request, b: GenerarRb, c=C):
        """«Guardar como posible mazo» de la propuesta: la vuelve a calcular (es determinista con la misma colección) y la guarda; devuelve su ficha."""
        return colecciones_(lambda: juego_("riftbound") and vistas.ficha_mazo(c, rbm.guardar_generado(c, _ip(req), b.todas, b.leyenda, b.dominios, b.sin_tener)))

    @app.post("/api/pokemon/generar")
    def pk_generar(b: Vacio, c=C):
        """Propone un mazo EXPERIMENTAL con tus cartas de Pokémon (no guarda nada)."""
        return colecciones_(lambda: juego_("pokemon") and pkm.generar_desde(c, imagenes("pokemon")))

    @app.get("/api/precons")
    def precons(q: str = Query("", max_length=100), tipo: str = Query("", max_length=60), set: str = Query("", max_length=10),
                indexado: bool | None = None, limite: int = Query(30, ge=1, le=100), desde: int = Query(0, ge=0, le=MAX_ID), c=C):
        return dict(indice.buscar(c, q, tipo, set, indexado, limite, desde, excluidos()), lista=mj.estado_lista(c))

    @app.get("/api/precons/indice")
    def indice_estado(req: Request, c=C):
        n = lambda sql, *a: c.execute(sql, a).fetchone()[0]
        return dict(ix(req).estado(), indexados=n("SELECT COUNT(*) FROM precon_detalle"), catalogo=n("SELECT COUNT(*) FROM precon"),
                    commander_indexados=n("SELECT COUNT(*) FROM precon_detalle d JOIN precon p USING(file_name) WHERE p.tipo=?", indice.TIPO_COMMANDER),
                    commander_total=n("SELECT COUNT(*) FROM precon WHERE tipo=?", indice.TIPO_COMMANDER))

    @app.post("/api/precons/indice")
    def indice_iniciar(req: Request, b: Indexar, c=C):
        if b.alcance == "mazo" and not b.file_name or b.alcance == "set" and not b.code: return error("falta file_name o code para ese alcance", 422)
        if b.alcance == "mazo" and not c.execute("SELECT 1 FROM precon WHERE file_name=?", (b.file_name,)).fetchone(): return error("ese precon no está en la lista", 404)
        lista = indice.pendientes(c, b.alcance, b.file_name, b.code)
        if not lista: return dict(ix(req).estado(), nada_que_indexar=True)
        try: r = ix(req).iniciar(b.alcance, lista)
        except indice.IndiceOcupado: return error("ya se está indexando", 409, estado=ix(req).estado())
        with c: db.auditar(c, _ip(req), "indice", f"{b.alcance} {b.file_name or b.code or ''}: {len(lista)} mazos")
        return JSONResponse(r, 202)

    def escritor_gathers(req):
        """Cliente de escritura en GatheRs, solo con el interruptor encendido y GatheRs configurado. None si no."""
        s = req.app.state
        if not (esc.activa() if s.escritura is None else s.escritura): return None
        if s.escritor is None and s.gathers is not None and os.environ.get("GATHERS_URL"): s.escritor = ge.Escritor(os.environ["GATHERS_URL"])
        return s.escritor

    def pareja(req, c):
        """(lector, escritor, sync) de los precons: GatheRs si su escritura está encendida; si no, la colección Precons de Fortuna (sin red)."""
        e = escritor_gathers(req)
        if e is not None and req.app.state.gathers is not None: return req.app.state.gathers, e, hacer_sync(req)
        return pi.LectorInterno(c), pi.EscritorInterno(c), None

    @app.get("/api/precons/escritura")
    def escritura_estado(req: Request, c=C):
        s = req.app.state; g, e, _ = pareja(req, c); interno = getattr(e, "interno", False); pid = None if interno else esc.precons_id(c)
        try: pid = esc.localizar(c, g)
        except (GathersNoResponde, GathersInvalido): pass
        return dict(activa=not interno, destino="interno" if interno else "gathers", precons_id=pid,
                    motivo="La escritura en GatheRs está apagada (FORTUNA_GATHERS_ESCRITURA): las cartas van a la colección «Precons» de Fortuna." if interno else None)

    def hacer_sync(req):
        """Sincronización (solo lectura) que sigue a una escritura, para que los números cuadren al momento."""
        s = req.app.state
        def f():
            c2 = db.conectar(s.ruta)
            try:
                if not s.cerrojo.acquire(blocking=False): raise RuntimeError("ya se está sincronizando")
                try:
                    inv.sincronizar_gathers(c2, s.gathers, esc.efectivas(c2, s.colecciones)); sf.enriquecer(c2, cliente_sf(req))
                finally: s.cerrojo.release()
            finally: c2.close()
        return f

    def operar(req, c, fn):
        try: return fn()
        except op.OpError as e: return error(e.msg, e.codigo, **e.extra)
        except pc.ErrorCrear as e: return error(e.msg, e.codigo, **e.extra)
        except mj.MtgjsonError as e: return error(str(e), 502)

    @app.get("/api/precons/operaciones")
    def operaciones(c=C): return dict(operaciones=op.historial(c))

    @app.get("/api/precons/operaciones/{id}")
    def operacion_(id: Id, c=C): return op.operacion(c, id) or error("no existe esa operación", 404)

    @app.post("/api/precons/confirmar")
    def confirmar_op(req: Request, b: ConfirmarOp, c=C):
        g, e, sync = pareja(req, c)
        return operar(req, c, lambda: op.confirmar(c, b.token, g, e, _ip(req), b.confirmar, sync))

    @app.post("/api/precons/operaciones/{id}/reanudar")
    def reanudar_op(id: Id, req: Request, b: Confirmar, c=C):
        g, e, sync = pareja(req, c)
        return operar(req, c, lambda: op.reanudar(c, id, g, e, _ip(req), b.confirmar, sync))

    @app.post("/api/precons/operaciones/{id}/deshacer")
    def deshacer_op(id: Id, req: Request, b: Vacio, c=C):
        g, e, sync = pareja(req, c)
        return operar(req, c, lambda: op.deshacer(c, id, g, e, _ip(req), sync))

    @app.post("/api/precons/{file_name}/vista-previa")
    def vista_previa(file_name: str, req: Request, b: VistaPrevia, c=C):
        if not mj.FILE_NAME.fullmatch(file_name): return error("file_name no válido", 422)
        def hacer():
            f = pc.ficha(c, file_name, cliente_mtg(), cliente_sf(req), nombres_coleccion(req))
            if f is None: return error("ese precon no está en la lista descargada", 404)
            g, e, _ = pareja(req, c)
            return op.vista_previa(c, f, g, e, b, _ip(req))
        return operar(req, c, hacer)

    def nombres_coleccion(req):
        g = req.app.state.gathers
        try: return {str(x["id"]): str(x.get("name", x["id"])) for x in g.colecciones()} | {"csv": "CSV"} if g else {"csv": "CSV"}
        except (GathersNoResponde, GathersInvalido): return {"csv": "CSV"}

    @app.get("/api/precons/{file_name}")
    def precon(file_name: str, req: Request, c=C):
        if not mj.FILE_NAME.fullmatch(file_name): return error("file_name no válido", 422)
        try: f = pc.ficha(c, file_name, cliente_mtg(), cliente_sf(req), nombres_coleccion(req))
        except mj.MtgjsonError as e: return error(str(e), 502)
        return f or error("ese precon no está en la lista descargada", 404)

    @app.post("/api/precons/{file_name}/crear")
    def precon_crear(file_name: str, req: Request, b: CrearPrecon, c=C):
        """Modo «solo crear el mazo»: no escribe nada en GatheRs, así que no necesita token."""
        if not mj.FILE_NAME.fullmatch(file_name): return error("file_name no válido", 422)
        try:
            f = pc.ficha(c, file_name, cliente_mtg(), cliente_sf(req), nombres_coleccion(req))
            if f is None: return error("ese precon no está en la lista descargada", 404)
            m = pc.crear_mazo(c, f, b.formato, b.marcar_construido, b.confirmar, b.otra_copia, ip=_ip(req))
        except mj.MtgjsonError as e: return error(str(e), 502)
        except pc.ErrorCrear as e: return error(e.msg, e.codigo, **e.extra)
        return JSONResponse(dict(m, aviso=("nombres sin verificar contra Scryfall: no conviene marcarlo como construido" if f["sin_verificar"] else None)), 201)

    @app.post("/api/precons/indice/cancelar")
    def indice_cancelar(req: Request, b: Vacio): return {"cancelando": ix(req).cancelar()}

    @app.post("/api/precons/lista/actualizar")
    def precons_actualizar(req: Request, b: Vacio, c=C):
        if not req.app.state.cerrojo_mtg.acquire(blocking=False): return error("ya se está descargando", 409)
        try:
            try: r = mj.actualizar_lista(c, cliente_mtg(req))
            except mj.MtgjsonError as e: return error(str(e), 502, conservada=mj.estado_lista(c))
            with c: db.auditar(c, _ip(req), "precons_lista", f"{r['n']} mazos, cambios={r['cambios']}")
            return r
        finally: req.app.state.cerrojo_mtg.release()

    @app.get("/api/carta")
    def carta(nombre: str = Query(max_length=200), c=C):
        return vistas.carta(c, nombre) or error("carta desconocida", 404)

    @app.get("/api/inventario")
    def inventario(q: str = Query("", max_length=100), modo: Literal["todas", "libres", "uso", "sinlibres"] = "todas",
                   limite: int = Query(30, ge=1, le=200), desde: int = Query(0, ge=0, le=MAX_ID), c=C):
        return vistas.inventario(c, q, modo, limite, desde)

    def _enriquecer(req, c):
        return sf.enriquecer(c, cliente_sf(req))

    @app.post("/api/sincronizar")
    def sincronizar(req: Request, b: Vacio, c=C):
        s = req.app.state
        if s.gathers is None or not s.colecciones:
            return error("GATHERS_URL o FORTUNA_COLECCIONES sin configurar: usa Importar CSV", 503)
        try: esc.localizar(c, s.gathers)    # olvida un id de Precons que ya no existe; si GatheRs no responde, lo dirá la sincronización
        except (GathersNoResponde, GathersInvalido): pass
        if not s.cerrojo.acquire(blocking=False): return error("ya se está sincronizando", 409)
        try:
            try: r = inv.sincronizar_gathers(c, s.gathers, esc.efectivas(c, s.colecciones))
            except (GathersNoResponde, GathersInvalido, inv.SincronizacionInvalida) as e:
                return error(f"GatheRs: {e}", 502, conservada=inv.ultima(c))
            r["scryfall"] = _enriquecer(req, c)
            return r
        finally: s.cerrojo.release()

    @app.post("/api/inventario/csv")
    async def csv_(req: Request):
        cuerpo = b""
        async for trozo in req.stream():
            cuerpo += trozo
            if len(cuerpo) > inv.MAX_BYTES: return error("el CSV pesa más de 1 MB", 413)
        c = db.conectar(req.app.state.ruta)
        try:
            try: filas = inv.parse_csv(cuerpo.decode("utf-8"))
            except UnicodeDecodeError: return error("el CSV no es UTF-8", 422, linea=0)
            except inv.CsvInvalido as e: return error(e.msg, 422, linea=e.linea)
            try: r = inv.aplicar_csv(c, filas)
            except inv.SincronizacionInvalida as e: return error(str(e), 422, linea=0)
            return r
        finally: c.close()

    @app.post("/api/enriquecer")
    def enriquecer(req: Request, b: Vacio, c=C):
        if not req.app.state.cerrojo.acquire(blocking=False): return error("ya se está sincronizando", 409)
        try: return _enriquecer(req, c)
        finally: req.app.state.cerrojo.release()

    @app.post("/api/verificar")
    def verificar(req: Request, b: Vacio, c=C):
        s = req.app.state
        if not s.cerrojo.acquire(blocking=False): return error("ya se está sincronizando", 409)
        try:
            r = sf.enriquecer(c, cliente_sf(req), forzar=True)
            if r["aviso"]: return error(r["aviso"] + ": no se verifica con datos viejos", 502)
            informe, sin_gc = cli.verificar(c)
            return dict(informe=informe, sin_gc=sin_gc)
        finally: s.cerrojo.release()

    @app.get("/api/combos")
    def combos_estado(c=C): return {"combos": cb.estado(cb.ruta_de(c))}

    @app.post("/api/combos/actualizar")
    def combos_actualizar(req: Request, b: Vacio, c=C):
        """Descarga (red real, solo cuando lo pide el usuario) los combos de 2 cartas de Commander Spellbook para el bracket sugerido."""
        s = req.app.state
        if not s.cerrojo_combos.acquire(blocking=False): return error("ya se están descargando los combos", 409)
        try:
            try: r = cb.descargar(cb.ruta_de(c), getattr(s, "transporte_combos", None))
            except cb.CombosError as e: return error(str(e), 502, combos=cb.estado(cb.ruta_de(c)))
            with c: db.auditar(c, _ip(req), "combos", f"{r['n']} combos de 2 cartas")
            return {"combos": r}
        finally: s.cerrojo_combos.release()

    @app.get("/api/meta")
    def meta_estado(c=C): return {"meta": {k: mt.estado(mt.ruta_de(c, k)) for k in mt.FORMATOS}, "nombres": mt.FORMATOS}

    @app.post("/api/meta/actualizar")
    def meta_actualizar(req: Request, b: MetaFormato, c=C):
        """Descarga (red real, solo cuando lo pide el usuario) las listas recientes y las reglas de arquetipo del formato, y guarda el resumen."""
        s = req.app.state
        if not s.cerrojo_meta.acquire(blocking=False): return error("ya se está descargando el meta", 409)
        try:
            ruta = mt.ruta_de(c, b.formato)
            if ruta is None: return error("sin carpeta de datos para guardar el meta", 409)
            try: r = mt.descargar(b.formato, ruta, getattr(s, "transporte_meta", None), usar_git=getattr(s, "meta_git", True))
            except mt.MetaError as e: return error(str(e), 502, meta=mt.estado(ruta))
            with c: db.auditar(c, _ip(req), "meta", f"{r['nombre']}: {r['n_unicos']} listas, {len(r['arquetipos'])} arquetipos")
            return {"meta": r}
        finally: s.cerrojo_meta.release()

    @app.get("/api/mazos/{id}/tier")
    def mazo_tier(id: str, c=C):
        return vistas.tier_de(c, id) or error("ese mazo no existe o no es de un formato de 60 cartas", 404)

    @app.post("/api/trabajos")
    def lanzar(req: Request, b: NuevoTrabajo, c=C):
        o = {k: v for k, v in b.model_dump(exclude={"formato", "modo"}).items() if v not in (None, "", [], False)}
        if o.get("colores"): o["modo"] = b.modo
        if not b.sin_tener: o.pop("presupuesto", None)
        if o.get("obligatorias"): o["obligatorias"] = list(dict.fromkeys(" ".join(n.split()) for n in o["obligatorias"]))
        if b.arquetipo and not req.app.state.gestor.vivo(c): tr.completar_datos(c, cliente_sf(req), b.formato, b.arquetipo)
        try: t, cache = req.app.state.gestor.lanzar(c, b.formato, o)
        except tr.TrabajoEnCurso as e: return error("ya hay un trabajo en curso", 409, trabajo=e.trabajo)
        except ValueError as e: return error(str(e), 422)
        ids = [r[0] for r in c.execute("SELECT id FROM mazo WHERE trabajo_id=? ORDER BY id", (t["id"],))]
        return JSONResponse(dict(trabajo=t, cache=cache, mazos=ids), 200 if cache else 202)

    @app.get("/api/generar/arquetipos")
    def gen_arquetipos(formato: FORMATOS_MTG, todas: bool = False, c=C): return tr.arquetipos_generar(c, formato, todas)

    @app.get("/api/trabajos/ultimo")
    def ultimo(formato: FORMATOS_MTG, c=C):
        t = c.execute("SELECT * FROM trabajo WHERE formato=? ORDER BY id DESC LIMIT 1", (formato,)).fetchone()
        if not t: return dict(trabajo=None, mazos=[])
        ids = [r[0] for r in c.execute("SELECT id FROM mazo WHERE trabajo_id=? ORDER BY id", (t["id"],))]
        return dict(trabajo=dict(t), mazos=ids)

    @app.get("/api/trabajos/actual")
    def actual(req: Request, c=C): return dict(trabajo=req.app.state.gestor.vivo(c))

    @app.post("/api/trabajos/{id}/cancelar")
    def cancelar(id: Id, req: Request, b: Vacio):
        return {"cancelado": req.app.state.gestor.cancelar(id)}

    if (RAIZ / "static" / "index.html").is_file():
        app.mount("/static", StaticFiles(directory=RAIZ / "static"), name="static")

        @app.get("/")
        def portada(): return FileResponse(RAIZ / "static" / "index.html")

    return app


def mz_importar(c):
    mz.importar_demo(c)


app = crear_app()
