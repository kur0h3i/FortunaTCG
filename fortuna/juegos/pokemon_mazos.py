"""P4, Pokémon: generador EXPERIMENTAL con tus cartas libres (propuesta, no un mazo competitivo; no se guarda). Sin precons: faltan
listas oficiales curadas (pokemon-precons-generador-1 §2.4)."""
import json, re
from collections import Counter
from .. import db, inventario as inv
from . import pokemon as pk

POKEMON_MAX, ENERGIA_MIN, ENERGIA_MAX = 20, 10, 20   # heurística, no competitiva: 20 Pokémon como mucho y 10-20 Energías Básicas
_CAT = {"pokemon": "pokemon", "trainer": "entrenador", "entrenador": "entrenador", "energy": "energia", "energia": "energia"}
# tipo de TCGdex (en, o es) -> Energía Básica de PTCG Live. shortcut: los nombres de tipo en español son supuestos; confirmar con una ficha real
_TIPO = {db.sin_tildes(x): en for en, *alias in (("Grass", "Planta"), ("Fire", "Fuego"), ("Water", "Agua"), ("Lightning", "Rayo", "Eléctrico"),
                                                  ("Psychic", "Psíquico", "Psíquica"), ("Fighting", "Lucha"), ("Darkness", "Oscuridad", "Oscura"),
                                                  ("Metal", "Metálico", "Metálica"), ("Fairy", "Hada")) for x in (en, *alias)}
_RADIANTE = re.compile(r"(?i)^radiant\s|\sradiante$")


def _basico(d): return db.sin_tildes(d.get("fase") or "") in ("basic", "basico")


def generar(own, catalogo) -> dict:
    """Función pura. own: {clave: copias libres}; catalogo: {clave: datos de carta_ext}. Elige el tipo con más Pokémon en líneas
    evolutivas completas (cada fase con su `evo` hasta un Básico), mete esas líneas (≤4 por nombre, hasta POKEMON_MAX), los Entrenadores
    que tengas (≤4 por nombre, 1 ACE SPEC) y rellena hasta 60 con Energía Básica del tipo (ilimitada, hasta ENERGIA_MAX). Si no alcanza,
    devuelve lo que hay y `falta`, sin inventar cartas. Las fichas antiguas (sin categoría, o una evolución sin `evo`) no se usan: aviso."""
    pool = {k: (n, catalogo[k]) for k, n in own.items() if n > 0 and k in catalogo}
    avisos = []
    desconocidas = sorted(k for k, (n, d) in pool.items() if not _CAT.get(db.sin_tildes(d.get("cat") or ""))
                          or (_CAT[db.sin_tildes(d["cat"])] == "pokemon" and not _basico(d) and not d.get("evo")))
    if sin := sorted(set(own) - set(catalogo)): desconocidas += sin
    if desconocidas: avisos.append(f"{len(desconocidas)} cartas con ficha antigua o sin ficha (vuelve a pedirlas a TCGdex): {', '.join(desconocidas[:10])}")
    def de(cat): return {k: x for k, x in pool.items() if k not in desconocidas and _CAT.get(db.sin_tildes(x[1].get("cat") or "")) == cat}
    poke, entr = de("pokemon"), de("entrenador")
    nombres = {}   # nombre sin tildes -> sus claves
    for k in sorted(poke): nombres.setdefault(db.sin_tildes(poke[k][1]["name"]), []).append(k)

    def linea(n, prof=0):   # [nombres del Básico a este] o None si falta un eslabón
        d = poke[nombres[n][0]][1]
        if _basico(d): return [n]
        prev = db.sin_tildes(d.get("evo") or "")
        if prof > 3 or prev not in nombres: return None
        r = linea(prev, prof + 1); return r and r + [n]

    def copias(n): return min(pk.COPIAS, sum(poke[k][0] for k in nombres[n]))
    lineas = {n: l for n in nombres if (l := linea(n))}
    def tipos(n): return {_TIPO[db.sin_tildes(t)] for k in nombres[n] for t in poke[k][1].get("tipos") or [] if db.sin_tildes(t) in _TIPO}
    candidatos = sorted({t for n in lineas for t in tipos(n)})
    if not candidatos:
        return dict(completo=False, tipo=None, falta=["un Pokémon Básico (o su línea evolutiva completa) de un tipo con Energía Básica"],
                    errores=[], avisos=avisos, total=0, lineas=[])
    def puntos(t): return sum(copias(m) for m in {m for n, l in lineas.items() if t in tipos(n) for m in l})
    tipo = max(candidatos, key=lambda t: (puntos(t), t))
    def radiante(m): return bool(_RADIANTE.search(poke[nombres[m][0]][1]["name"]))
    elegido, rad = Counter(), False   # nombre -> copias
    for n in sorted((n for n in lineas if tipo in tipos(n)), key=lambda n: (-len(lineas[n]), -copias(n), n)):   # primero las Fase 2
        q = {m: 1 if radiante(m) else copias(m) for m in lineas[n] if m not in elegido}
        r = any(radiante(m) for m in q)
        if (r and rad) or sum(elegido.values()) + sum(q.values()) > POKEMON_MAX: continue   # 1 Radiante por mazo
        elegido.update(q); rad = rad or r
    ls = []
    for n, q in sorted(elegido.items()):   # reparte las copias del nombre entre sus claves
        for k in nombres[n]:
            if (x := min(q, poke[k][0])) > 0: ls.append(("pokemon", x, k, poke[k][1])); q -= x
    p = sum(elegido.values())
    hueco, ace, por_nombre = pk.MAZO - p - ENERGIA_MIN, False, Counter()
    for k in sorted(entr, key=lambda k: (-entr[k][0], k)):
        d = entr[k][1]; n = db.sin_tildes(d["name"]); es_ace = db.sin_tildes(d.get("tt") or "") in pk.ACE_SPEC
        q = min(entr[k][0], pk.COPIAS - por_nombre[n], 1 if es_ace else pk.COPIAS, hueco)
        if q <= 0 or (es_ace and ace): continue
        ls.append(("entrenador", q, k, d)); por_nombre[n] += q; hueco -= q; ace = ace or es_ace
    e = min(ENERGIA_MAX, pk.MAZO - sum(x[1] for x in ls))
    ls.append(("energia", e, f"Basic {tipo} Energy", dict(name=f"Basic {tipo} Energy", cat="Energy", et="Normal")))
    total, falta = sum(x[1] for x in ls), []
    if total < pk.MAZO: falta.append(f"{pk.MAZO - total} Pokémon de tipo {tipo} o Entrenadores (las Energías Básicas se limitan a {ENERGIA_MAX})")
    v = pk.validar([dict(n=n, nombre=d.get("name") or k, datos=d) for _, n, k, d in ls])
    return dict(completo=not falta and not v["errores"], tipo=tipo, falta=falta, errores=v["errores"], avisos=avisos + v["avisos"], total=total,
                lineas=[dict(zona=z, n=n, nombre=d.get("name") or k, img=d.get("img")) for z, n, k, d in ls])


def generar_desde(c, img=True) -> dict:
    """generar() sobre tu colección de Pokémon: una ficha por clave (la primera impresión que la tenga). Aún no hay mazos de Pokémon
    construidos que bloqueen copias, así que libres = lo que tienes."""
    fichas = {}
    for k, d in c.execute("SELECT COALESCE(i.clave, i.nombre), e.datos FROM impresion i JOIN carta_ext e ON e.juego='pokemon' AND e.ext_id=i.ext_id "
                          "WHERE i.juego='pokemon' ORDER BY i.gathers_id"):
        fichas.setdefault(k, json.loads(d))
    r = generar(inv.own(c, "pokemon"), fichas)
    if not img:
        for x in r["lineas"]: x["img"] = None
    return r
