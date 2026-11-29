"""Buscador de cartas para dar de alta copias: primero en la caché local (carta_scryfall) y, si hace falta y hay red, en
Scryfall. Sin red solo encuentra lo que Fortuna ya conoce y lo dice con sin_red. No importa httpx: la red es cosa de scryfall.py."""
from . import coleccion as col, db, precios as pr, scryfall as sf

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


def preparar(c, cliente, nombre, set_=None, numero=None, impresion_id=None):
    """Para abrir la vista ampliada de una carta que quizá no está en ninguna colección (buscador global): pide sus impresiones a Scryfall
    (como impresiones()), elige la pedida (impresion_id o set+número; si no, la primera con imagen), le da clave de impresión ('sf:<id>',
    como hace precios.actualizar con los deseos) y guarda su precio de esa misma respuesta. Sin red, lo que ya esté en la caché (sin
    precio nuevo). Si ya tiene precio, no pide nada. {impresion_id (None si no hay ninguna), sin_red}."""
    if impresion_id:
        r = c.execute("SELECT set_code, collector FROM impresion WHERE gathers_id=? AND juego='mtg'", (impresion_id,)).fetchone()
        if not r: raise col.ColeccionError(404, "carta desconocida")
        if c.execute("SELECT 1 FROM precio WHERE impresion_id=?", (impresion_id,)).fetchone(): return dict(impresion_id=impresion_id, sin_red=False)
        set_, numero = r
    sin_red, cartas = False, []
    try: cartas = cliente.impresiones(nombre.strip())
    except sf.ScryfallNoDisponible: sin_red = True
    if cartas: sf.guardar(c, cartas)
    if not (set_ and numero):
        x = next((x for x in cartas if x.get("img")), cartas[0] if cartas else None)
        r = (x["s"], x["n"]) if x else c.execute("SELECT set_code, collector FROM carta_scryfall WHERE json_extract(datos,'$.name')=? "
                                                 "ORDER BY json_extract(datos,'$.img') IS NULL, set_code LIMIT 1", (nombre.strip(),)).fetchone()
        if not r: return dict(impresion_id=None, sin_red=sin_red)
        set_, numero = r
    set_ = set_.lower()
    imp = impresion_id or (c.execute("SELECT gathers_id FROM impresion WHERE juego='mtg' AND set_code=? AND collector=? LIMIT 1", (set_, numero)).fetchone() or [None])[0]
    if not imp:
        s = c.execute("SELECT scryfall_id FROM carta_scryfall WHERE set_code=? AND collector=?", (set_, numero)).fetchone()
        try: imp = col.impresion_de_scryfall(c, s[0]) if s else None
        except col.ColeccionError: imp = None   # la semilla sin scryfall_id real
    x = next((x for x in cartas if x["s"] == set_ and x["n"] == numero), None)
    if imp and x and x.get("_pr"):
        with c: pr.fijar(c, imp, x["_pr"], db.ahora())
    return dict(impresion_id=imp, sin_red=sin_red)
