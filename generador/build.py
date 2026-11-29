import itertools, random, time
from tags import *
CN={"W":"Blanco","U":"Azul","B":"Negro","R":"Rojo","G":"Verde"}
FMT={
 "mod":dict(size=60,nl=37,maxc=4,share_t=.85,core_t=18,cmc_rng=(2.3,3.1),hi_cap=3,low_min=12,cr_min=10,rem_t=10,drw_t=8,rmp_t=0,tw=3.0,cap_colorless=1,curve=[.14,.30,.26,.18,.12,0]),
 "com":dict(size=100,nl=63,maxc=1,share_t=.65,core_t=24,cmc_rng=(2.6,3.4),hi_cap=8,low_min=0,cr_min=14,rem_t=12,drw_t=12,rmp_t=12,tw=2.5,cap_colorless=3,curve=[.08,.20,.24,.20,.12,.16]),
}
# el resto de formatos de fortuna/consistencia.py: los de 60 cartas y 4 copias juegan como Modern; Brawl y Oathbreaker (60, singleton, con
# zona de mando) como Commander con 35 hechizos y 24 tierras. La legalidad sale de la caché de Scryfall de cada carta (lg[fmt]).
for _k in ("std","pio","his","tim","leg","vin","pau"): FMT[_k]=dict(FMT["mod"])
FMT["bra"]=dict(FMT["com"],size=60,nl=35,core_t=14,hi_cap=5,low_min=4,cr_min=10,rem_t=8,drw_t=7,rmp_t=5,cap_colorless=2)
FMT["oat"]=dict(FMT["bra"])
MANDO=("com","bra","oat")
SIN_TENER=bool(OPC.get("sin_tener")); PRESUP=OPC.get("presupuesto")   # presupuesto: céntimos máximos de lo que falta (solo con sin_tener)
def faltan(deck): return sum(max(0,q-TENGO[n]) for n,q in deck.items())
def gasto(deck): return sum(max(0,q-TENGO[n])*PRECIO.get(n,10**9) for n,q in deck.items())   # sin precio conocido no cabe en un presupuesto
def cabe(deck): return PRESUP is None or gasto(deck)<=PRESUP
def cap(n,F,fmt): return min(own[n],1 if info[n]["lg"].get(fmt)=="restricted" else F["maxc"])
def base(c):
    er=c["er"] or 30000
    b=max(0,6-math.log10(er+1)*1.2)+{"mythic":2,"rare":1.5,"uncommon":.6,"common":0}[c["r"]]+min(2,float(c["usd"] or 0)/2)
    if removal(c): b+=1.4+(0.4 if c["cmc"]<=3 else 0)
    if drawer(c): b+=1.0
    if ramp(c): b+=0.8
    if is_creature(c):
        try:
            eff=(int(c["pw"])+int(c["tg"]))/(c["cmc"]+1.5); b+=max(-1,min(1.2,(eff-1.1)*1.5))
        except (TypeError,ValueError): pass
        kws=set(c["kw"]); b+=min(0.9,0.3*len(kws&{"Flying","Menace","Trample","Haste","Deathtouch","Lifelink","First strike","Vigilance","Reach"}))
        if "Defender" in kws: b-=0.5
        if c["cmc"]>=7: b-=1
    if c["name"]=="Traxos, Scourge of Kroog": b-=1.5
    return b
COLOR_BOUND={"The Water Crystal":"U","The Wind Crystal":"W","Flow of Knowledge":"U","Sardian Cliffstomper":"R","Hill Gigas":"R","Call the Mountain Chocobo":"R"}
PRES=META.get("presencia") or {}   # fracción de las listas recientes del formato que la juegan (fortuna/meta.py); sin meta, {}
def bono_meta(n): return 3*min(1,PRES.get(n,0)/.15)   # una carta en el 15 % de las listas ya suma lo máximo; pesa como una rara buena
BASE={n:base(c)+bono_meta(n) for n,c in info.items()}
def pct_table(key):
    pool=sorted([n for n,c in info.items() if n not in BAS and not is_land(c) and legal(c,key)],key=lambda n:BASE[n])
    return {n:i/max(1,len(pool)-1) for i,n in enumerate(pool)}
class _Pct(dict):   # por formato, al pedirlo
    def __missing__(s,k): s[k]=pct_table(k); return s[k]
PCT=_Pct()
RM={n:removal(c) for n,c in info.items()}; DR={n:drawer(c) or bool(re.search(r"scry|surveil|loot|discard a card\. draw",ot(c))) for n,c in info.items()}; RP={n:ramp(c) for n,c in info.items()}
TW={t:{n:th["fn"](c) for n,c in info.items()} for t,th in THEMES.items()}
def allowed_colors(c,A): return set(c["ci"])<=set(A)
def lands_for(A,theme,F,pips_share,fmt):
    """elige tierras no básicas y devuelve (lista [(n,q)], coste de maná)"""
    cands=[]
    for n,c in info.items():
        # shortcut: las tierras no básicas salen solo de las que tienes (también con «incluir cartas que no tengo»); abrirlo si se piden duales
        if n in BAS or not is_land(c) or not legal(c,fmt) or not allowed_colors(c,A) or TENGO[n]<=0: continue
        pm=set(c["pm"])&set("WUBRG")
        if len(c["ci"])==2 and set(c["ci"])==set(A): s=3.0
        elif n=="Evolving Wilds": s=1.5 if len(A)>1 else .4
        elif n=="Surveillance Room": s=1.0 if len(A)>1 else .6
        elif n=="Villainous Hideout": s=1.0 if theme=="tribe:Villain" else -9
        elif n=="Secluded Courtyard": s=.5 if theme.startswith("tribe") else -9
        elif n=="Jidoor, Aristocratic Capital // Overture": s=.5 if "U" in A else -9
        elif not pm and c["pm"]=="C": s=.25 if len(A)==1 else .05
        else: s=-9
        if s>0: cands.append((s,n))
    cands.sort(reverse=True); out=[]; colorless=0
    for s,n in cands:
        c=info[n]
        if c["pm"]=="C":
            if colorless>=F["cap_colorless"]: continue
            colorless+=1
        out.append((n,min(TENGO[n],F["maxc"],2 if n=="Evolving Wilds" else 1)))
    return out
def evaluate(deck,A,F,fmt,theme,cmdr=None):
    """deck: Counter nombre->copias (solo no tierras). Devuelve (score, subscores dict, detalles)"""
    nl=[n for n,q in deck.items() for _ in range(q)]; N=len(nl); cs=[info[n] for n in nl]
    q=100*sum(PCT[fmt].get(n,.5) for n in nl)/N
    tw=TW[theme]; share=sum(1 for n in nl if tw[n]>=.5)/N; core=sum(1 for n in nl if tw[n]>=1)
    s=100*(.6*min(1,share/F["share_t"])+.4*min(1,core/F["core_t"]))
    if cmdr and tw[cmdr]<.5: s*=.8
    avg=sum(c["cmc"] for c in cs)/N; lo,hi=F["cmc_rng"]
    bk=[0]*6
    for c in cs: bk[min(5,int(c["cmc"]))if c["cmc"]>=1 else 0]+=1
    # cubos: <=1, 2, 3, 4, 5, 6+
    bk=[sum(1 for c in cs if c["cmc"]<=1),sum(1 for c in cs if c["cmc"]==2),sum(1 for c in cs if c["cmc"]==3),sum(1 for c in cs if c["cmc"]==4),sum(1 for c in cs if c["cmc"]==5),sum(1 for c in cs if c["cmc"]>=6)]
    dist=sum(abs(b/N-i) for b,i in zip(bk,F["curve"]))/2
    pen=dist*160+max(0,lo-avg)*25+max(0,avg-hi)*25
    pen+=3*max(0,F["low_min"]-sum(1 for c in cs if c["cmc"]<=2))
    cr=sum(1 for c in cs if is_creature(c)); pen+=2*max(0,F["cr_min"]-cr)
    pen+=8*sum(1 for n in nl if n in COLOR_BOUND and len(set(A))>1)
    cv=max(0,100-pen)
    rem=sum(RM[n] for n in nl); drw=sum(DR[n] for n in nl); rmp=sum(RP[n] for n in nl)
    parts=[min(1,rem/F["rem_t"]),min(1,drw/F["drw_t"])]+([min(1,rmp/F["rmp_t"])] if F["rmp_t"] else [])
    iv=100*sum(parts)/len(parts)
    mv=100
    if len(A)>1:
        pp={k:sum(c["mc"].count(k) for c in cs) for k in A}; tot=sum(pp.values()) or 1
        minor=min(pp.values())/tot
        mv-=max(0,.25-minor)*120
        dbl=sum(1 for c in cs if all(c["mc"].count(k)>=2 for k in A)); mv-=3*max(0,dbl-1)
        hard=sum(1 for c in cs if sum(1 for k in A if c["mc"].count(k)>=2)>=1); mv-=0.4*max(0,hard-14)
    mv=max(0,mv)
    score=.30*q+.30*s+.15*cv+.17*iv+.08*mv
    return score,dict(cal=q,sin=s,cur=cv,int=iv,man=mv),dict(avg=avg,cr=cr,rem=rem,drw=drw,rmp=rmp,share=share,core=core)
def pool_for(A,fmt,F,cmdr=None):
    out=[]
    for n,c in info.items():
        if n in BAS or is_land(c) or not legal(c,fmt) or not allowed_colors(c,A): continue
        if cmdr and n==cmdr: continue
        if own[n]<=0: continue   # solo cartas libres
        out.append(n)
    return out
def _adj(n,F,tw,A): return BASE[n]+F["tw"]*tw[n]-(2.5 if n in COLOR_BOUND and len(set(A))>1 else 0)-(1.5 if SIN_TENER and TENGO[n]<=0 else 0)
def greedy(pool,N,theme,F,fmt,cmdr=None,A='',forced=None):
    """forced: {nombre: copias} que van sí o sí (las cartas «en torno a» las que se genera)."""
    tw=TW[theme]
    adj={n:_adj(n,F,tw,A) for n in pool}
    cap_={n:cap(n,F,fmt) for n in pool}
    deck=collections.Counter(forced or {}); hi=sum(q for n,q in deck.items() if info[n]["cmc"]>=5); g=gasto(deck)
    def vale(n,k):   # la copia k+1 de n: con presupuesto, solo si cabe; si no la tienes, vale un poco menos
        if k<TENGO[n]: return adj[n]*(0.93**k)
        if PRESUP is not None and g+PRECIO.get(n,10**9)>PRESUP: return None
        return adj[n]*(0.93**k)-(1.0 if SIN_TENER else 0)
    order=sorted(pool,key=lambda n:-adj[n])
    while sum(deck.values())<N:
        best=None
        for n in order:
            k=deck[n]
            if k>=cap_[n]: continue
            if info[n]["cmc"]>=5 and hi>=F["hi_cap"]: continue
            v=vale(n,k)
            if v is None: continue
            if best is None or v>best[0]: best=(v,n)
            if k==0: break   # order sorted: first with k==0 is best among unused; copies compared below
        # comparar con copias adicionales de cartas ya elegidas
        for n in list(deck):
            k=deck[n]
            if k<cap_[n] and not(info[n]["cmc"]>=5 and hi>=F["hi_cap"]):
                v=vale(n,k)
                if v is not None and (best is None or v>best[0]): best=(v,n)
        if best is None: return None
        if deck[best[1]]>=TENGO[best[1]]: g+=PRECIO.get(best[1],10**9)
        deck[best[1]]+=1
        if info[best[1]]["cmc"]>=5: hi+=1
    return deck
def refine(deck,pool,A,F,fmt,theme,cmdr=None,iters=40,ncand=45,forced=None):
    tw=TW[theme]; cap_={n:cap(n,F,fmt) for n in pool}; forced=forced or {}
    N=sum(deck.values()); obj=lambda d:evaluate(d,A,F,fmt,theme,cmdr)[0]-(8*faltan(d)/N if SIN_TENER else 0)
    cur=obj(deck)
    cand=sorted(pool,key=lambda n:-_adj(n,F,tw,A))[:ncand+len(deck)]
    for _ in range(iters):
        best=None
        for out in list(deck):
            if deck[out]<=forced.get(out,0): continue
            for inn in cand:
                if inn==out or deck[inn]>=cap_[inn]: continue
                d2=deck.copy(); d2[out]-=1
                if d2[out]==0: del d2[out]
                d2[inn]+=1
                if not cabe(d2): continue
                sc=obj(d2)
                if sc>cur+1e-9 and (best is None or sc>best[0]): best=(sc,d2)
        if not best: break
        cur,deck=best
    return deck,cur
def finish(deck,A,F,fmt,theme,cmdr=None,nb=None):
    """añade tierras y devuelve estructura completa; nb: las no básicas ya elegidas [(n,q)] (si no, las de lands_for)"""
    N=F["size"]-(1 if cmdr else 0)
    nl_n=sum(deck.values()); L=N-nl_n
    if nb is None: nb=[x for x in lands_for(A,theme,F,None,fmt) if x[0] not in deck]   # una tierra obligatoria ya va en deck
    nbl=[]; used=0
    for n,q in nb:
        q=min(q,L-used)
        if q>0: nbl.append((n,q)); used+=q
    basics=L-used
    if not A: return nbl,({"Wastes":basics} if basics>0 else {})   # incoloro
    cs=[info[n] for n,q in deck.items() for _ in range(q)]+([info[cmdr]] if cmdr else [])
    pp={k:sum(c["mc"].count(k) for c in cs) for k in A}; tot=sum(pp.values()) or 1
    # fuentes aportadas por no básicas
    src={k:sum(q for n,q in nbl if k in info[n]["pm"] and info[n]["pm"]!="BCGRUW") for k in A}
    want={k:(L*pp[k]/tot) for k in A}
    bas={k:max(0,round(want[k]-src[k])) for k in A}
    diff=basics-sum(bas.values())
    order=sorted(A,key=lambda k:-pp[k])
    i=0
    while diff!=0:
        k=order[i%len(order)]
        if diff>0: bas[k]+=1; diff-=1
        elif bas[k]>0: bas[k]-=1; diff+=1
        i+=1
    # mínimo de fuentes del color menor
    return nbl,{ {"W":"Plains","U":"Island","B":"Swamp","R":"Mountain","G":"Forest"}[k]:v for k,v in bas.items() if v>0}
