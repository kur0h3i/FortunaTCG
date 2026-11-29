"""Magic: envuelve lo que ya existe (scryfall.py, buscador.py, precios.py) sin mover código, así que su suite no cambia."""
from .. import buscador as bs, coleccion as col, consistencia as cs, disponibilidad as disp, precios as pr, scryfall as sf

clave, nombre, listo = "mtg", "Magic", True
acabados = col.ACABADOS["mtg"]
img_hosts, imagenes = (sf.IMG.rstrip("/"),), True
mazos = precons = generador = filtros = True
fuente = pr.FUENTE
# los que se eligen (en este orden) y los que guarda la columna mazo.formato (mazos.FORMATOS_MAZO): el resto se guarda como «otro» con
# registro['formato_real'] (un precon, en registro['precon']['fmt']), sin tocar el esquema
ORDEN = ("std", "pio", "his", "tim", "mod", "leg", "vin", "pau", "bra", "com", "oat")
formatos = {**{k: cs.FORMATOS[k][0] for k in ORDEN}, "otro": "Otro"}
columnas = ("mod", "com", "otro")
reglas = {k: [cs.FORMATOS[k][1], cs.FORMATOS[k][2], cs.FORMATOS[k][3]] for k in ORDEN}   # tamaño, exacto, copias máx. (para la pantalla)
basicas = disp.BAS


def moneda(): return pr.moneda()
def buscar(c, cliente, q): return bs.buscar(c, cliente, q)
def impresiones(c, cliente, nombre): return bs.impresiones(c, cliente, nombre)
def preparar(c, cliente, nombre, set_=None, numero=None, impresion_id=None): return bs.preparar(c, cliente, nombre, set_, numero, impresion_id)
def actualizar_precios(c, cliente, forzar=False): return pr.actualizar(c, cliente, forzar=forzar)


def validar(tag, label, txt, info, own, own_set=None):
    """Las reglas del generador (generador/reglas.validar_mazo): Magic valida texto de mazo con datos de Scryfall, por eso su firma es otra."""
    from ..mazos import validar_mazo
    return validar_mazo(tag, label, txt, info, own, own_set)
