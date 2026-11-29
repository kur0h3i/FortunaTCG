"""Órdenes de servidor:  python -m fortuna.cli <orden>. Todas salvo huella necesitan red real (Scryfall)."""
import json, os, sys
from . import db, scryfall as sf
from .mazos import GENERADOR, BAS  # noqa: F401  (pone generador/ en sys.path)
from bracket import bracket


def enriquecer(forzar: bool) -> int:
    c = db.conectar(); r = sf.enriquecer(c, sf.Scryfall(), forzar=forzar)
    print(json.dumps(r, ensure_ascii=False)); return 1 if r["aviso"] else 0


def dorado() -> int:
    """Pide las 497 cartas de cards_full.json a Scryfall y compara campo a campo (salvo er, usd, lg, que cambian)."""
    cartas = json.loads((db.DATOS / "cards_full.json").read_text(encoding="utf-8"))
    nuevas, nf = sf.Scryfall().coleccion([{"set": x["s"], "collector_number": x["n"]} for x in cartas])
    por = {(x["s"], x["n"]): x for x in nuevas}; dif = []
    for x in cartas:
        y = por.get((x["s"], x["n"]))
        if not y: dif.append((x["name"], "no devuelta")); continue
        dif += [(x["name"], k, x[k], y[k]) for k in x if k not in ("er", "usd", "lg") and x[k] != y[k]]
    print(f"{len(cartas)} cartas, {len(nf)} no encontradas, {len(dif)} diferencias")
    for d in dif[:40]: print(d)
    return 1 if dif or nf else 0


def verificar(c) -> list:
    """Sin red: reevalúa los 20 mazos con los datos que haya en caché (gc, legalidad) y la propiedad. Escribe br, flags,
    verificado_en en el registro de cada mazo demo. Devuelve un informe por mazo."""
    from . import inventario, mazos as mz
    from .mazos import validar_mazo
    own = inventario.own(c)
    info = {r[0]: json.loads(r[1]) for r in c.execute("SELECT json_extract(datos,'$.name'), datos FROM carta_scryfall")}
    sin_gc = [n for n, x in info.items() if x.get("gc") is None]
    informe = []
    with c:
        for m in c.execute("SELECT id,formato,registro FROM mazo WHERE origen='demo' ORDER BY id").fetchall():
            reg = json.loads(m["registro"]); label = {"mod": "Modern", "com": "Commander"}[m["formato"]]
            probs, _ = validar_mazo(m["id"], label, reg["txt"], info, own)
            faltan = sorted(n for n in mz.cartas_de(c, m["id"]) if n not in BAS and (n not in info or info[n].get("gc") is None))
            fila = dict(id=m["id"], titulo=reg["t"], problemas=probs, faltan=len(faltan), faltan_cartas=faltan[:10])
            if m["formato"] == "com":
                reg["br"], reg["flags"] = bracket([info[n] for n in mz.cartas_de(c, m["id"]) if n in info])
                fila.update(br=reg["br"], flags=reg["flags"])
            if faltan: reg.pop("verificado_en", None)  # sin gc conocido de todas las cartas no hay verificación
            else: reg["verificado_en"] = db.ahora()
            c.execute("UPDATE mazo SET registro=? WHERE id=?", (json.dumps(reg, ensure_ascii=False), m["id"]))
            informe.append(fila)
    return informe, len(sin_gc)


def verificar_mazos() -> int:
    """Refresca de Scryfall (red real), reevalúa y escribe el informe por consola."""
    c = db.conectar(); e = sf.enriquecer(c, sf.Scryfall(), forzar=True)
    if e["aviso"]:
        print("ERROR:", e["aviso"], "- no se verifica con datos viejos"); return 1
    informe, sin_gc = verificar(c)
    if sin_gc: print(f"AVISO: {sin_gc} cartas sin campo gc")
    for f in informe:
        if f["faltan"]: print(f'   SIN VERIFICAR {f["id"]}: faltan {f["faltan"]} cartas con gc conocido: {", ".join(f["faltan_cartas"])}')
        print(f'{f["id"]}  {f["titulo"]}', *( [f'Bracket {f["br"]}', "GC=" + ",".join(f["flags"]["gc"] or ["ninguno"]), "buscadores=" + str(len(f["flags"]["tut"]))] if "br" in f else []))
        for p in f["problemas"]: print("   PROBLEMA", p)
    return 1 if sin_gc or any(f["problemas"] or f["faltan"] or f.get("br") == 3 for f in informe) else 0


def _ampliada(q) -> dict:
    """Para comprobar el corte con GatheRs: copias por colección y acabado, deseos y compras (número y suma por moneda). Solo v3 y
    solo Magic: lo de otros juegos (Riftbound…) no cambia la huella."""
    return dict(lotes=q("SELECT p.coleccion_id, p.acabado, SUM(p.cantidad) FROM copia p JOIN coleccion k ON k.id=p.coleccion_id WHERE k.juego='mtg' GROUP BY 1, 2 ORDER BY 1, 2"),
                deseos=q("SELECT COUNT(*), COALESCE(SUM(cantidad),0) FROM deseo WHERE juego='mtg'")[0],
                compras=q("SELECT p.moneda, COUNT(*), SUM(p.cantidad*p.precio_unidad) FROM compra p JOIN impresion i ON i.gathers_id=p.impresion_id "
                          "WHERE i.juego='mtg' GROUP BY 1 ORDER BY 1"))


def huella(ruta, ampliada=False) -> dict:
    """Foto de lo que importa al usuario (colección, estados y marcas de mazos), para comparar antes y después de migrar. Solo lectura (mode=ro): no migra ni
    escribe, así que vale igual en una BD v2 que en una v3 (las dos tienen la vista poseidas y fila_coleccion)."""
    import sqlite3
    from collections import Counter
    from . import inventario, vistas
    c = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True, timeout=10); c.row_factory = sqlite3.Row
    try:
        c.execute("BEGIN")  # una sola foto consistente
        _, _, res, filas, _ = vistas.conjunto(c)
        q = lambda sql: [list(r) for r in c.execute(sql)]
        return dict(
            own=dict(sorted(inventario.own(c).items())),
            estados={f["id"]: res.estados[f["id"]].estado for f in filas},
            construidos=[f["id"] for f in filas if f["construido"]],
            favoritos=[f["id"] for f in filas if f["favorito"]],
            tachadas=q("SELECT mazo_id,nombre FROM tachada ORDER BY 1,2"),
            lapidas=[r[0] for r in q("SELECT id FROM mazo_borrado ORDER BY 1")],
            escrituras=dict(Counter(r[0] for r in q("SELECT estado FROM escritura ORDER BY 1"))),
            copias=dict(q("SELECT coleccion_id, SUM(cantidad+foil) FROM fila_coleccion GROUP BY 1 HAVING SUM(cantidad+foil)>0 ORDER BY 1")),
            **(_ampliada(q) if ampliada else {}))
    finally:
        c.close()


def pasar_a_propia(args, ruta=None) -> int:
    """Pasa las colecciones de GatheRs a propias (ver fortuna/pasar.py). Imprime el informe en JSON; 1 si se aborta."""
    import argparse
    from . import db, pasar
    a = argparse.ArgumentParser(prog="pasar-a-propia")
    g = a.add_mutually_exclusive_group(); g.add_argument("--simular", action="store_true"); g.add_argument("--revertir", action="store_true")
    a.add_argument("--juego", default="mtg", choices=("mtg", "riftbound", "pokemon")); a.add_argument("--moneda", default="EUR", type=str.upper); a.add_argument("--gathers-db")
    a.add_argument("--csv", help="riftbound: el CSV exportado de esa colección en GatheRs; pokemon: CSV propio (ext_id,cantidad[,acabado,estado,idioma])")
    a.add_argument("--coleccion", help="nombre de la colección nueva (por defecto Riftbound o Pokémon)")
    o = a.parse_args(args)
    if o.gathers_db and not os.path.isfile(o.gathers_db): print(f"no existe {o.gathers_db}", file=sys.stderr); return 1
    if o.juego != "mtg": return _pasar_juego(o, ruta)
    c = db.conectar(ruta)   # None: FORTUNA_DB o data/fortuna.db, como el servidor
    try:
        r = pasar.revertir(c) if o.revertir else pasar.pasar(c, o.juego, o.moneda, o.gathers_db, o.simular)
    except pasar.PasarError as e:
        print(f"abortado: {e}", file=sys.stderr); return 1
    finally: c.close()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if not o.revertir and not o.simular:
        print("Hecho. Quita GATHERS_URL, FORTUNA_COLECCIONES y FORTUNA_GATHERS_ESCRITURA del .env y reinicia.", file=sys.stderr)
    return 0


def _pasar_juego(o, ruta=None) -> int:
    """Riftbound: la colección de GatheRs (su CSV) a una propia (juegos/riftbound.pasar). Pokémon: un CSV propio con ext_id de TCGdex
    (juegos/pokemon.pasar; pide a TCGdex las cartas que no tenga guardadas)."""
    from . import pasar
    from .juegos import TODOS
    m = TODOS[o.juego]
    if not o.revertir and not (o.csv and os.path.isfile(o.csv)): print(f"falta --csv con el CSV de la colección de {m.nombre}", file=sys.stderr); return 1
    c = db.conectar(ruta)
    try:
        r = m.revertir(c) if o.revertir else m.pasar(c, open(o.csv, encoding="utf-8").read(), o.coleccion or m.NOMBRE_PASAR, o.simular)
    except (pasar.PasarError, UnicodeDecodeError) as e:
        print(f"abortado: {e}", file=sys.stderr); return 1
    finally: c.close()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if not o.revertir and not o.simular: print(f"Hecho. Para verla, FORTUNA_JUEGOS=mtg,{o.juego} en el .env y reinicia.", file=sys.stderr)
    return 0


def riftbound_catalogo() -> int:
    """Descarga (red real) el catálogo de Riftbound de Riftcodex, aunque tenga menos de 7 días."""
    from .juegos import riftbound as rb
    c = db.conectar()
    try: r = rb.catalogo(c, rb.Cliente(), forzar=True)
    except rb.NoDisponible as e: print("ERROR:", e, file=sys.stderr); return 1
    finally: c.close()
    print(json.dumps(r, ensure_ascii=False)); return 0


if __name__ == "__main__":
    o = sys.argv[1] if len(sys.argv) > 1 else ""
    if o == "enriquecer": sys.exit(enriquecer("--forzar" in sys.argv))
    if o == "dorado": sys.exit(dorado())
    if o == "verificar-mazos": sys.exit(verificar_mazos())
    r = [x for x in sys.argv[2:] if x != "--ampliada"]
    if o == "huella" and len(r) == 1:
        print(json.dumps(huella(r[0], "--ampliada" in sys.argv), ensure_ascii=False, sort_keys=True, indent=1)); sys.exit(0)
    if o == "pasar-a-propia": sys.exit(pasar_a_propia(sys.argv[2:]))
    if o == "riftbound-catalogo": sys.exit(riftbound_catalogo())
    print("uso: python -m fortuna.cli enriquecer [--forzar] | dorado | verificar-mazos | huella RUTA [--ampliada] | riftbound-catalogo\n"
          "       | pasar-a-propia [--simular | --revertir] [--juego mtg] [--moneda EUR|USD] [--gathers-db COPIA_DE_storage.db]\n"
          "       | pasar-a-propia --juego riftbound [--simular | --revertir] --csv CSV_DE_GATHERS [--coleccion Riftbound]\n"
          "       | pasar-a-propia --juego pokemon [--simular | --revertir] --csv CSV_ext_id_cantidad [--coleccion Pokémon]"); sys.exit(2)
