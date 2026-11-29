"""Nombres y planes de los temas del generador. Puro (sin datos): la web lo lee para ofrecer «Tema» en Generar."""
TRIBES={"Soldier":["soldier"],"Hero":["hero"],"Villain":["villain"],"Wizard":["wizard"],"Guerreros y samuráis":["warrior","samurai"],"Ninja":["ninja"],"Robots y constructos":["robot","construct"],
  "Moogle":["moogle"],"Caballeros":["knight"],"Nobles":["noble"],"Horror":["horror"],"Bestias":["beast"],"Elementales":["elemental"],"Demonios":["demon"],"Aves y chocobos":["bird","chocobo"],"Plantas":["plant"],"Gatos":["cat"]}
TEMAS={
 "equip":("Equipamientos y héroes","Criaturas baratas que cargan armas y equipo para pegar más fuerte."),
 "spells":("Hechizos","Muchos hechizos baratos que disparan efectos cada vez que lanzas uno."),
 "artifacts":("Artefactos","Artefactos, vehículos y fichas de tesoro que se potencian entre sí."),
 "counters":("Contadores +1/+1","Criaturas que crecen con contadores y se vuelven imposibles de bloquear bien."),
 "landfall":("Tierras (landfall)","Cada tierra que juegas activa efectos: más daño, contadores y fichas."),
 "graveyard":("Cementerio","Llena el cementerio y vuelve a sacar valor de él."),
 "tokens":("Fichas","Genera muchas fichas y gana por anchura de mesa."),
 "sagas":("Invocaciones y sagas","Sagas de Final Fantasy que dan valor en cada turno."),
 "control":("Control","Elimina todo lo que juega el rival, roba cartas y gana con lo que queda."),
}


def nombres():
    """clave -> nombre de cada tema, tribus incluidas (las claves que entiende el generador)."""
    return {**{k: n for k, (n, _) in TEMAS.items()}, **{"tribe:" + t: t for t in TRIBES}}
