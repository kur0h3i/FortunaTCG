"""Elección final de mazos a partir de un barrido. (No se llama select.py: taparía el módulo de la librería estándar.)"""
import collections
from mkrec import *
def elegir_mod(res,n=10):
    """≤2 por combinación de color, tema sin repetir, ≤1 tribal con share≥.45, −1,5 por combinación repetida.
    Para si no queda candidato (antes fallaba con best=None)."""
    chosen=[];used=set();combo=collections.Counter(); lim=n if OPC.get("colores") else 2   # con los colores pedidos, sin tope por combinación
    while len(chosen)<n:
        best=None
        for r in res:
            th=r["th"]
            if th in used or combo[r["A"]]>=lim: continue
            if th.startswith("tribe:") and (r["det"]["share"]<.45 or any(c["th"].startswith("tribe:") for c in chosen)): continue
            v=r["score"]-1.5*combo[r["A"]]
            if best is None or v>best[0]: best=(v,r)
        if best is None: break
        r=best[1]; chosen.append(r); used.add(r["th"]); combo[r["A"]]+=1
    return chosen
def registros_mod(chosen,fmt="mod"):
    F=FMT[fmt]; recs=[]
    for r in chosen:
        A=r["A"]; th=r["th"]; deck=collections.Counter(r["deck"])
        cn="-".join(CNAME[k] for k in ORD if k in A) or "Incoloro"
        rec,det=record(deck,A,F,fmt,th,r["score"],r["sub"],r["det"],title=f'{THEMES[th]["n"]} {cn}')
        d=r["det"]
        rec["pl"]+=f' {round(d["share"]*100)}% de los hechizos encajan con el plan; {round(d["rem"])} cartas de eliminación y {round(d["drw"])} de robo o selección.'
        recs.append(rec)
    return recs
from bracket import bracket
def _tribal(r): return r["th"].startswith("tribe:")
def elegir_com(res,n=10,fmt="com"):
    """Sustituye la lista `want` escrita a mano. Por puntuación: comandante distinto, ≤2 por combinación de color
    (−1,5 por repetida, como en Modern), tema distinto (si no llega a n se relaja solo esta regla), ≤1 tribal y bracket 2 (en Commander;
    si con las obligatorias ninguno es bracket 2, los demás). Con un solo comandante posible (el elegido), varios temas suyos."""
    cand=[r for r in res if bracket([info[x] for x in list(r["deck"])+[r["cm"]]])[0]==2] if fmt=="com" else res
    if not cand and OPC.get("obligatorias"): cand=res
    uno=len({r["cm"] for r in cand})==1; lim=n if OPC.get("colores") or uno else 2
    chosen=[]; cms=set(); used=set(); combo=collections.Counter()
    for relajar in (False,True):
        while len(chosen)<n:
            best=None
            for r in cand:
                if r in chosen or (r["cm"] in cms and not uno) or combo[r["A"]]>=lim: continue
                if not relajar and r["th"] in used: continue
                if _tribal(r) and (r["det"]["share"]<.45 or any(_tribal(c) for c in chosen)): continue
                v=r["score"]-1.5*combo[r["A"]]
                if best is None or v>best[0]: best=(v,r)
            if best is None: break
            r=best[1]; chosen.append(r); cms.add(r["cm"]); used.add(r["th"]); combo[r["A"]]+=1
    return chosen
def _tk(cartas):
    """fichas de Scryfall (all_parts) -> [[etiqueta, [cartas del mazo que las crean]]]"""
    d=collections.OrderedDict()
    for n in cartas:
        for t in info[n].get("tk",[]): d.setdefault(f'{t["n"]} ({t["t"]})',[]).append(n)
    return [[k,v] for k,v in d.items()]
def _gd(rec,cmdr=None):
    cl=", ".join(rec["key"])
    return ("Texto automático: nadie lo ha revisado ni se ha jugado. "+rec["pl"]+(f" Comandante: {cmdr}." if cmdr else "")+f" Cartas clave: {cl}.")
def _firma(rec,deck,cm):
    """Oathbreaker: el hechizo distintivo (el instantáneo o conjuro mejor puntuado del mazo) pasa a la zona de mando, junto al planeswalker."""
    hz=[n for n in deck if {"Instant","Sorcery"}&types(info[n])]
    if not hz: return rec
    s=max(hz,key=lambda n:BASE[n]); ls=rec["txt"].split("\n")
    ls.remove(f"1 {s}"); ls.insert(ls.index(f"1 {cm}")+1,f"1 {s}")
    rec["txt"]="\n".join(ls); rec["firma"]=s
    return rec
def registros_com(chosen,fmt="com"):
    F=FMT[fmt]; recs=[]
    for r in chosen:
        A=r["A"]; th=r["th"]; deck=collections.Counter(r["deck"]); cm=r["cm"]; d=r["det"]
        title=f'{cm.split(" // ")[0]}: {THEMES[th]["n"].lower()}'
        rec,_=record(deck,A,F,fmt,th,r["score"],r["sub"],d,cmdr=cm,title=title)
        rec["pl"]+=f' {round(d["share"]*100)}% de los hechizos encajan con el plan; {round(d["rem"])} cartas de eliminación, {round(d["drw"])} de robo o selección y {round(d["rmp"])} de aceleración.'
        if fmt=="com": rec["br"],rec["flags"]=bracket([info[n] for n in list(deck)+[cm]])
        if fmt=="oat": rec=_firma(rec,deck,cm)
        recs.append(rec)
    return recs
def auto(rec):
    """Añade tk (fichas de Scryfall) y gd automático, marcado como tal. Lo usa run.py; los scripts viejos no."""
    nombres=[m.group(2) for ln in rec["txt"].split("\n") if (m:=re.match(r"(\d+) (.+)$",ln.strip())) and m.group(2) in info]
    rec["tk"]=_tk(list(dict.fromkeys(nombres))); rec["gd"]=_gd(rec,rec.get("cmd")); rec["auto"]=True
    return rec
