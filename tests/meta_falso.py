"""GitHub de juguete para fortuna/meta.py (tests y e2e, sin red): API de árboles + raw.githubusercontent.com con listas y reglas sintéticas."""
import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote
import httpx
from fortuna import meta as mt


def torneo(fecha, nombre, mazos, formato="Modern", standings=True):
    """mazos: [(jugador, main, wins, losses)]."""
    return {"Tournament": {"Date": fecha, "Name": nombre, "Formats": formato},
            "Decks": [{"Player": p, "Result": "", "Mainboard": [{"Count": q, "CardName": n} for n, q in m.items()], "Sideboard": []} for p, m, _, _ in mazos],
            "Standings": [{"Player": p, "Wins": w, "Losses": l, "Draws": 0} for p, _, w, l in mazos] if standings else []}


def regla(nombre, cartas, tipo="InMainboard", color=False):
    return {"Name": nombre, "IncludeColorInName": color, "Conditions": [{"Type": tipo, "Cards": cartas}]}


def transporte(listas, reglas, api=True):
    """listas/reglas: {ruta: objeto JSON (o texto)}. api=False: la API de GitHub responde 403 (como el proxy de desarrollo)."""
    repos = {mt.CACHE: listas, mt.REGLAS: reglas}
    def h(req):
        u = str(req.url)
        for repo, fs in repos.items():
            if u.startswith(f"https://api.github.com/repos/{repo}/"):
                return httpx.Response(200, json={"tree": [{"path": p, "type": "blob"} for p in fs], "truncated": False}) if api else httpx.Response(403)
            pre = f"https://raw.githubusercontent.com/{repo}/{mt.RAMA}/"
            if u.startswith(pre) and unquote(u[len(pre):]) in fs:
                x = fs[unquote(u[len(pre):])]; return httpx.Response(200, content=x.encode() if isinstance(x, str) else json.dumps(x).encode())
        return httpx.Response(404)
    return httpx.MockTransport(h)


def reglas_base(fmt="Modern", archetypes=(), fallbacks=()):
    r = {f"Formats/{fmt}/Archetypes/{a['Name']}.json": a for a in archetypes}
    r.update({f"Formats/{fmt}/Fallbacks/{a['Name']}.json": a for a in fallbacks})
    r["Formats/card_colors.json"] = {"Lands": [{"Name": "Mountain", "Color": "R"}], "NonLands": [{"Name": "Lightning Bolt", "Color": "R"}]}
    return r


def meta_e2e(hoy=None):
    """Meta de prueba para el recorrido: «Rakdos Control» es la lista de demo-mod-01 (Tier 1 del arquetipo) y «Burn», una de rayos que pierde."""
    hoy = hoy or date.today()
    pd = json.loads((Path(__file__).resolve().parents[1] / "datos" / "page_data.json").read_text(encoding="utf-8"))
    dk = pd["mods"][0]["decks"][0]; main = {}
    for g in dk["g"]:
        for i in g["i"]: main[i[1]] = main.get(i[1], 0) + i[0]
    nb = sorted(n for n in main if n not in mt.BASICAS); clave, otra = nb[0], nb[-1]
    burn = {"Lightning Bolt": 4, "Goblin Guide": 4, "Monastery Swiftspear": 4, "Lava Spike": 4, "Rift Bolt": 4, "Skewer the Critics": 4,
            "Eidolon of the Great Revel": 4, "Boros Charm": 4, "Searing Blaze": 4, "Mountain": 24}
    listas = {}
    for k in range(6):
        f = (hoy - timedelta(days=3 + 7 * k)).isoformat(); y, m, d = f.split("-")
        mazos = [(f"rk{k}-{j}", main if j % 2 else {n: q for n, q in main.items() if n != otra}, 6, 3) for j in range(6)]
        mazos += [(f"bu{k}-{j}", burn, 3, 6) for j in range(8)]
        listas[f"Tournaments/MTGmelee/{y}/{m}/{d}/modern-open-{k}-{f}.json"] = torneo(f, f"Modern Open {k}", mazos)
    listas["Tournaments/MTGO/2020/01/01/modern-viejo.json"] = torneo("2020-01-01", "viejo", [])   # fuera de la ventana: no se pide
    reglas = reglas_base(archetypes=[regla("Control", [clave], color=True), regla("Burn", ["Goblin Guide", "Rift Bolt"], "TwoOrMoreInMainboard")],
                         fallbacks=[{"Name": "Aggro", "IncludeColorInName": True, "CommonCards": ["Lightning Bolt"]}])
    for n in main: reglas["Formats/card_colors.json"]["NonLands"].append({"Name": n, "Color": "BR"})
    return listas, reglas


def con_meta(carpeta, formato="mod", hoy=None):
    """Deja meta_<formato>.json (el de meta_e2e: «Rakdos Control» con las cartas de demo-mod-01 y «Burn», que no tienes) junto a la BD."""
    return mt.descargar(formato, Path(carpeta) / f"meta_{formato}.json", transporte(*meta_e2e(hoy)), hoy=hoy, usar_git=False)
