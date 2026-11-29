"""Servidor de desarrollo con MTGJSON, Scryfall y GatheRs SIMULADOS (con escritura). Uso: python tests/e2e/servidor_precons.py /tmp/devdb"""
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
import uvicorn
from pathlib import Path
from fortuna import mtgjson as mj
from fortuna.gathers import Gathers
from fortuna.gathers_escritura import Escritor
from fortuna.main import crear_app
from tests.gathers_falso import Falso as GFalso, MAGIC
from tests.mtgjson_falso import Falso
from tests.sf_precons import SfPrecons
from tests.test_operaciones import registrar
d = Path(sys.argv[1]); d.mkdir(exist_ok=True)
mf = Falso(); gf = GFalso(escritura=True); registrar(gf, mf)
app = crear_app(d / "f.db", gathers=Gathers("http://g.test", transport=gf.transporte()), colecciones=MAGIC, scryfall=SfPrecons(mf), dir_trabajos=d / "t",
                mtgjson=mj.Mtgjson(transport=mf.transporte()), escritor=Escritor("http://g.test", transport=gf.transporte(), dormir=lambda s: None), escritura=True)
uvicorn.run(app, host="127.0.0.1", port=8122, log_level="warning")
