"""Scryfall simulado para los precons: resuelve por scryfallId a partir de los mazos de mtgjson_falso."""
from fortuna.scryfall import ScryfallNoDisponible

FORMATOS = ("std", "mod", "pio", "pau", "com", "bra", "oat")


class SfPrecons:
    def __init__(self, falso, ilegal=None):
        self.caido = False; self.llamadas = []; self.ilegal = ilegal or {}   # ilegal: {nombre: {formato: 'banned'}}
        self.cartas = {}
        for m in falso.mazos.values():
            for z in ("commander", "mainBoard", "sideBoard"):
                for c in m["data"][z]:
                    if c["identifiers"]["scryfallId"]: self.cartas[c["identifiers"]["scryfallId"]] = c

    def coleccion(self, ids):
        self.llamadas.append([i.get("id") for i in ids])
        if self.caido: raise ScryfallNoDisponible("simulado")
        out, nf = [], []
        for i in ids:
            c = self.cartas.get(i.get("id"))
            if not c: nf.append(i); continue
            lg = {k: self.ilegal.get(c["name"], {}).get(k, "legal") for k in FORMATOS}
            out.append(dict(s=c["setCode"].lower(), n=c["number"], name=c["name"], tl="Artifact", mc="", cmc=0, ci="", col="", r="common", er=None,
                            usd=None, kw=[], pw=None, tg=None, pm="", lay="normal", lg=lg, ot="", gc=False, tk=[], _sid=i["id"]))
        return out, nf
