import json, sys, time
from pathlib import Path
import pytest
from fortuna import db, inventario as inv, mazos as mz, trabajos as tr
from tests.test_inventario import junto

FAKE = str(Path(__file__).parent / "fake_motor.py")


@pytest.fixture
def ctx(tmp_path):
    ruta = tmp_path / "f.db"; c = db.conectar(ruta); mz.importar_demo(c); inv.aplicar_csv(c, inv.parse_csv(junto()))
    reg = json.loads(c.execute("SELECT registro FROM mazo WHERE id='demo-mod-01'").fetchone()[0]); reg["t"] = "Sugerido"
    (tmp_path / "mazo.json").write_text(json.dumps(reg))
    llamadas = []
    def cmd(modo):
        def f(formato, entrada, salida):
            llamadas.append([formato, str(entrada)])
            return [sys.executable, "-B", FAKE, "--modo", modo, "--mazo", str(tmp_path / "mazo.json"),
                    "--formato", formato, "--entrada", str(entrada), "--salida", str(salida)]
        return f
    def gestor(modo="ok", max_seg=60): return tr.Gestor(ruta, tmp_path / "trabajos", cmd(modo), max_seg)
    return c, gestor, llamadas, tmp_path


def estado(c, id_): return dict(c.execute("SELECT * FROM trabajo WHERE id=?", (id_,)).fetchone())


def test_lista_de_argumentos_sin_shell_y_progreso(ctx, monkeypatch):
    import subprocess
    c, gestor, llamadas, _ = ctx
    vistos = []; real = subprocess.Popen
    def espia(*a, **k): vistos.append((a, k)); return real(*a, **k)
    monkeypatch.setattr(subprocess, "Popen", espia)
    g = gestor(); t, cache = g.lanzar(c, "mod"); g.esperar(t["id"])
    assert not cache and isinstance(vistos[0][0][0], list) and not vistos[0][1].get("shell")
    assert vistos[0][1]["env"]["PATH"] == "/usr/bin:/bin"
    e = estado(c, t["id"])
    assert e["estado"] == "hecho" and (e["hecho"], e["total"]) == (3, 3) and e["rss_max_kb"] == 1234
    m = c.execute("SELECT * FROM mazo WHERE trabajo_id=?", (t["id"],)).fetchone()
    assert m["origen"] == "generado" and m["guardado"] == 0 and m["id"] == f"gen-{t['id']}-1"


def test_segundo_trabajo_409_y_cancelar(ctx):
    c, gestor, *_ = ctx
    g = gestor("lento"); t, _ = g.lanzar(c, "mod")
    with pytest.raises(tr.TrabajoEnCurso) as e:
        g.lanzar(c, "com")
    assert e.value.trabajo["id"] == t["id"]
    assert g.cancelar(t["id"]); g.esperar(t["id"], 10)
    assert estado(c, t["id"])["estado"] == "cancelado"
    g2 = gestor(); t2, _ = g2.lanzar(c, "com"); g2.esperar(t2["id"])  # libre otra vez
    assert estado(c, t2["id"])["estado"] == "hecho"


def test_cache_por_huella_sin_lanzar_proceso(ctx):
    c, gestor, llamadas, _ = ctx
    g = gestor(); t, _ = g.lanzar(c, "mod"); g.esperar(t["id"])
    t2, cache = g.lanzar(c, "mod")
    assert cache and t2["id"] == t["id"] and len(llamadas) == 1
    c.execute("UPDATE mazo SET construido=1 WHERE id='demo-mod-02'"); c.commit()  # cambia el libre -> otra huella
    t3, cache3 = g.lanzar(c, "mod"); g.esperar(t3["id"])
    assert not cache3 and t3["id"] != t["id"] and len(llamadas) == 2


def test_tiempo_maximo(ctx):
    c, gestor, *_ = ctx
    g = gestor("lento", max_seg=1); t, _ = g.lanzar(c, "mod"); g.esperar(t["id"], 15)
    e = estado(c, t["id"]); assert e["estado"] == "fallido" and e["error"] == "tiempo máximo"


def test_fallo_del_motor_y_mazo_invalido_descartado(ctx):
    c, gestor, *_ = ctx
    g = gestor("error"); t, _ = g.lanzar(c, "mod"); g.esperar(t["id"])
    e = estado(c, t["id"]); assert e["estado"] == "fallido" and "código 3" in e["error"] and "boom" in e["error"]
    g = gestor("invalido"); t, _ = g.lanzar(c, "mod"); g.esperar(t["id"])
    e = estado(c, t["id"]); assert e["estado"] == "hecho" and "descartados" in e["error"]
    assert c.execute("SELECT COUNT(*) FROM mazo WHERE trabajo_id=?", (t["id"],)).fetchone()[0] == 0


def test_recuperacion_tras_reinicio(ctx):
    c, gestor, *_ = ctx
    c.execute("INSERT INTO trabajo(formato,huella,estado) VALUES ('mod','h','corriendo')"); c.commit()
    gestor().recuperar()
    e = c.execute("SELECT estado,error FROM trabajo").fetchone()
    assert tuple(e) == ("fallido", "reinicio del contenedor")


def test_sugerencia_nueva_no_toca_guardadas(ctx):
    c, gestor, *_ = ctx
    g = gestor(); t, _ = g.lanzar(c, "mod"); g.esperar(t["id"])
    c.execute("UPDATE mazo SET guardado=1 WHERE trabajo_id=?", (t["id"],)); c.commit()
    inv.aplicar_csv(c, inv.parse_csv(junto() + "\nfin,284,1,0,x"))  # una copia más: otra huella
    t2, _ = g.lanzar(c, "mod"); g.esperar(t2["id"])
    assert c.execute("SELECT COUNT(*) FROM mazo WHERE origen='generado'").fetchone()[0] == 2  # la guardada y la nueva


def test_cancelar_mata_con_kill_si_ignora_sigterm(ctx):
    c, gestor, *_ = ctx
    g = gestor("sordo"); g.gracia = 0.5; t, _ = g.lanzar(c, "mod")
    for _i in range(100):  # espera a que el hijo haya instalado el ignorar SIGTERM
        if estado(c, t["id"])["hecho"] == 1: break
        time.sleep(0.1)
    assert g.cancelar(t["id"]); g.esperar(t["id"], 10)
    assert estado(c, t["id"])["estado"] == "cancelado"
