import re,json,collections
from build import *
CNAME={"W":"Blanco","U":"Azul","B":"Negro","R":"Rojo","G":"Verde"}
ORD="WUBRG"
def canon(A): return "".join(k for k in ORD if k in A)
def cost(c): return re.sub(r"[{}]","",c["mc"])
def kind(c):
    t=c["tl"]
    if "Land" in t: return "Tierras"
    if "Creature" in t: return "Criaturas"
    if "Instant" in t or "Sorcery" in t: return "Hechizos"
    return "Artefactos y encantamientos"
def record(deck,A,F,fmt,theme,score,sub,det,cmdr=None,title=None,pl_extra="",nb=None):
    nbl,bas=finish(deck,A,F,fmt,theme,cmdr,nb)
    items=[(q,n) for n,q in deck.items()]+[(q,n) for n,q in nbl]+[(v,k) for k,v in bas.items()]
    groups=collections.OrderedDict((h,[]) for h in ["Criaturas","Hechizos","Artefactos y encantamientos","Tierras"])
    for q,n in items:
        c=info.get(n); h=kind(c) if c else "Tierras"
        groups[h].append((q,n,cost(c) if c and n not in BAS else ""))
    for h in groups:
        if h!="Tierras": groups[h].sort(key=lambda x:(info[x[1]]["cmc"],x[1]))
        else: groups[h].sort(key=lambda x:(x[1] in BAS,x[1]))
    g=[{"h":h,"n":sum(q for q,_,_ in v),"i":[list(x) for x in v]} for h,v in groups.items() if v]
    tw=TW[theme]
    key=sorted(deck,key=lambda n:-(BASE[n]+3*tw[n]))[:5]
    lines=([f"Commander\n1 {cmdr}\n"] if cmdr else [])+["Deck"]+[f"{q} {n}" for h,v in groups.items() for q,n,_ in v]
    total=sum(x["n"] for x in g)+(1 if cmdr else 0)
    assert total==F["size"],(title,total)
    L=sum(q for q,n,_ in groups["Tierras"])
    nl=[n for n,q in deck.items() for _ in range(q)]
    cr=sum(q for n,q in deck.items() if is_creature(info[n]))+(1 if cmdr and is_creature(info[cmdr]) else 0)
    avg=sum(info[n]["cmc"] for n in nl)/len(nl)
    th=THEMES[theme]["n"]
    return dict(t=title,c=canon(A),th=th,pl=THEMES[theme]["pl"]+pl_extra,key=key,n=F["size"],cr=cr,L=L,cmc=round(avg,2),
      q=round(score),sub={k:round(v) for k,v in sub.items()},v=2,cmd=cmdr,sig=None,g=g,txt="\n".join(lines)),det
