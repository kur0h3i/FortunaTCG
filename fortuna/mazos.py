"""Importación de los mazos de demostración y utilidades de listas. Usa las reglas del generador."""
import json, sys
from . import db
from .juegos import TODOS as JUEGOS
from .db import DATOS, RAIZ

GENERADOR = RAIZ / "generador"
if str(GENERADOR) not in sys.path:
    sys.path.insert(0, str(GENERADOR))
from reglas import BAS, parse, validar_mazo  # noqa: E402

FORMATO = {"Modern": "mod", "Commander": "com"}
FORMATOS_MAZO = {k: tuple(getattr(m, "columnas", m.formatos)) for k, m in JUEGOS.items()}   # la BD ya no lo limita con un CHECK: lo valida la app según el juego


def columna(juego, formato) -> str:
    """El valor de mazo.formato para un formato elegible: él mismo si la columna lo admite; si no, «otro» (el real va en el registro)."""
    return formato if formato in FORMATOS_MAZO[juego] else "otro"


def formato_de(f, reg) -> str:
    """Formato de verdad de un mazo de Magic: la columna o, si es «otro», el de registro (plan: formato_real; precon: precon.fmt)."""
    if f["formato"] != "otro": return f["formato"]
    return reg.get("formato_real") or reg.get("precon", {}).get("fmt") or "otro"


def _insertar(c, id_, formato, reg, origen, label=None, trabajo_id=None, guardado=1, juego="mtg", cartas=None):
    """Idempotente: si el id existe no toca nada (conserva construido, favorito...) y si se borró (lápida) tampoco
    lo resucita. Devuelve True si insertó. cartas: {nombre: [copias, es_comandante]} para los juegos sin texto de Magic
    (Riftbound); sin él, se leen de reg['txt']."""
    if formato not in FORMATOS_MAZO[juego]: raise ValueError(f"formato de mazo no válido: {formato}")
    if c.execute("SELECT 1 FROM mazo WHERE id=? UNION ALL SELECT 1 FROM mazo_borrado WHERE id=?", (id_, id_)).fetchone():
        return False
    if cartas is None:
        cartas = {}
        for sec, cnt in parse(reg["txt"]).items():
            for n, q in cnt.items():
                e = cartas.setdefault(n, [0, 0]); e[0] += q; e[1] |= int(sec == "Commander")
    c.execute("INSERT INTO mazo(id,formato,titulo,colores,tema,comandante,registro,origen,trabajo_id,guardado,creado,juego) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
              (id_, formato, reg["t"], reg.get("c"), reg.get("th"), reg.get("cmd"), json.dumps(reg, ensure_ascii=False),
               origen, trabajo_id, guardado, db.ahora(), juego))
    c.executemany("INSERT INTO mazo_carta VALUES (?,?,?,?)", [(id_, n, q, k) for n, (q, k) in cartas.items()])
    return True


def importar_demo(c) -> int:
    d = json.loads((DATOS / "page_data.json").read_text(encoding="utf-8"))
    guias = json.loads((DATOS / "guides.json").read_text(encoding="utf-8"))
    n = 0
    with c:
        for mod in d["mods"]:
            for i, dk in enumerate(mod["decks"], 1):
                dk = dict(dk); dk.setdefault("gd", guias.get(dk["t"]))
                n += _insertar(c, f"demo-{FORMATO[mod['id']]}-{i:02d}", FORMATO[mod["id"]], dk, "demo")
    return n


def cartas_de(c, mazo_id) -> dict:
    return {r["nombre"]: r["copias"] for r in c.execute("SELECT nombre,copias FROM mazo_carta WHERE mazo_id=?", (mazo_id,))}


def frase_bracket(reg: dict) -> str:
    """Se genera a partir de br/flags; nunca queda escrita a mano."""
    if "verificado_en" not in reg:
        return "Bracket 2 · Game Changers sin verificar" if reg.get("br", 2) == 2 else f"Bracket {reg['br']} · sin verificar"
    f = reg.get("flags", {}); dia = reg["verificado_en"][:10]
    if reg["br"] == 2:
        return f"Bracket 2 verificado el {dia}"
    motivos = [f"{k}: {', '.join(v)}" for k, t in (("Game Changers", "gc"), ("turnos extra", "xt"), ("destrucción de tierras", "mld")) if (v := f.get(t)) and (t != "xt" or len(v) > 1)]
    return f"Bracket {reg['br']} verificado el {dia} · " + "; ".join(motivos)


IMPORTADOS = ("demo",)


def borrar(c, id_, ip=None, confirmar=False, acepto_importado=False):
    """Reglas de 2 del plan. Devuelve (codigo, cuerpo): 200 borra; 404/409/400 no tocan nada. Una sola transacción."""
    f = c.execute("SELECT id,origen,titulo,construido,favorito FROM mazo WHERE id=?", (id_,)).fetchone()
    if not f: return 404, {"error": "no existe ese mazo"}
    if f["construido"]: return 409, {"error": "desmárcalo como construido antes de borrarlo"}
    if not confirmar: return 400, {"error": "falta confirmar"}
    if f["origen"] in IMPORTADOS and not acepto_importado:
        return 409, {"error": "es un mazo importado de la semilla", "aviso": "mazo importado de la semilla: para recuperarlo hay que reimportarla (Recuperar mazos importados)"}
    with c:
        if f["origen"] in IMPORTADOS:
            c.execute("INSERT OR REPLACE INTO mazo_borrado VALUES (?,?,?,?)", (id_, f["origen"], f["titulo"], db.ahora()))
        c.execute("DELETE FROM mazo WHERE id=?", (id_,))  # cascada: mazo_carta y tachada
        db.auditar(c, ip, "mazo_borrado", f"{id_} ({f['origen']}) {f['titulo']}; favorito={f['favorito']}")
    return 200, {"ok": True}


def restaurar_semilla(c, ip=None) -> int:
    """Vacía las lápidas y vuelve a importar la semilla: vuelven limpios (sin favorito ni tachadas)."""
    with c:
        c.execute("DELETE FROM mazo_borrado")
    n = importar_demo(c)
    with c: db.auditar(c, ip, "semilla_restaurada", f"{n} mazos")
    return n
