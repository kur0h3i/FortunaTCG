"""GatheRs simulado con la forma real: filas {id,quantity,foilQuantity,wantQuantity,collectionId,provider,timeAdded}
y /api/mtg/cards?ids=. Los datos salen de los 4 CSV sintéticos de datos/muestra-csv con uuid5 deterministas."""
import csv, glob, json, uuid
from pathlib import Path
import httpx

RAIZ = Path(__file__).resolve().parent.parent
NS = uuid.UUID("12345678-1234-5678-1234-567812345678")
COLS = {  # nombre -> (id de colección, patrón de CSV)
    "Demo BRO": ("col-bro", "demo-bro.csv"), "Demo FIN": ("col-fin", "demo-fin.csv"),
    "Demo NEO": ("col-neo", "demo-neo.csv"), "Demo MSH": ("col-msh", "demo-msh.csv")}
MAGIC = ["col-bro", "col-fin", "col-neo", "col-msh"]


def uid(s, n): return str(uuid.uuid5(NS, f"{s.lower()}:{n}"))


class Falso:
    def __init__(self, riftbound=66, extra_filas=None, count_extra=0, escritura=False, suma=True, resta=True):
        cards = {(c["s"], c["n"]): c for c in json.load(open(RAIZ / "datos" / "cards_full.json"))}
        self.filas = {}; self.cartas = {}; self.metodos = []; self.peticiones = []; self.caido = False
        self.count_extra = count_extra
        # escritura simulada. Real (paso 1): add suma, delete resta y recorta a 0, delete de un uuid inexistente CREA una fila con quantity -1.
        # suma=False / resta=False simulan las otras semánticas posibles (reemplaza / borra la fila) para probar que fijar no depende de ellas.
        self.escritura, self.suma, self.resta = escritura, suma, resta
        self.escrituras = []; self.peligros = []; self.fallo_en = None
        for nombre, (cid, pat) in COLS.items():
            rows = []
            for f in sorted(glob.glob(str(RAIZ / "datos" / "muestra-csv" / pat))):
                for r in csv.DictReader(open(f, encoding="utf-8-sig")):
                    s, n = r["Set"].lower(), r["CollectorNumber"]; c = cards[(s, n)]
                    rows.append(dict(id=uid(s, n), quantity=int(r["Quantity"]), foilQuantity=int(r["FoilQuantity"]),
                                     wantQuantity=0, collectionId=cid, provider="MagicSQLite", timeAdded="2026-01-01T00:00:00Z"))
                    self.cartas[uid(s, n)] = dict(id=uid(s, n), name=c["name"].split(" // ")[0], setCode=s.upper(),
                                                  collectorNumber=n, cardIdentifiers=dict(scryfallId=None))
            self.filas[cid] = rows
        self.filas["col-vnd"] = [dict(id=str(uuid.uuid5(NS, f"rift{i}")), quantity=1, foilQuantity=0, wantQuantity=0,
                                      collectionId="col-vnd", provider="Riftbound", timeAdded="x") for i in range(riftbound)]
        self.filas["col-all"] = []; self.filas["col-def"] = []
        for cid, rows in (extra_filas or {}).items(): self.filas[cid] += rows
        self.lista = [dict(id=i, name=n) for n, (i, _) in COLS.items()] + [
            dict(id="col-vnd", name="Demo Riftbound", game="Riftbound"), dict(id="col-all", name="All"), dict(id="col-def", name="Default")]

    def transporte(self):
        return httpx.MockTransport(self._h)

    def _fila_w(self, cid, uuid):
        return next((r for r in self.filas[cid] if r["id"] == uuid), None)

    def _escribir(self, req, p):
        cuerpo = json.loads(req.content or b"{}"); self.escrituras.append((req.method, p, cuerpo))
        if self.fallo_en is not None:      # corte simulado: tras N escrituras exitosas, la red cae
            if self.fallo_en <= 0: raise httpx.ConnectTimeout("corte simulado")
            self.fallo_en -= 1
        if p == "/api/collection/add":
            if any(x["name"] == cuerpo.get("id") for x in self.lista): return httpx.Response(409)
            cid = getattr(self, "id_nueva", "col-precons"); self.filas[cid] = []; self.lista.append(dict(id=cid, name=cuerpo["id"]))
            return httpx.Response(200, json=dict(id=cid, name=cuerpo["id"]))
        partes = p.split("/")           # ['', 'api', 'collection', 'cards', cid, 'add'|'delete']
        cid, accion = partes[4], partes[5]
        if cid not in self.filas: return httpx.Response(404)
        q, f, u = cuerpo.get("quantity"), cuerpo.get("foilQuantity"), cuerpo.get("id")
        if not all(type(x) is int and 0 <= x <= 100000 for x in (q, f)): return httpx.Response(400)
        fila = self._fila_w(cid, u)
        if accion == "add":
            if fila is None:
                fila = dict(id=u, quantity=0, foilQuantity=0, wantQuantity=0, collectionId=cid, provider="MagicSQLite", timeAdded="2026-01-01T00:00:00Z"); self.filas[cid].append(fila)
            fila["quantity"] = fila["quantity"] + q if self.suma else q; fila["foilQuantity"] = fila["foilQuantity"] + f if self.suma else f
        else:
            if fila is None:            # el peligro real: nace una fila -1 imposible de quitar
                self.peligros.append((cid, u)); fila = dict(id=u, quantity=-1, foilQuantity=0, wantQuantity=0, collectionId=cid, provider="MagicSQLite", timeAdded="x"); self.filas[cid].append(fila)
            elif self.resta: fila["quantity"], fila["foilQuantity"] = max(0, fila["quantity"] - q), max(0, fila["foilQuantity"] - f)
            else: fila["quantity"] = fila["foilQuantity"] = 0
        if fila["quantity"] == 0 and fila["foilQuantity"] == 0: self.filas[cid].remove(fila)   # una fila (0,0) desaparece de la lista
        return httpx.Response(200, json=fila)

    def _h(self, req: httpx.Request):
        self.metodos.append(req.method); self.peticiones.append(str(req.url))
        if self.caido: raise httpx.ConnectTimeout("simulado")
        if req.method == "POST":
            return self._escribir(req, req.url.path) if self.escritura else httpx.Response(405)
        p = req.url.path; q = req.url.params
        if p == "/api/collection/list": return httpx.Response(200, json=self.lista)
        if p.startswith("/api/collection/cards/"):
            cid = p.split("/")[4]; rows = self.filas[cid]
            if p.endswith("/count"): return httpx.Response(200, json=len(rows) + self.count_extra)
            lim, off = int(q["limit"]), int(q["offset"])
            return httpx.Response(200, json=rows[off:off + lim])
        if p == "/api/mtg/cards":
            ids = q.get_list("ids"); assert len(ids) <= 50
            if any("," in i for i in ids): return httpx.Response(200, json={})  # como el GatheRs real: la coma no resuelve nada
            return httpx.Response(200, json={i: self.cartas[i] for i in ids if i in self.cartas})
        return httpx.Response(404)


def storage_db(ruta, falso, quiero=None, compras=()):
    """Copia de storage.db de GatheRs (esquema user_version 7) con las filas del falso.
    quiero: {uuid: want_quantity} (en la primera colección donde esté); compras: [(colección, uuid, q, f, precio_normal, precio_foil, fecha)]."""
    import sqlite3
    g = sqlite3.connect(ruta); quiero = dict(quiero or {})
    g.executescript("CREATE TABLE collection(name TEXT PRIMARY KEY, can_remove INTEGER);"
                    "CREATE TABLE cards(uuid TEXT, collection TEXT, quantity INTEGER, foilquantity INTEGER, want_quantity INTEGER, timeadded TEXT, timeupdated TEXT, provider TEXT, PRIMARY KEY(uuid, collection));"
                    "CREATE TABLE purchase_history(id INTEGER PRIMARY KEY, collection_id TEXT, card_uuid TEXT, quantity INTEGER, foil_quantity INTEGER,"
                    " normal_price_per_unit REAL, foil_price_per_unit REAL, provider TEXT, recorded_at TEXT);")
    for cid, filas in falso.filas.items():
        g.execute("INSERT INTO collection VALUES (?,1)", (cid,))
        for i, r in enumerate(filas):
            g.execute("INSERT OR IGNORE INTO cards VALUES (?,?,?,?,?,?,?,?)", (r["id"], cid, r["quantity"], r["foilQuantity"], quiero.pop(r["id"], 0),
                                                                     f"2025-0{1 + i % 9}-1{i % 10}T10:00:00Z", None, r["provider"]))
    g.executemany("INSERT INTO purchase_history(collection_id,card_uuid,quantity,foil_quantity,normal_price_per_unit,foil_price_per_unit,provider,recorded_at) "
                  "VALUES (?,?,?,?,?,?,'MagicSQLite',?)", compras)
    g.commit(); g.close()
