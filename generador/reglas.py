"""Reglas de validación de mazos (extraídas de validate.py). Puro: sin E/S ni datos globales."""
import collections, re

BAS = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}
# etiqueta de page_data -> (clave de legalidad, tamaño, copias máx., sets permitidos)
RULE = {"Standard": ("std", 60, 4, {}), "Modern": ("mod", 60, 4, {}), "Pioneer": ("pio", 60, 4, {}), "Pauper": ("pau", 60, 4, {}),
        "Commander": ("com", 100, 1, {}), "Brawl": ("bra", 60, 1, {}), "Oathbreaker": ("oat", 60, 1, {}),
        "Legacy": ("leg", 60, 4, {}), "Vintage": ("vin", 60, 4, {}), "Historic": ("his", 60, 4, {}), "Timeless": ("tim", 60, 4, {}),
        "Sealed FIN": (None, 40, 99, {"fin", "fca"}), "Sealed MSH": (None, 40, 99, {"msh"}), "Cubo BRO+NEO": (None, 40, 99, {"bro", "neo"})}


def parse(txt):
    """'Commander\\n1 X\\n\\nDeck\\n4 Y' -> {sección: Counter(nombre->copias)}"""
    sec = "Deck"; res = collections.defaultdict(collections.Counter)
    for ln in txt.split("\n"):
        ln = ln.strip()
        if not ln: continue
        m = re.match(r"(\d+) (.+)$", ln)
        if m: res[sec][m.group(2)] += int(m.group(1))
        else: sec = ln
    return res


def validar_mazo(tag, label, txt, info, own, own_set=None):
    """Devuelve (problemas, copias_no_básicas). label es la clave de RULE ('Modern', 'Commander'...). Los singleton piden el tamaño
    exacto; los demás, como mínimo. Una carta sin ese formato en sus datos no se marca (no hay con qué comprobarla); una restringida
    (Vintage) vale con 1 copia.
    own: Counter nombre->copias poseídas (o libres). own_set: set->Counter, solo para formatos con sets fijos."""
    fmt, size, maxc, sets = RULE[label]
    probs = []; total = 0
    P = parse(txt)
    allc = collections.Counter()
    for s in P.values(): allc.update(s)
    if (sum(allc.values()) != size) if maxc == 1 else (sum(allc.values()) < size): probs.append((tag, "tamaño", sum(allc.values()), size))
    for name, q in allc.items():
        if name in BAS: continue
        total += q
        have = sum(own_set[s][name] for s in sets) if sets else own[name]
        if have < q: probs.append((tag, "NO TIENES suficientes", name, q, "tienes", have))
        c = info.get(name); lg = (c or {}).get("lg", {}).get(fmt) if fmt else None
        if q > maxc: probs.append((tag, "copias", name, q))
        if lg == "restricted" and q > 1: probs.append((tag, "restringida", name, q))
        elif lg not in (None, "legal", "restricted"): probs.append((tag, "no legal " + fmt, name, lg))
        if label in ("Commander", "Brawl", "Oathbreaker") and q > 1: probs.append((tag, "singleton", name, q))
    if label in ("Commander", "Brawl"):
        cm = list(P.get("Commander", {}))
        if not cm: probs.append((tag, "sin comandante"))
        else:
            cid = set(info[cm[0]]["ci"]) if cm[0] in info else None
            for name in allc:
                if name in BAS or name not in info: continue
                if not set(info[name]["ci"]) <= cid: probs.append((tag, "identidad de color", name, info[name]["ci"], "cmd", cm[0], "".join(sorted(cid))))
    return probs, total
