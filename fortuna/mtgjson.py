"""Cliente de MTGJSON, SOLO GET, con base fija. La web envía un file_name (patrón + debe existir en la tabla precon);
nunca una URL. Respuestas con tope de descarga en streaming y validadas con pydantic: todo o nada."""
import json, re, threading, time
from urllib.parse import quote
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from . import db

BASE = "https://mtgjson.com/api/v5/"
CABECERAS = {"User-Agent": "Fortuna/0.1 (gestor personal de mazos)", "Accept": "application/json"}
TOPE_LISTA = TOPE_MAZO = 3_000_000
MAX_ENTRADAS = 10_000
MAX_LINEAS = 400
MAX_COPIAS = 250
TTL = timedelta(days=7)
# Unicode: algunos fileName reales llevan caracteres no ASCII. \w no admite '/', '.', espacios ni '%': sin path traversal.
FILE_NAME = re.compile(r"^[\w\-]{1,100}$")
# Tipos de DeckList que no son un mazo jugable (paso 1). El resto de los 50 tipos entra en "Todos los jugables".
TIPOS_NO_JUGABLES = ("Jumpstart", "Secret Lair Drop", "Box Set", "Bundle Land Pack", "MTGO Redemption")


class MtgjsonError(Exception):
    def __init__(self, msg, reintentable=False):
        super().__init__(msg); self.reintentable = reintentable   # 429, 5xx o fallo de red: vale la pena reintentar


class EntradaLista(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: str = Field(min_length=1, max_length=10)
    fileName: str = Field(pattern=FILE_NAME.pattern)
    name: str = Field(min_length=1, max_length=200)
    releaseDate: str | None = Field(None, max_length=10)
    source: str | None = Field(None, max_length=200)
    type: str = Field(min_length=1, max_length=60)


class Identificadores(BaseModel):
    model_config = ConfigDict(extra="ignore")
    scryfallId: UUID | None = None


class Carta(BaseModel):
    model_config = ConfigDict(extra="ignore")
    uuid: UUID
    setCode: str = Field(min_length=1, max_length=10)
    number: str = Field(min_length=1, max_length=12)
    name: str = Field(min_length=1, max_length=300)
    count: int = Field(ge=1, le=100)
    isFoil: bool = False
    finishes: list[Literal["nonfoil", "foil", "etched"]] = Field(default_factory=list, max_length=3)
    identifiers: Identificadores = Field(default_factory=Identificadores)

    @field_validator("name", "number", "setCode")
    @classmethod
    def _sin_control(cls, v):  # el nombre acaba en un texto de lista línea a línea: nada de saltos de línea ni controles
        if any(ord(ch) < 32 for ch in v): raise ValueError("caracteres de control")
        return v


class Mazo(BaseModel):
    model_config = ConfigDict(extra="ignore")
    commander: list[Carta] = Field(default_factory=list)
    mainBoard: list[Carta] = Field(default_factory=list)
    sideBoard: list[Carta] = Field(default_factory=list)  # tokens: se ignoran

    @field_validator("commander", "mainBoard", "sideBoard", mode="before")
    @classmethod
    def _no_nulos(cls, v): return [] if v is None else v


class Limitador:
    """Máximo una petición por `intervalo` s a MTGJSON en TODO el proceso (ficha, vista previa, lista e indexador). Reloj y sueño inyectables."""
    def __init__(self, intervalo=1.0, reloj=time.monotonic, dormir=time.sleep):
        self.intervalo, self.reloj, self.dormir, self._ultima, self._cerrojo = intervalo, reloj, dormir, None, threading.Lock()

    def esperar(self):
        with self._cerrojo:      # se reserva el hueco dentro del cerrojo y se duerme fuera, para que los hilos hagan cola en orden
            ahora = self.reloj(); hueco = ahora if self._ultima is None else max(ahora, self._ultima + self.intervalo)
            self._ultima = hueco
        if hueco > ahora: self.dormir(hueco - ahora)


LIMITE = Limitador()


def _leer(cli, ruta, tope, etag=None):
    """GET en streaming con tope. Devuelve (bytes|None si 304, etag). Cualquier otra cosa que 200/304 es error."""
    LIMITE.esperar()
    cab = {"If-None-Match": etag} if etag else {}
    try:
        with cli.stream("GET", ruta, headers=cab) as r:
            if r.status_code == 304 and etag: return None, etag
            if r.status_code != 200: raise MtgjsonError(f"MTGJSON respondió HTTP {r.status_code} en {ruta}", r.status_code in (429, 500, 502, 503, 504))
            cl = r.headers.get("content-length")
            if cl and cl.isdigit() and int(cl) > tope: raise MtgjsonError(f"la respuesta de {ruta} supera el tope de {tope} bytes")
            buf = bytearray()
            for trozo in r.iter_bytes():
                buf += trozo
                if len(buf) > tope: raise MtgjsonError(f"la respuesta de {ruta} supera el tope de {tope} bytes")
            return bytes(buf), r.headers.get("etag")
    except httpx.HTTPError as e:
        raise MtgjsonError(f"MTGJSON no responde ({type(e).__name__})", True) from e


def _json(datos: bytes, ruta):
    try: return json.loads(datos)
    except ValueError as e: raise MtgjsonError(f"{ruta}: JSON mal formado") from e


class Mtgjson:
    def __init__(self, transport=None, base=BASE):
        self._cli = httpx.Client(base_url=base, headers=CABECERAS, timeout=20, transport=transport, follow_redirects=False)

    def lista(self, etag=None):
        """(entradas|None si no ha cambiado, etag). Acepta la lista desnuda o envuelta en {'meta','data'}."""
        datos, et = _leer(self._cli, "DeckList.json", TOPE_LISTA, etag)
        if datos is None: return None, etag
        d = _json(datos, "DeckList.json")
        if isinstance(d, dict) and "data" in d: d = d["data"]
        if not isinstance(d, list): raise MtgjsonError("DeckList.json no es una lista")
        if len(d) > MAX_ENTRADAS: raise MtgjsonError(f"DeckList.json trae más de {MAX_ENTRADAS} mazos")
        try: out = [EntradaLista.model_validate(x) for x in d]
        except ValidationError as e: raise MtgjsonError(f"DeckList.json no válido: {e.errors()[0]['loc']} {e.errors()[0]['msg']}") from e
        if not out: raise MtgjsonError("DeckList.json está vacía: no se sustituye la caché")
        return out, et

    def mazo(self, file_name: str) -> dict:
        """Descarga y valida un fichero de mazo; devuelve la proyección compacta (ver proyectar)."""
        if not isinstance(file_name, str) or not FILE_NAME.fullmatch(file_name): raise MtgjsonError("file_name no válido")
        ruta = f"decks/{quote(file_name)}.json"
        datos, _ = _leer(self._cli, ruta, TOPE_MAZO)
        d = _json(datos, ruta)
        if isinstance(d, dict) and isinstance(d.get("data"), dict): d = d["data"]
        if not isinstance(d, dict): raise MtgjsonError(f"{ruta} no es un mazo")
        try: m = Mazo.model_validate(d)
        except ValidationError as e: raise MtgjsonError(f"{ruta} no válido: {e.errors()[0]['loc']} {e.errors()[0]['msg']}") from e
        return proyectar(m, ruta)


def proyectar(m: Mazo, ruta="mazo") -> dict:
    """Valida los conteos (todo o nada) y deja solo lo que Fortuna usa. z = commander|main|side."""
    n = len(m.commander) + len(m.mainBoard) + len(m.sideBoard)
    if n > MAX_LINEAS: raise MtgjsonError(f"{ruta}: más de {MAX_LINEAS} líneas")
    jugables = sum(c.count for c in m.commander + m.mainBoard)
    if not 1 <= jugables <= MAX_COPIAS: raise MtgjsonError(f"{ruta}: {jugables} copias entre comandante y mazo (esperado 1 a {MAX_COPIAS})")
    # foil llega como isFoil o como finishes == ['foil']; etched (finishes == ['etched']) cuenta como foil en GatheRs y se marca aparte
    cartas = [dict(z=z, uuid=str(c.uuid), sid=str(c.identifiers.scryfallId) if c.identifiers.scryfallId else None, set=c.setCode.lower(),
                   num=c.number, nombre=c.name, n=c.count, foil=c.isFoil or c.finishes in (["foil"], ["etched"]),
                   etched=c.finishes == ["etched"] or (c.isFoil and "etched" in c.finishes and "foil" not in c.finishes), fin=list(c.finishes))
              for z, zona in (("commander", m.commander), ("main", m.mainBoard), ("side", m.sideBoard)) for c in zona]
    return dict(comandantes=[c.name for c in m.commander], cartas=cartas, total=jugables)


# ---- caché de DeckList (tablas precon y mtgjson_meta) ----

def _meta(c, k):
    r = c.execute("SELECT valor FROM mtgjson_meta WHERE clave=?", (k,)).fetchone()
    return r[0] if r else None


def estado_lista(c) -> dict:
    """n mazos, cuándo se descargó y si pasó el TTL. Sin caché: n=0 y descargada=None."""
    n = c.execute("SELECT COUNT(*) FROM precon").fetchone()[0]; cuando = _meta(c, "decklist_en")
    if not cuando or not n: return dict(n=n, descargada=None, dias=None, caducada=True)
    edad = datetime.now(timezone.utc) - datetime.fromisoformat(cuando)
    return dict(n=n, descargada=cuando, dias=edad.days, caducada=edad > TTL)


def actualizar_lista(c, cli: Mtgjson) -> dict:
    """Acción del usuario. Si falla, MtgjsonError y la caché queda como estaba. Con 304 solo se renueva la fecha.
    Se hace upsert (no DELETE+INSERT) para no arrastrar precon_detalle por la cascada; solo se borran los que MTGJSON retiró."""
    entradas, etag = cli.lista(_meta(c, "decklist_etag") if c.execute("SELECT 1 FROM precon LIMIT 1").fetchone() else None)
    with c:
        if entradas is not None:
            nuevos = {e.fileName for e in entradas}
            for (fn,) in c.execute("SELECT file_name FROM precon").fetchall():
                if fn not in nuevos: c.execute("DELETE FROM precon WHERE file_name=?", (fn,))
            c.executemany("INSERT INTO precon VALUES (?,?,?,?,?,?) ON CONFLICT(file_name) DO UPDATE SET code=excluded.code, "
                          "nombre=excluded.nombre, tipo=excluded.tipo, lanzamiento=excluded.lanzamiento, fuente=excluded.fuente",
                          [(e.fileName, e.code, e.name, e.type, e.releaseDate, e.source) for e in entradas])
            if etag: c.execute("INSERT OR REPLACE INTO mtgjson_meta VALUES ('decklist_etag',?)", (etag,))
            else: c.execute("DELETE FROM mtgjson_meta WHERE clave='decklist_etag'")
        c.execute("INSERT OR REPLACE INTO mtgjson_meta VALUES ('decklist_en',?)", (db.ahora(),))
    return dict(estado_lista(c), cambios=entradas is not None)
