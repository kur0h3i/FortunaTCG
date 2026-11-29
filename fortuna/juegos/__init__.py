"""Registro de juegos (multijuego-2 §1): cada módulo expone la misma interfaz con funciones planas. Lo común (colecciones,
copias, compras, valor, auditoría) sigue siendo un solo código que recibe `juego`; aquí solo va lo que cambia de un juego a otro.
Para mazos cada módulo da `formatos` ({clave: nombre}), `basicas` (nombres que no se poseen ni cuentan en disponibilidad) y `validar`
(en Riftbound y Pokémon, lista -> {errores, avisos}; Magic conserva la firma de generador/reglas)."""
import os
from . import mtg, pokemon, riftbound

TODOS = {m.clave: m for m in (mtg, pokemon, riftbound)}


def activos() -> dict:
    """FORTUNA_JUEGOS=mtg,riftbound (por defecto, solo Magic). Magic siempre está; un juego sin terminar (listo=False) no se activa."""
    pedidos = {x.strip().lower() for x in os.environ.get("FORTUNA_JUEGOS", "mtg").split(",")} | {"mtg"}
    return {k: m for k, m in TODOS.items() if k in pedidos and m.listo}


def imagenes(clave) -> bool:
    """FORTUNA_IMAGENES=0 apaga todas; FORTUNA_IMAGENES_<JUEGO> enciende o apaga las de un juego (Riftbound, apagadas por defecto)."""
    if os.environ.get("FORTUNA_IMAGENES", "1") == "0": return False
    return os.environ.get("FORTUNA_IMAGENES_" + clave.upper(), "1" if TODOS[clave].imagenes else "0") != "0"


def descriptor(m) -> dict:
    """Lo que la pantalla necesita de cada juego (GET /api/juegos)."""
    return dict(clave=m.clave, nombre=m.nombre, acabados=list(m.acabados), moneda=m.moneda(), imagenes=imagenes(m.clave),
                mazos=m.mazos, precons=m.precons, generador=m.generador, filtros=m.filtros, formatos=dict(m.formatos),
                reglas=getattr(m, "reglas", {}))
