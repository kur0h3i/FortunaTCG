"""MTGJSON simulado con la FORMA real (DeckList: {code,fileName,name,releaseDate,source,type}; mazo: commander[], mainBoard[],
sideBoard[], tokens[]; carta: uuid,setCode,number,name,count,isFoil,finishes,identifiers.scryfallId). Contenido sintético:
los nombres de comandante y de mazo salen del plan, las cartas de relleno son inventadas. Pendiente del paso 1: fixtures reales."""
import json, uuid
from urllib.parse import unquote
import httpx

NS = uuid.UUID("87654321-4321-8765-4321-876543218765")


def uid(*partes): return str(uuid.uuid5(NS, ":".join(map(str, partes))))


_NUMS = {}


def carta(nombre, n=1, foil=False, fin=None, set_="clb", num=None, sid=True):
    num = num or _NUMS.setdefault((set_, nombre), str(5000 + sum(k[0] == set_ for k in _NUMS)))   # número único por set, como en la realidad
    return dict(uuid=uid(set_, num, nombre, foil), setCode=set_.upper(), number=num, name=nombre, count=n, isFoil=foil,
                finishes=fin if fin is not None else (["foil"] if foil else ["nonfoil"]),
                identifiers=dict(scryfallId=uid("sf", set_, num, nombre) if sid else None))


def mazo(set_, comandantes, total, extra=(), side=(), basica="Mountain"):
    """Mazo de `total` copias entre comandante y mainBoard: comandantes + extra (nombre o (nombre, copias)) + relleno + básicas."""
    com = [carta(c, set_=set_) for c in comandantes]
    main = [e if isinstance(e, dict) else carta(*([e] if isinstance(e, str) else e), set_=set_) for e in extra]
    nb = 35 if total > 60 else 24; usado = sum(c["count"] for c in com + main); i = 0
    while usado < total - nb:
        i += 1; main.append(carta(f"Relleno {set_.upper()} {i}", set_=set_)); usado += 1
    main.append(carta(basica, total - usado, set_=set_, num="999"))
    return {"meta": {"date": "2026-11-01", "version": "5.2.2"},
            "data": dict(commander=com, mainBoard=main, sideBoard=[carta(s, set_=set_) for s in side], tokens=[carta("Dragon", set_="t" + set_)])}


E_ = lambda code, fn, name, tipo, fecha: dict(code=code, fileName=fn, name=name, releaseDate=fecha, source="https://example.test", type=tipo)
LISTA = [
    E_("CLB", "DraconicDissent_CLB", "Draconic Dissent", "Commander Deck", "2022-06-10"),
    E_("SCD", "GraveDanger_SCD", "Grave Danger", "Commander Deck", "2021-02-05"),
    E_("TOR", "GraveDanger_TOR", "Grave Danger", "Theme Deck", "2002-10-14"),      # mismo nombre, otro tipo: se distingue por file_name
    E_("NEC", "BuckleUp_NEC", "Buckle Up", "Commander Deck", "2022-02-18"),
    E_("FIN", "RedWhite_FIN", "Red-White", "Starter Kit", "2025-06-13"),
    E_("FIN", "BlueBlack_FIN", "Blue-Black", "Starter Kit", "2025-06-13"),
    E_("UNI", "ÉtudeRouge_UNI", "Étude rouge", "Theme Deck", "2020-01-01"),         # fileName no ASCII (paso 1)
    E_("J22", "Jumpstart1_J22", "Jumpstart 1", "Jumpstart", "2022-12-02"),          # tipo no jugable: fuera de "Todos los jugables"
]


def mazos_por_defecto():
    """Forma real del paso 1; los nombres de las cartas de relleno son inventados."""
    return {
        "DraconicDissent_CLB": mazo("clb", ["Firkraag, Cunning Instigator"], 100,
                                    extra=["Sol Ring", "Dragon's Hoard", carta("Foil A", foil=True, set_="clb"), carta("Foil B", foil=True, set_="clb"), carta("Foil C", fin=["foil"], set_="clb")]),
        "GraveDanger_SCD": mazo("scd", ["Gisa and Geralf"], 100,
                                extra=["Sol Ring", "Cartera Zombi", carta("Foil Z", foil=True, set_="scd"), carta("Grabada Z", foil=True, fin=["etched"], set_="scd")]),
        "GraveDanger_TOR": mazo("tor", [], 60, extra=["Zombi Viejo"]),
        "BuckleUp_NEC": mazo("nec", ["Kotori, Pilot Prodigy"], 100, extra=["Sol Ring", carta("Foil K1", foil=True, set_="nec"), carta("Foil K2", foil=True, set_="nec")]),
        "RedWhite_FIN": mazo("fin", [], 60, extra=["Cloud, Ex-SOLDIER (sintético)", "Espada Buster", carta("Foil R", foil=True, set_="fin")]),
        "BlueBlack_FIN": mazo("fin", [], 60, extra=["Sephiroth (sintético)", "Masamune", carta("Foil S", foil=True, set_="fin")], basica="Island"),
        "ÉtudeRouge_UNI": mazo("uni", [], 60, extra=["Rayo"]),
        "Jumpstart1_J22": mazo("j22", [], 20, extra=["Rayo"]),
    }


class Falso:
    """Transporte simulado. `respuestas[ruta]` puede ser un dict/list (200 JSON), bytes, o una httpx.Response ya hecha."""
    def __init__(self, lista=None, mazos=None, envuelta=False):
        self.lista = list(LISTA if lista is None else lista); self.mazos = mazos if mazos is not None else mazos_por_defecto()
        self.peticiones = []; self.cabeceras = []; self.etag = '"v1"'; self.caido = False; self.error = None
        self.envuelta, self.cuerpo_lista = envuelta, None
        self.fallos_mazo = {}   # file_name -> nº de 429 antes de responder bien

    def transporte(self): return httpx.MockTransport(self._h)

    def _h(self, req):
        self.peticiones.append(str(req.url)); self.cabeceras.append(dict(req.headers))
        if req.method != "GET": return httpx.Response(405)
        if self.caido: raise httpx.ConnectTimeout("simulado")
        if self.error: return httpx.Response(self.error)
        p = unquote(req.url.path.removeprefix("/api/v5/"))
        if p == "DeckList.json":
            if req.headers.get("if-none-match") == self.etag: return httpx.Response(304)
            if self.cuerpo_lista is not None: return httpx.Response(200, content=self.cuerpo_lista, headers={"etag": self.etag})
            cuerpo = {"meta": {}, "data": self.lista} if self.envuelta else self.lista
            return httpx.Response(200, json=cuerpo, headers={"etag": self.etag})
        if p.startswith("decks/") and p.endswith(".json"):
            if self.fallos_mazo.get(p[6:-5], 0) > 0:
                self.fallos_mazo[p[6:-5]] -= 1; return httpx.Response(429)
            m = self.mazos.get(p[6:-5])
            return httpx.Response(200, json=m) if m is not None else httpx.Response(404)
        return httpx.Response(404)
