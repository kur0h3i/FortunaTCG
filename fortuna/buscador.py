"""Buscador de cartas para dar de alta copias: primero en la caché local (carta_scryfall) y, si hace falta y hay red, en
Scryfall. Sin red solo encuentra lo que Fortuna ya conoce y lo dice con sin_red. No importa httpx: la red es cosa de scryfall.py."""
from . import coleccion as col, db, scryfall as sf

MAX_NOMBRES, MIN_LOCAL = 20, 5


def _nombres(c, q):
    """Nombres de la caché que contienen q, sin distinguir mayúsculas ni tildes; primero los que empiezan por q en alguna cara."""
    n = db.sin_tildes(q.strip())
    filas = c.execute("SELECT DISTINCT json_extract(datos,'$.name') FROM carta_scryfall "
                      "WHERE sin_tildes(json_extract(datos,'$.name')) LIKE ? ESCAPE '\\'", (col.like(q),))
    nombres = [r[0] for r in filas if r[0]]
    return sorted(nombres, key=lambda x: (not any(db.sin_tildes(cara).startswith(n) for cara in x.split(" // ")), x.casefold()))


def buscar(c, cliente, q):
    """{nombres<=20, fuente, sin_red}. Scryfall (/cards/autocomplete) solo si en local salen menos de MIN_LOCAL."""
    nombres, fuente, sin_red = _nombres(c, q)[:MAX_NOMBRES], "local", False
    if len(nombres) < MIN_LOCAL:
        try: nombres, fuente = list(dict.fromkeys(nombres + cliente.autocompletar(q.strip())))[:MAX_NOMBRES], "local+scryfall"
        except sf.ScryfallNoDisponible: sin_red = True
    return dict(nombres=nombres, fuente=fuente, sin_red=sin_red)


def impresiones(c, cliente, nombre):
    """{impresiones:[{scryfall_id,set,numero,nombre,impresion_id}], sin_red}. Lo que llega de Scryfall se guarda en la caché;
    sin red se responde con lo guardado. img: la de la caché (la API la quita si las imágenes están apagadas). Vale el nombre completo o el de una cara ("A // B")."""
    sin_red = False
    try: sf.guardar(c, cliente.impresiones(nombre.strip()))
    except sf.ScryfallNoDisponible: sin_red = True
    n = db.sin_tildes(nombre.strip()); out = []
    for sid, s, num, nom, img in c.execute("SELECT scryfall_id, set_code, collector, json_extract(datos,'$.name'), json_extract(datos,'$.img') FROM carta_scryfall "
                                      "WHERE sin_tildes(json_extract(datos,'$.name')) LIKE ? ESCAPE '\\' ORDER BY set_code, collector",
                                      (col.like(nombre),)):
        if not nom or n not in [db.sin_tildes(nom)] + [db.sin_tildes(x) for x in nom.split(" // ")]: continue
        real = sid if col.UUID.fullmatch(sid) else None   # la semilla tiene ids sintéticos 'csv:': entonces vale impresion_id
        e = c.execute("SELECT gathers_id FROM impresion WHERE scryfall_id=? UNION ALL SELECT gathers_id FROM impresion "
                      "WHERE juego='mtg' AND set_code=? AND collector=? LIMIT 1", (real, s, num)).fetchone()
        out.append(dict(scryfall_id=real, set=s.upper(), numero=num, nombre=nom, impresion_id=e[0] if e else None, img=img))
    return dict(impresiones=out, sin_red=sin_red)
