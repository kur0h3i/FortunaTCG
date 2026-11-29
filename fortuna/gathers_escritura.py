"""ÚNICO módulo de Fortuna con un método de red que no es GET. Escribe solo en la colección Precons de GatheRs, solo por
tres rutas de lista blanca, con cuerpos validados. Cualquier otra cosa lanza EscrituraNoPermitida ANTES de tocar la red.

Semántica REAL de GatheRs (paso 1): `add` SUMA (quantity y foilQuantity por separado), `delete` RESTA y recorta a 0, y
PELIGRO: `delete` de un uuid que NO está en la colección CREA una fila con quantity -1 que ya no se puede quitar. Por eso
fijar() lee primero y solo borra lo que la lectura dice que existe, nunca más."""
import re, threading, time
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .gathers import Gathers, GathersInvalido, GathersNoResponde

MAX_CANT = 100
ID_COLECCION = re.compile(r"^[A-Za-z0-9_\-]{1,100}$")
RUTA_ALTA = re.compile(r"/api/collection/add")


class EscrituraNoPermitida(Exception):
    pass


class FijarFallo(Exception):
    pass


class AltaColeccion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^Precons$")


class Cantidades(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    quantity: int = Field(ge=0, le=MAX_CANT, strict=True)
    foilQuantity: int = Field(ge=0, le=MAX_CANT, strict=True)


class Escritor:
    def __init__(self, url: str, precons_id: str | None = None, timeout: float = 10.0, transport=None, pausa: float = 0.05, dormir=time.sleep):
        self._cli = httpx.Client(base_url=url.rstrip("/"), timeout=timeout, transport=transport, follow_redirects=False)
        self.precons_id = self._valida_id(precons_id) if precons_id else None
        self._pausa, self._dormir, self._cerrojo = pausa, dormir, threading.RLock()   # las escrituras se serializan

    @staticmethod
    def _valida_id(i):
        if not isinstance(i, str) or not ID_COLECCION.fullmatch(i): raise EscrituraNoPermitida("id de colección no válido")
        return i

    def _rutas_permitidas(self):
        rutas = [RUTA_ALTA]
        if self.precons_id:
            rutas += [re.compile(rf"/api/collection/cards/{re.escape(self.precons_id)}/(add|delete)")]
        return rutas

    def _post(self, ruta: str, cuerpo: dict):
        """El ÚNICO punto de salida de escritura. Valida método (siempre POST), ruta contra la lista blanca y cuerpo."""
        if not any(r.fullmatch(ruta) for r in self._rutas_permitidas()):
            raise EscrituraNoPermitida(f"ruta fuera de la lista blanca: {ruta}")
        try:
            cuerpo = (AltaColeccion if RUTA_ALTA.fullmatch(ruta) else Cantidades).model_validate(cuerpo).model_dump(mode="json")
        except ValidationError as e:
            raise EscrituraNoPermitida(f"cuerpo no válido: {e.errors()[0]['loc']} {e.errors()[0]['msg']}") from e
        with self._cerrojo:
            try:
                r = self._cli.post(ruta, json=cuerpo); r.raise_for_status(); out = r.json()
            except httpx.HTTPError as e: raise GathersNoResponde(f"{type(e).__name__} en {ruta}") from e
            except ValueError as e: raise GathersInvalido(f"JSON no válido en {ruta}") from e
            self._dormir(self._pausa)
            return out

    def usar(self, id_: str):
        """Fija el id de Precons cuando la colección ya existía. El llamador lo obtuvo de `localizar` (por nombre exacto) en esta misma operación,
        así que puede cambiar si Precons se borró y se recreó en GatheRs."""
        self.precons_id = self._valida_id(id_)

    def crear_coleccion(self) -> str:
        """Alta de la colección «Precons». Fija el id devuelto para la lista blanca de cartas."""
        d = self._post("/api/collection/add", {"id": "Precons"})
        if not isinstance(d, dict) or "id" not in d: raise GathersInvalido("collection/add no devolvió un id")
        self.precons_id = self._valida_id(str(d["id"]))
        return self.precons_id

    def _fila(self, g: Gathers, uuid) -> tuple[int, int]:
        for f in g.filas(self.precons_id, "Precons"):
            if str(f.id) == str(uuid): return f.quantity, f.foilQuantity
        return 0, 0

    def fijar(self, g: Gathers, uuid, q: int, f: int) -> tuple[int, int]:
        """Deja la fila de `uuid` en Precons exactamente en (q, f), con lectura antes y después (g = cliente de LECTURA).
        Idempotente. Nunca hace delete de una fila que no existe ni de más cantidad de la que hay."""
        if not self.precons_id: raise EscrituraNoPermitida("Precons no está identificada todavía")
        with self._cerrojo:
            q0, f0 = self._fila(g, uuid)
            if (q0, f0) == (q, f): return q, f
            if q0 or f0:
                self._post(f"/api/collection/cards/{self.precons_id}/delete", {"id": uuid, "quantity": q0, "foilQuantity": f0})
            if q or f:
                self._post(f"/api/collection/cards/{self.precons_id}/add", {"id": uuid, "quantity": q, "foilQuantity": f})
            ahora = self._fila(g, uuid)
            if ahora != (q, f): raise FijarFallo(f"{uuid}: esperaba {(q, f)} y GatheRs tiene {ahora}")
            return ahora
