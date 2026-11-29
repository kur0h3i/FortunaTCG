"""fijar() con la semántica REAL de GatheRs (paso 1) y con las otras posibles; colección Precons en la lista efectiva."""
import itertools, json
import pytest
from fastapi.testclient import TestClient
from fortuna import db, escritura as esc, inventario as inv
from fortuna.gathers import Gathers, GathersInvalido
from fortuna.gathers_escritura import Escritor, FijarFallo
from fortuna.main import crear_app
from tests.gathers_falso import Falso, MAGIC
from tests.test_api import J, SfFalso, post

U1, U2 = "aaaaaaaa-0000-4000-8000-000000000001", "aaaaaaaa-0000-4000-8000-000000000002"
SEMANTICAS = list(itertools.product([True, False], [True, False]))      # (add suma?, delete resta?). Real = (True, True)


def montar(suma=True, resta=True):
    f = Falso(escritura=True, suma=suma, resta=resta)
    g = Gathers("http://gathers.test", transport=f.transporte()); e = Escritor("http://gathers.test", transport=f.transporte(), dormir=lambda s: None)
    e.crear_coleccion(); return f, g, e


def fila(f, u): return next(((r["quantity"], r["foilQuantity"]) for r in f.filas["col-precons"] if r["id"] == u), (0, 0))


@pytest.mark.parametrize("suma,resta", SEMANTICAS)
def test_fijar_con_cualquier_semantica(suma, resta):
    f, g, e = montar(suma, resta)
    assert e.fijar(g, U1, 1, 0) == (1, 0) == fila(f, U1)                  # fila nueva: solo add
    assert [m[1].split("/")[-1] for m in f.escrituras[1:]] == ["add"]
    assert e.fijar(g, U1, 3, 1) == (3, 1) == fila(f, U1)                  # existente: delete exacto + add
    n = len(f.escrituras); assert e.fijar(g, U1, 3, 1) == (3, 1) and len(f.escrituras) == n   # idempotente: no escribe
    assert e.fijar(g, U1, 0, 2) == (0, 2) == fila(f, U1)                  # quantity=0 + foil vale
    assert e.fijar(g, U1, 0, 0) == (0, 0) and not any(r["id"] == U1 for r in f.filas["col-precons"])   # a cero: solo delete, la fila desaparece
    assert e.fijar(g, U2, 0, 0) == (0, 0)                                  # fijar a cero algo inexistente: no hace NADA
    assert f.peligros == []                                                # jamás un delete de una fila que no existe


def test_sin_la_lectura_previa_un_delete_de_algo_inexistente_crea_la_fila_menos_uno():
    """Demuestra que el fake reproduce el peligro real, y por qué fijar lee antes."""
    f, g, e = montar()
    e._post("/api/collection/cards/col-precons/delete", dict(id=U1, quantity=1, foilQuantity=0))     # lo que NO debe hacer fijar
    assert f.peligros == [("col-precons", U1)] and fila(f, U1) == (-1, 0)
    with pytest.raises(GathersInvalido): g.filas("col-precons")          # la fila -1 hace ilegible la colección: se nota


def test_delete_recorta_a_cero_en_el_fake_real_pero_fijar_nunca_pide_de_mas():
    f, g, e = montar(); e.fijar(g, U1, 1, 0)
    e._post("/api/collection/cards/col-precons/delete", dict(id=U1, quantity=5, foilQuantity=0))
    assert fila(f, U1) == (0, 0) and f.peligros == []
    e.fijar(g, U2, 2, 1); f.escrituras.clear(); e.fijar(g, U2, 4, 0)
    assert f.escrituras[0][2] == dict(id=U2, quantity=2, foilQuantity=1) and f.escrituras[1][2] == dict(id=U2, quantity=4, foilQuantity=0)   # delete == lo que había


def test_fijar_detecta_un_resultado_distinto_al_pedido():
    f, g, e = montar()
    original = f._escribir
    def torcido(req, p):
        r = original(req, p)
        if p.endswith("/add"): f.filas["col-precons"][-1]["quantity"] += 1       # GatheRs "hace otra cosa"
        return r
    f._escribir = torcido
    with pytest.raises(FijarFallo): e.fijar(g, U1, 1, 0)


def test_un_corte_a_mitad_se_reanuda_sin_duplicar():
    f, g, e = montar()
    f.fallo_en = 1                                    # tras 1 escritura exitosa (el delete), cae la red
    e.fijar(g, U1, 2, 0)
    f.fallo_en = None
    e.fijar(g, U1, 5, 1)
    f.fallo_en = 1
    with pytest.raises(Exception): e.fijar(g, U1, 7, 0)       # delete ok (fila desaparece), add cae
    assert fila(f, U1) == (0, 0)
    f.fallo_en = None; assert e.fijar(g, U1, 7, 0) == (7, 0)  # reanudar = repetir: mismo destino, sin duplicar


def test_la_pausa_entre_peticiones_se_aplica():
    dormidas = []; f = Falso(escritura=True)
    e = Escritor("http://gathers.test", transport=f.transporte(), dormir=dormidas.append); e.crear_coleccion()
    g = Gathers("http://gathers.test", transport=f.transporte()); e.fijar(g, U1, 1, 0); e.fijar(g, U1, 2, 0)
    assert dormidas == [0.05] * 4


# ---- colección Precons en la lista efectiva ----

@pytest.fixture
def cl(tmp_path):
    f = Falso(escritura=True); g = Gathers("http://gathers.test", transport=f.transporte())
    e = Escritor("http://gathers.test", transport=f.transporte(), dormir=lambda s: None)
    app = crear_app(tmp_path / "f.db", gathers=g, colecciones=MAGIC, scryfall=SfFalso(), dir_trabajos=tmp_path / "t", escritor=e, escritura=True)
    with TestClient(app, base_url="http://testserver") as c:
        c.f, c.g, c.e, c.tmp = f, g, e, tmp_path; yield c


def test_precons_entra_en_la_sincronizacion_y_su_copia_cuenta(cl):
    cl.f.cartas[U1] = dict(id=U1, name="Carta Precon", setCode="PRC", collectorNumber="7", cardIdentifiers=dict(scryfallId=None))
    assert cl.get("/api/precons/escritura").json() == dict(activa=True, destino="gathers", precons_id=None, motivo=None)
    assert cl.get("/api/estado").json()["colecciones"] == 4
    cl.e.crear_coleccion(); cl.e.fijar(cl.g, U1, 2, 1)
    assert cl.get("/api/precons/escritura").json()["precons_id"] == "col-precons"       # la encuentra por nombre y la guarda
    assert cl.get("/api/estado").json()["colecciones"] == 5
    r = post(cl, "/api/sincronizar"); assert r.status_code == 200 and r.json()["copias"] == 794 + 3
    assert inv.own(db.conectar(cl.tmp / "f.db"))["Carta Precon"] == 3
    assert set(cl.f.metodos) - {"POST"} == {"GET"} and all(m[1].startswith("/api/collection/") for m in cl.f.escrituras)


def test_precons_borrada_en_gathers_se_olvida_y_no_rompe_la_sincronizacion(cl):
    cl.e.crear_coleccion(); cl.get("/api/precons/escritura")
    cl.f.lista[:] = [x for x in cl.f.lista if x["id"] != "col-precons"]
    r = post(cl, "/api/sincronizar"); assert r.status_code == 200 and r.json()["copias"] == 794
    assert esc.precons_id(db.conectar(cl.tmp / "f.db")) is None


def test_interruptor_apagado_por_defecto(tmp_path, monkeypatch):
    monkeypatch.delenv("FORTUNA_GATHERS_ESCRITURA", raising=False); assert not esc.activa()
    monkeypatch.setenv("FORTUNA_GATHERS_ESCRITURA", "1"); assert esc.activa()
    monkeypatch.setenv("FORTUNA_GATHERS_ESCRITURA", "true"); assert not esc.activa()     # solo "1" enciende
    monkeypatch.delenv("FORTUNA_GATHERS_ESCRITURA")
    with TestClient(crear_app(tmp_path / "f.db", scryfall=SfFalso(), dir_trabajos=tmp_path / "t")) as c:
        r = c.get("/api/precons/escritura").json(); assert r["activa"] is False and "apagada" in r["motivo"] and c.app.state.escritor is None


def test_localizar_no_recrea_ni_toma_otra_coleccion(tmp_path):
    c = db.conectar(tmp_path / "f.db"); f = Falso(escritura=True); g = Gathers("http://gathers.test", transport=f.transporte())
    assert esc.localizar(c, g) is None                          # no existe: no se crea sola
    f.lista.append(dict(id="x1", name="Precons extra")); assert esc.localizar(c, g) is None   # solo el nombre exacto
    esc.guardar_id(c, "x1"); assert esc.localizar(c, g) is None and esc.precons_id(c) is None   # un id guardado que ya no se llama Precons se olvida
    esc.guardar_id(c, "col-bro"); assert esc.localizar(c, g) is None                           # y nunca se escribe en una colección de Magic
    f.lista.append(dict(id="x2", name="Precons")); assert esc.localizar(c, g) == "x2" == esc.precons_id(c)
    assert esc.efectivas(c, ["a", "b"]) == ["a", "b", "x2"] and esc.efectivas(c, ["x2"]) == ["x2"]


def test_localizar_con_colecciones_solo_id(tmp_path):
    c = db.conectar(tmp_path / "f.db"); f = Falso(escritura=True); g = Gathers("http://gathers.test", transport=f.transporte())
    f.lista.append(dict(id="Precons"))                          # GatheRs real: solo `id`, que es el nombre
    assert esc.localizar(c, g) == "Precons" and esc.precons_id(c) == "Precons"
    assert esc.localizar(c, g) == "Precons"                     # la segunda vez la reconoce, no la recrea
