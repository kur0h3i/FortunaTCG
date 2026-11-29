"""Cliente de GatheRs, SOLO LECTURA: el único método de red es _get. La URL sale del entorno, nunca de la web."""
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from uuid import UUID

MAX_FILAS_COLECCION = 20_000
BLOQUE_IDS = 50


class GathersNoResponde(Exception):
    pass


class GathersInvalido(Exception):
    pass


class FilaGathers(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: UUID
    quantity: int = Field(ge=0, le=10_000)
    foilQuantity: int = Field(0, ge=0, le=10_000)
    wantQuantity: int = Field(0, ge=0, le=10_000)  # se valida pero NUNCA se cuenta
    collectionId: str | None = None


class Identificadores(BaseModel):
    model_config = ConfigDict(extra="ignore")
    scryfallId: str | None = None


class CartaGathers(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: UUID
    name: str = Field(max_length=300)
    setCode: str = Field(min_length=1, max_length=10)
    collectorNumber: str = Field(min_length=1, max_length=12)
    cardIdentifiers: Identificadores | None = None


class Gathers:
    def __init__(self, url: str, timeout: float = 10.0, limite: int = 200, transport=None):
        self._cli = httpx.Client(base_url=url.rstrip("/"), timeout=timeout, transport=transport, follow_redirects=False)
        self.limite = limite

    def _get(self, ruta: str, params: dict | None = None):
        try:
            r = self._cli.get(ruta, params=params)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise GathersNoResponde(f"{type(e).__name__} en {ruta}") from e
        except ValueError as e:
            raise GathersInvalido(f"JSON no válido en {ruta}") from e

    def colecciones(self) -> list[dict]:
        d = self._get("/api/collection/list")
        if not isinstance(d, list) or not all(isinstance(x, dict) and "id" in x for x in d):
            raise GathersInvalido("/api/collection/list no tiene la forma esperada")
        return d

    def filas(self, coleccion_id: str, nombre: str | None = None) -> list[FilaGathers]:
        out, off = [], 0
        while True:
            pag = self._get(f"/api/collection/cards/{coleccion_id}/list", {"limit": self.limite, "offset": off})
            if not isinstance(pag, list):
                raise GathersInvalido("la página de filas no es una lista")
            try:
                out += [FilaGathers.model_validate(x) for x in pag]
            except ValidationError as e:
                if any(x["type"] == "greater_than_equal" for x in e.errors()):    # el −1 que deja un delete de algo que no estaba
                    raise GathersInvalido(f"{nombre or 'la colección ' + coleccion_id} tiene una fila con cantidad negativa: revisar a mano") from e
                raise GathersInvalido(f"fila no válida: {e.errors()[0]['loc']}") from e
            if len(out) > MAX_FILAS_COLECCION:
                raise GathersInvalido(f"más de {MAX_FILAS_COLECCION} filas")
            if len(pag) < self.limite:
                break
            off += self.limite
        total = self._get(f"/api/collection/cards/{coleccion_id}/count")
        total = total.get("count") if isinstance(total, dict) else total
        if total != len(out):
            raise GathersInvalido(f"el total ({total}) no cuadra con las filas leídas ({len(out)})")
        return out

    def cartas(self, ids: list) -> dict:
        """uuid(str) -> CartaGathers. Los uuid que GatheRs no resuelve (p. ej. Riftbound) no aparecen."""
        res = {}
        for i in range(0, len(ids), BLOQUE_IDS):
            # GatheRs real: solo resuelve con el parámetro repetido (?ids=a&ids=b); con comas devuelve {}
            d = self._get("/api/mtg/cards", {"ids": [str(x) for x in ids[i:i + BLOQUE_IDS]]})
            vals = d.values() if isinstance(d, dict) else d
            try:
                for v in vals:
                    c = CartaGathers.model_validate(v); res[str(c.id)] = c
            except ValidationError as e:
                raise GathersInvalido(f"carta no válida: {e.errors()[0]['loc']}") from e
        return res
