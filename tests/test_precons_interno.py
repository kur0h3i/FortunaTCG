"""Precons sin GatheRs (escritura apagada): la colección propia «Precons» de Fortuna con confirmar, reanudar y deshacer sin red,
etched en su lote, own() que sube y baja, efectivas() sin el id interno y 409 si se deshace con el otro destino."""
import pytest
from fortuna import coleccion as col, inventario as inv, precons_interno as pi
from fortuna.gathers_escritura import FijarFallo
from tests.test_api import post
from tests.test_operaciones import bd, conf, esperado, montar, prev


@pytest.fixture
def cl(tmp_path):
    c = montar(tmp_path, escritura=False); yield c; c.__exit__(None, None, None)


def lotes(cl):
    c = bd(cl)
    return {(r[0], r[1]): r[2] for r in c.execute("SELECT p.impresion_id, p.acabado, p.cantidad FROM copia p JOIN coleccion k ON k.id=p.coleccion_id "
                                                  "WHERE k.nombre='Precons' AND k.origen='propia'")}


def test_confirmar_y_deshacer_sin_red(cl):
    e = cl.get("/api/precons/escritura").json()
    assert (e["activa"], e["destino"], e["precons_id"]) == (False, "interno", None) and "Fortuna" in e["motivo"]
    p = prev(cl).json()
    assert p["destino"] == "interno" and p["creara_coleccion"] and "Se creará la colección «Precons» en Fortuna." in p["avisos"]
    r = conf(cl, p["token"]); assert r.status_code == 200, r.text
    d = r.json(); assert d["operacion"]["estado"] == "hecha" and d["mazo"]["id"] == "precon-BuckleUp_NEC" and d["aviso"] is None
    esp = esperado(cl)
    assert {u: (lotes(cl).get((u, "normal"), 0), lotes(cl).get((u, "foil"), 0)) for u in esp} == esp
    assert sum(inv.own(bd(cl)).values()) == 100 and cl.gf.escrituras == []           # entra al momento, sin sincronizar ni red
    assert cl.get("/api/estado").json()["colecciones"] == 4                          # efectivas() no lleva el id interno
    assert cl.get("/api/precons/escritura").json()["precons_id"]                     # ahora la encuentra por nombre
    k = next(x for x in col.listar(bd(cl))["colecciones"] if x["nombre"] == "Precons"); assert k["editable"] and k["copias"] == 100
    u = d["operacion"]["id"]
    r = post(cl, f"/api/precons/operaciones/{u}/deshacer"); assert r.status_code == 200, r.text
    assert r.json()["operacion"]["estado"] == "deshecha" and lotes(cl) == {} and sum(inv.own(bd(cl)).values()) == 0
    p2 = prev(cl, otra_copia=True).json(); assert not p2["creara_coleccion"]           # la colección se queda (vacía) y se reutiliza


def test_etched_va_a_su_lote(cl):
    p = prev(cl, "GraveDanger_SCD").json()
    assert not any("etched" in a for a in p["avisos"])                               # el aviso de GatheRs no aplica aquí
    conf(cl, p["token"])
    grabada = next(x["uuid"] for x in p["lineas"] if x["nombre"] == "Grabada Z")
    assert lotes(cl)[(grabada, "etched")] == 1 and (grabada, "foil") not in lotes(cl)
    assert inv.own(bd(cl))["Grabada Z"] == 1


def test_parcial_y_reanudar(cl, monkeypatch):
    p = prev(cl).json(); real = pi.EscritorInterno.fijar; n = {"i": 0}
    def corta(self, *a, **kw):
        n["i"] += 1
        if n["i"] == 5: raise FijarFallo("corte simulado")
        return real(self, *a, **kw)
    monkeypatch.setattr(pi.EscritorInterno, "fijar", corta)
    r = conf(cl, p["token"]); assert r.status_code == 502 and r.json()["operacion"]["estado"] == "parcial"
    assert len(lotes(cl)) == 4
    monkeypatch.setattr(pi.EscritorInterno, "fijar", real)
    r = post(cl, f"/api/precons/operaciones/{p['id']}/reanudar"); assert r.status_code == 200, r.text
    assert r.json()["operacion"]["estado"] == "hecha" and sum(inv.own(bd(cl)).values()) == 100


def test_editada_a_mano_no_se_deshace_a_ciegas(cl):
    p = prev(cl).json(); conf(cl, p["token"])
    c = bd(cl); k = int(cl.get("/api/precons/escritura").json()["precons_id"]); sol = next(x["uuid"] for x in p["lineas"] if x["nombre"] == "Sol Ring")
    col.poner(c, k, sol, 2, estado="NM")
    r = post(cl, f"/api/precons/operaciones/{p['id']}/deshacer"); assert r.status_code == 409 and "Sol Ring" in r.json()["error"]
    assert sum(inv.own(bd(cl)).values()) == 102


def test_no_se_deshace_con_el_otro_destino(tmp_path):
    cl = montar(tmp_path)                                                             # escritura en GatheRs encendida
    try:
        p = prev(cl).json(); assert p["destino"] == "gathers"; conf(cl, p["token"])
        cl.app.state.escritura = False                                                # se apaga: ahora el destino es Fortuna
        r = post(cl, f"/api/precons/operaciones/{p['id']}/deshacer"); assert r.status_code == 409 and "GatheRs" in r.json()["error"]
        assert cl.get(f"/api/precons/operaciones/{p['id']}").json()["estado"] == "hecha"
        p2 = prev(cl, otra_copia=True).json(); cl.app.state.escritura = True          # vista previa interna, confirmar con GatheRs
        r = conf(cl, p2["token"]); assert r.status_code == 409 and r.json()["error"].startswith("esta operación se escribió en la colección Precons de Fortuna")
        assert lotes(cl) == {}
    finally: cl.__exit__(None, None, None)


def test_solo_mazo_sigue_igual(cl):
    s = post(cl, "/api/precons/BuckleUp_NEC/vista-previa", {"modo": "solo_mazo", "formato": "com"}); assert s.status_code == 200 and s.json()["token"] is None
    assert post(cl, "/api/precons/BuckleUp_NEC/crear", {"formato": "com"}).status_code == 201 and lotes(cl) == {}
