import json, math, re, csv, glob, collections
W="../datos/"
BAS={"Plains","Island","Swamp","Mountain","Forest","Wastes"}
import os
_ent=os.environ.get("FORTUNA_ENTRADA")   # Fortuna: JSON {"cartas":[registros cards_full], "libre":{nombre:copias libres}}
if _ent:
    _d=json.load(open(_ent)); cards=_d["cartas"]
    own=collections.Counter(_d["libre"]); own_set=collections.defaultdict(collections.Counter); info={}
    for c in cards:   # info incluye todas las cartas poseídas aunque tengan 0 libres: los percentiles PCT no cambian de escala
        if c["name"] not in info or (c["er"] or 1e9)<(info[c["name"]]["er"] or 1e9): info[c["name"]]=c
    OPC=_d.get("opciones") or {}; PRECIO=_d.get("precios") or {}; META=_d.get("meta") or {}   # meta: presencia por carta y arquetipos (fortuna/meta.py)
else:
    cards=json.load(open(W+"cards_full.json"))
    qty={}
    for f in sorted(glob.glob("../datos/muestra-csv/*.csv")):
        for r in csv.DictReader(open(f,encoding="utf-8-sig")):
            k=(r["Set"].lower(),r["CollectorNumber"]); qty[k]=qty.get(k,0)+int(r["Quantity"] or 0)+int(r["FoilQuantity"] or 0)
    own=collections.Counter(); own_set=collections.defaultdict(collections.Counter); info={}
    for c in cards:
        q=qty[(c["s"],c["n"])]; own[c["name"]]+=q; own_set[c["s"]][c["name"]]+=q
        if c["name"] not in info or (c["er"] or 1e9)<(info[c["name"]]["er"] or 1e9): info[c["name"]]=c
    OPC={}; PRECIO={}; META={}
# opciones de Generar (ver fortuna/trabajos.py): TENGO son las copias de verdad; con sin_tener, own deja usar cualquier carta conocida
TENGO=collections.Counter(own)
if OPC.get("sin_tener"): own=collections.Counter({n:99 for n in info if n not in BAS})
def legal(c,fmt): return c["lg"].get(fmt) in ("legal","restricted")
def faces(c): return c["tl"].split(" // ")
def subtypes(c):
    out=set()
    for f in faces(c):
        if "—" in f: out.update(f.split("—",1)[1].split())
    return out
def types(c):
    out=set()
    for f in faces(c): out.update(f.split("—")[0].split())
    return out
def is_creature(c): return "Creature" in faces(c)[0].split("—")[0]
def is_land(c): return "Land" in faces(c)[0].split("—")[0]
def front_cost(c): return re.sub(r"[{}]","",c["mc"])
def pips(c):
    m=c["mc"]; return {k:m.count(k) for k in "WUBRG"}
