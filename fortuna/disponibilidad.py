"""Disponibilidad de mazos. Función pura: sin BD ni red. Las básicas no cuentan nunca (las de Magic por defecto; cada juego pasa las suyas)."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field

BAS = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}
MAX_CASI = 3  # cartas DISTINTAS que faltan para seguir en "casi"


@dataclass
class Mazo:
    id: str
    cartas: dict          # nombre -> copias (incluye el comandante)
    construido: bool = False


@dataclass
class Estado:
    estado: str           # construible | casi | bloqueado | ok | inconsistente
    falta: list = field(default_factory=list)    # no construidos: {nombre, necesito, libres, tengo, en_uso}
    detalle: list = field(default_factory=list)  # construidos inconsistentes: {nombre, tengo, en_uso_total, usuarios}


@dataclass
class Resultado:
    libre: dict
    usado: Counter
    usuarios: dict        # nombre -> [(mazo_id, copias)]
    estados: dict         # mazo_id -> Estado


def calcular(own: Counter, mazos: list, basicas=BAS) -> Resultado:
    usado, usuarios = Counter(), defaultdict(list)
    for m in mazos:
        if m.construido:
            for n, q in m.cartas.items():
                if n in basicas: continue
                usado[n] += q; usuarios[n].append((m.id, q))
    libre = {n: own.get(n, 0) - usado[n] for n in set(own) | set(usado) if n not in basicas}  # puede ser < 0
    estados = {}
    for m in mazos:
        if m.construido:
            sobre = [dict(nombre=n, tengo=own.get(n, 0), en_uso_total=usado[n], usuarios=list(usuarios[n]))
                     for n in m.cartas if n not in basicas and own.get(n, 0) < usado[n]]
            estados[m.id] = Estado("inconsistente" if sobre else "ok", detalle=sobre)
        else:
            falta = [dict(nombre=n, necesito=q, libres=max(0, libre.get(n, 0)), tengo=own.get(n, 0), en_uso=list(usuarios[n]))
                     for n, q in m.cartas.items() if n not in basicas and libre.get(n, 0) < q]
            estados[m.id] = Estado("construible" if not falta else "casi" if len(falta) <= MAX_CASI else "bloqueado", falta=falta)
    return Resultado(libre, usado, dict(usuarios), estados)


def disputadas(res: Resultado, mazo: Mazo, own=None, basicas=BAS) -> list:
    """Cartas de un mazo aún no construido que chocarían al marcarlo (para el 409)."""
    return [dict(nombre=n, necesito=q, libres=max(0, res.libre.get(n, 0)), en_uso=list(res.usuarios.get(n, [])),
                 tengo=(own or {}).get(n, 0))
            for n, q in mazo.cartas.items() if n not in basicas and res.libre.get(n, 0) < q]


def ficha(nombre: str, own: Counter, res: Resultado, impresiones: dict, basicas=BAS) -> dict:
    """impresiones: {'FIN': 2, 'FCA': 1} (copias por set de ese nombre)."""
    if nombre in basicas:
        return dict(nombre=nombre, basica=True, tengo=own.get(nombre, 0), impresiones=impresiones, en_uso=[], libres=None)
    return dict(nombre=nombre, basica=False, tengo=own.get(nombre, 0), impresiones=impresiones,
                en_uso=list(res.usuarios.get(nombre, [])), libres=max(0, res.libre.get(nombre, own.get(nombre, 0))))
