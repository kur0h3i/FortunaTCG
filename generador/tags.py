from lib import *
def ot(c): return c["ot"].lower()
def has(c,*ws): return any(w in ot(c) for w in ws)
from temas import TRIBES
def tribe_fn(words):
    def f(c):
        subs={s.lower() for s in subtypes(c)}|{w for w in ["chocobo"] if "chocobo" in c["name"].lower() and "chocobo" in words}
        if is_creature(c) and any(w in subs for w in words): return 1.0
        # payoff: el texto menciona la tribu (pero no solo como tipo del token propio)
        if any(re.search(r"\b"+w+"s?\b",ot(c)) for w in words) and not is_creature(c): return 1.0
        if any(re.search(r"\b"+w+"s?\b",ot(c)) for w in words): return 1.0
        return 0.0
    return f
def eq_fn(c):
    if "Equipment" in subtypes(c) or has(c,"job select","equipped creature"): return 1.0
    if "Hero" in subtypes(c) or has(c,"attach","modified","equip {"): return .5
    return 0.
def spells_fn(c):
    if has(c,"noncreature spell","instant or sorcery","instant and sorcery","prowess") or "Prowess" in c["kw"] or "Tiered" in c["kw"]: return 1.0
    if ("Instant" in types(c) or "Sorcery" in types(c)) and c["cmc"]<=3: return .5
    return 0.
def art_fn(c):
    if has(c,"artifact","vehicle","treasure","powerstone","crew ") or "Vehicle" in subtypes(c): return 1.0
    if "Artifact" in types(c) and not is_land(c): return .5
    return 0.
def cnt_fn(c):
    if has(c,"+1/+1 counter","power-up","proliferate","counter on"): return 1.0
    if has(c,"counters"): return .5
    return 0.
def land_fn(c):
    if "Landfall" in c["kw"] or has(c,"landfall","land enters","additional land","land you control enters"): return 1.0
    if has(c,"search your library for a basic land","search your library for up to two basic land","land card") and not is_land(c): return .5
    return 0.
def grave_fn(c):
    if has(c,"graveyard","surveil","mill","flashback","unearth","escape") or any(k in c["kw"] for k in("Surveil","Mill","Flashback","Unearth")): return 1.0
    return 0.
def token_fn(c):
    if has(c,"create") and has(c,"token"): return 1.0
    if has(c,"token"): return .5
    return 0.
def saga_fn(c):
    if "Saga" in subtypes(c) or c["name"].startswith("Summon:") or has(c,"lore counter","saga"): return 1.0
    return 0.
def removal(c):
    return bool(re.search(r"deals \d+ damage to (any target|target creature|target creature or planeswalker)|destroy target|exile target (creature|nonland|artifact|permanent|nonland permanent)|target creature gets -\d+/-\d+|counter target|return target .* to its owner's hand|doesn't untap|stun counter|can't attack or block|deals damage equal to",ot(c)))
def drawer(c): return bool(re.search(r"draw (a|two|three|four|x|that many|another) cards?|draw a card|then draw|cards? for each",ot(c)))
def ramp(c): return (not is_land(c)) and (bool(c["pm"]) or bool(re.search(r"add \{|search your library for (a|up to two) basic land|treasure|powerstone",ot(c))))
def control_fn(c):
    if (removal(c) or drawer(c)) and not is_creature(c): return 1.0
    if removal(c) or drawer(c): return .5
    return 0.
from temas import TEMAS
FN={"equip":eq_fn,"spells":spells_fn,"artifacts":art_fn,"counters":cnt_fn,"landfall":land_fn,"graveyard":grave_fn,"tokens":token_fn,"sagas":saga_fn,"control":control_fn}
THEMES={k:dict(n=n,pl=pl,fn=FN[k]) for k,(n,pl) in TEMAS.items()}
for t,w in TRIBES.items():
    THEMES["tribe:"+t]=dict(n=t,pl=f"Tribal de {t.lower()}: criaturas del tipo y cartas que las potencian.",fn=tribe_fn(w))
