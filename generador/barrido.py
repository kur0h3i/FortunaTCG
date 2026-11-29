"""Barridos de los formatos de 60 cartas (como Modern) y de los de zona de mando (como Commander), con las opciones de Generar
(lib.OPC): colores (exacto / como máximo; C = incoloro), cartas obligatorias («en torno a») y tema."""
import sys; sys.path.insert(0,".")
from build import *
COMBOS=["W","U","B","R","G","WU","WB","WR","WG","UB","UR","UG","BR","BG","RG"]
def canon(A): return "".join(k for k in "WUBRG" if k in A)
def obligatorias(): return [n for n in OPC.get("obligatorias") or [] if n in info]
def es_comandante(n,fmt):
    c=info[n]; t=faces(c)[0]
    if fmt=="oat": return "Planeswalker" in t
    return ("Legendary" in t and (is_creature(c) or (fmt=="bra" and "Planeswalker" in t))) or "can be your commander" in ot(c)
def combos_pedidos(combos=None,base=None):
    """Combinaciones a probar: las de --combos, las de los colores pedidos o las de siempre (base); todas con los colores de las obligatorias."""
    col=OPC.get("colores") or ""; A=canon(col)
    if combos: out=list(combos)
    elif not col: out=list(COMBOS if base is None else base)
    elif not A: out=[""]
    elif OPC.get("modo")=="exacto": out=[A]
    else: out=["".join(x) for r in range(1,len(A)+1) for x in itertools.combinations(A,r)]+([""] if "C" in col else [])
    ci=set("".join(info[n]["ci"] for n in obligatorias()))
    if ci and not col and not combos and canon(ci) not in out: out.append(canon(ci))
    return [x for x in out if ci<=set(x)]
def temas_de(nombres):
    """El tema pedido; si no, los que comparten (tags ≥ .5) las obligatorias; si ninguno, todos."""
    if OPC.get("tema") in THEMES: return [OPC["tema"]]
    ts=[t for t in THEMES if any(TW[t][n]>=.5 for n in nombres)]
    return ts or list(THEMES)
def trabajos_mod(combos=None):
    return [(A,th) for A in combos_pedidos(combos) for th in temas_de(obligatorias())]
def barrer_mod(progreso=None,combos=None,max_trabajos=None,fmt="mod"):
    F=FMT[fmt]; jobs=trabajos_mod(combos)[:max_trabajos]; res=[]
    pools={}; obl=obligatorias(); forced={n:max(1,cap(n,F,fmt)) for n in obl if n not in BAS}
    for i,(A,th) in enumerate(jobs):
        pool=pools.setdefault(A,pool_for(A,fmt,F)+[n for n in forced if is_land(info[n])])
        deck=greedy(pool,F["nl"],th,F,fmt,None,A,forced)
        if deck:
            deck,sc=refine(deck,pool,A,F,fmt,th,None,iters=30,ncand=35,forced=forced)
            sco,sub,det=evaluate(deck,A,F,fmt,th)
            res.append(dict(A=A,th=th,deck=dict(deck),score=sco,sub=sub,det=det))
        if progreso: progreso(i+1,len(jobs))
    return res
def comandantes(fmt="com"):
    """La primera obligatoria que puede ir de comandante o, sin ninguna, los legendarios libres de 1 a 3 colores (0 si se pide incoloro)."""
    if (o:=[n for n in obligatorias() if es_comandante(n,fmt)]): return o[:1]
    inc="C" in (OPC.get("colores") or "")
    cmds=[n for n,c in info.items() if es_comandante(n,fmt) and legal(c,fmt) and (0<len(c["ci"]) or inc) and len(c["ci"])<=3]
    return sorted(n for n in set(cmds) if own[n]>=1)   # el comandante tiene que estar libre
def trabajos_com(combos=None,fmt="com"):
    jobs=[]; cms=comandantes(fmt); obl=obligatorias()
    cb=combos_pedidos(combos,base=[canon(info[cm]["ci"]) for cm in cms])
    for cm in cms:
        if canon(info[cm]["ci"]) not in cb: continue
        if obl: ths=temas_de([cm]+obl)
        else: ths=[t for t in ([OPC["tema"]] if OPC.get("tema") in THEMES else THEMES) if TW[t][cm]>=(1 if t=="control" else .5)]
        jobs+=[(cm,th) for th in ths]
    return jobs
def barrer_com(progreso=None,combos=None,max_trabajos=None,fmt="com"):
    F=FMT[fmt]; jobs=trabajos_com(combos,fmt)[:max_trabajos]; res=[]
    for i,(cm,th) in enumerate(jobs):
        A=canon(info[cm]["ci"])
        forced={n:1 for n in obligatorias() if n!=cm and n not in BAS}
        pool=pool_for(A,fmt,F,cm)+[n for n in forced if is_land(info[n])]
        deck=greedy(pool,F["nl"],th,F,fmt,cm,A,forced)
        if deck:
            deck,sc=refine(deck,pool,A,F,fmt,th,cm,iters=25,ncand=30,forced=forced)
            sco,sub,det=evaluate(deck,A,F,fmt,th,cm)
            res.append(dict(cm=cm,A=A,th=th,deck=dict(deck),score=sco,sub=sub,det=det))
        if progreso: progreso(i+1,len(jobs))
    return res
