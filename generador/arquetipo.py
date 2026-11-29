"""«Basado en un arquetipo del meta» (Generar): parte de la lista media de un arquetipo (META de fortuna/meta.py) y la rellena con las cartas
que puedes usar, por orden de presencia en torneos. Lo que no puedes poner se cambia por la carta de más presencia con el mismo papel
(criatura, eliminación, robo, aceleración, tierra) dentro de los colores del arquetipo. Respeta legalidad, copias, tamaño y presupuesto."""
import collections
from mkrec import *


def rol(n):
    c=info.get(n)
    if c is None: return None   # sin datos de Scryfall: no se sabe
    if is_land(c): return "tierra"
    if is_creature(c): return "criatura"
    return "eliminación" if RM[n] else "robo" if DR[n] else "aceleración" if RP[n] else "otro"


def llenar(arq,fmt):
    """arq: {nombre, centroide {carta: copias medias}, tier, cuota, wr}. Devuelve el registro del mazo (con rec["arq"]) o None si no se
    llega al tamaño con cartas legales."""
    F=FMT[fmt]; cen=arq.get("centroide") or {}
    quiere={n:max(1,int(q+.5)) for n,q in cen.items() if q>=.5 and n not in BAS}   # copias de la lista media, redondeadas
    if not quiere: return None
    orden=sorted(quiere,key=lambda n:(-PRES.get(n,0),-cen[n],n))
    A=canon("".join(info[n]["ci"] for n in orden if rol(n) not in (None,"tierra")))
    col=canon(OPC.get("colores") or "")   # tier objetivo con colores pedidos: solo los arquetipos que caben en ellos
    if not OPC.get("arquetipo") and OPC.get("colores") and (A!=col if OPC.get("modo")=="exacto" else not set(A)<=set(col)): return None
    # la lista media no trae básicas: tierras = no básicas conocidas + lo que le falta a la media para llegar a 60
    L=max(16,min(28,int(sum(cen[n] for n in orden if rol(n)=="tierra")+max(0,F["size"]-sum(cen.values()))+.5)))
    NL=F["size"]-L
    todo=collections.Counter(); gastado=[0]
    def tope(n): return cap(n,F,fmt) if n in info and legal(info[n],fmt) and allowed_colors(info[n],A) else 0
    def coste(n): return 0 if todo[n]<TENGO[n] else PRECIO.get(n,10**9)
    def cabe1(n): return todo[n]<tope(n) and (PRESUP is None or not coste(n) or gastado[0]+coste(n)<=PRESUP)
    def poner(n,k):
        p=0
        while p<k and cabe1(n): gastado[0]+=coste(n); todo[n]+=1; p+=1
        return p
    def n_no_t(): return sum(q for n,q in todo.items() if not is_land(info[n]))
    faltan=[]
    for n in orden:   # hechizos de la lista media, de más a menos presencia, hasta su tamaño
        if rol(n)=="tierra" or n_no_t()>=NL: continue
        k=min(quiere[n],NL-n_no_t()); p=poner(n,k)
        if p<k: faltan.append((n,k-p))
    pool=pool_for(A,fmt,F); sust=collections.Counter()
    def mejor(r,cm):
        cs=[x for x in pool if cabe1(x)]
        return max(cs,key=lambda x:(rol(x)==r,PRES.get(x,0),TENGO[x]>todo[x],-abs(info[x]["cmc"]-cm) if cm is not None else 0,BASE[x],x)) if cs else None
    for n,k in faltan:   # el equivalente de más presencia con el mismo papel
        for _ in range(k):
            if n_no_t()>=NL: break
            x=mejor(rol(n),info[n]["cmc"] if n in info else None)
            if x is None: break
            poner(x,1); sust[(n,x)]+=1
    while n_no_t()<NL:   # presupuesto o pocas cartas de ese papel: la mejor que quede
        x=mejor(None,None)
        if x is None: return None
        poner(x,1)
    usadas=0; falta_t=0
    for n in orden:   # tierras no básicas de la lista media
        if rol(n)!="tierra": continue
        k=min(quiere[n],L-usadas); p=poner(n,k) if k>0 else 0; usadas+=p; falta_t+=max(0,k-p)
    for n,q in lands_for(A,"",F,None,fmt):   # las que faltan, con tus tierras de esos colores
        if falta_t<=0: break
        if todo[n]: continue
        p=poner(n,min(q,falta_t,L-usadas)); usadas+=p; falta_t-=p
    deck=collections.Counter({n:q for n,q in todo.items() if not is_land(info[n])})
    nb=[(n,q) for n,q in todo.items() if is_land(info[n])]
    th=max(THEMES,key=lambda t:(sum(TW[t][n]*q for n,q in deck.items()),t))
    score,sub,det=evaluate(deck,A,F,fmt,th)
    nom=arq.get("nombre") or "Arquetipo"
    rec,_=record(deck,A,F,fmt,th,score,sub,det,title=f"{nom}: tu versión",nb=nb)
    rec["th"]="Arquetipo del meta"
    rec["pl"]=(f"Lista media de {nom} en los torneos recientes, rellenada con las cartas que puedes usar por orden de presencia; las que no "
               "puedes poner se cambian por las de más presencia con el mismo papel y colores. Sus cartas clave son las del arquetipo.")
    rec["arq"]=dict(nombre=nom,tier=arq.get("tier"),cuota=arq.get("cuota"),wr=arq.get("wr"),
                    sustituidas=[[a,b,q] for (a,b),q in sust.items()],sin_datos=sorted(n for n in quiere if n not in info))
    return rec
