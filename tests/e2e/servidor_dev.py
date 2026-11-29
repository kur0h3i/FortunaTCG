import sys, os
sys.dont_write_bytecode = True
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
import uvicorn
from pathlib import Path
from fortuna.main import crear_app
from fortuna.gathers import Gathers
from tests.gathers_falso import Falso, MAGIC
from fortuna.scryfall import ScryfallNoDisponible
class Sf:   # sin red: la búsqueda tira de las cartas que ya conoce Fortuna
    def coleccion(self, ids): return [], []
    def autocompletar(self, q): raise ScryfallNoDisponible("sin red (e2e)")
    def impresiones(self, nombre):   # solo Lightning Bolt (buscador: una carta que no tienes abre la vista ampliada con su precio)
        if nombre != RAYO["name"]: raise ScryfallNoDisponible("sin red (e2e)")
        from fortuna.scryfall import convertir
        return [dict(convertir(RAYO), _sid=RAYO["id"])]
RAYO = dict(object="card", id="d5d5f6a2-0000-4000-8000-00000000b017", name="Lightning Bolt", set="m10", collector_number="146", type_line="Instant",
            mana_cost="{R}", cmc=1, rarity="common", oracle_text="Lightning Bolt deals 3 damage to any target.", color_identity=["R"], colors=["R"],
            prices={"eur": "1.20", "usd": "1.45", "eur_foil": "6.50"})
d = Path(sys.argv[1]); d.mkdir(exist_ok=True)
if "riftbound" in os.environ.get("FORTUNA_JUEGOS", ""):   # catálogo de juguete de Riftbound (sin red): el de los tests
    from fortuna import db
    from tests.test_riftbound_mazos import meter, TODAS, PRECON
    from fortuna.juegos import riftbound_mazos as rbm
    rbm.cargar = lambda ruta=None: [PRECON]   # los precons reales no casan con el catálogo de juguete
    c = db.conectar(d / "f.db")
    if not c.execute("SELECT 1 FROM impresion WHERE juego='riftbound' LIMIT 1").fetchone(): meter(c, TODAS)
    c.close()
falso = Falso()
from tests.test_nombres import TcgFalso, gz   # buscador: «Descargar nombres» sin red (AtomicCards y TCGdex de juguete); se empieza sin ellos
app = crear_app(d / "f.db", gathers=Gathers("http://g.test", transport=falso.transporte()), colecciones=MAGIC, scryfall=Sf(), dir_trabajos=d / "t",
                clientes={"pokemon": TcgFalso()})
for j in ("mtg", "pokemon"): (d / f"nombres_{j}.json").unlink(missing_ok=True)
ATOMIC = {"data": {n: [{"type": t, "foreignData": [{"language": l, "name": x} for l, x in zip(("Spanish", "German", "French", "Japanese"), fs)]}] for n, t, fs in (
    ("Phoenix Down", "Artifact", ("Cola de fénix", "Phönixfeder", "Queue de phénix", "フェニックスの尾")),
    ("Giant Growth", "Instant", ("Crecimiento gigante", "Riesenwuchs", "Croissance gigantesque", "巨大化")),
    ("Lightning Bolt", "Instant", ("Rayo", "Blitzschlag", "Foudre", "稲妻")))}}
import httpx
app.state.transporte_nombres = httpx.MockTransport(lambda r: httpx.Response(200, stream=httpx.ByteStream(gz(ATOMIC))))
from tests import meta_falso   # «Actualizar meta» sin red: GitHub de juguete (demo-mod-01 es la lista de un arquetipo Tier 1); se empieza sin meta
(d / "meta_mod.json").unlink(missing_ok=True)
app.state.transporte_meta, app.state.meta_git = meta_falso.transporte(*meta_falso.meta_e2e()), False
uvicorn.run(app, host="127.0.0.1", port=8121, log_level="warning")
