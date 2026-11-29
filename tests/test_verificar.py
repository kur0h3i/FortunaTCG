import json
from fortuna import cli, db, inventario as inv, mazos as mz
from tests.test_inventario import junto


def preparar(tmp_path):
    c = db.conectar(tmp_path / "f.db"); mz.importar_demo(c); inv.aplicar_csv(c, inv.parse_csv(junto()))
    c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.gc',json('false'),'$.tk',json('[]'))"); c.commit()
    return c


def test_verificar_sin_game_changers_deja_bracket_2(tmp_path):
    c = preparar(tmp_path)
    informe, sin_gc = cli.verificar(c)
    assert sin_gc == 0 and len(informe) == 20
    com = [f for f in informe if "br" in f]
    assert len(com) == 10 and all(f["problemas"] == [] for f in informe)
    reg = json.loads(c.execute("SELECT registro FROM mazo WHERE id='demo-com-01'").fetchone()[0])
    assert "verificado_en" in reg and mz.frase_bracket(reg).startswith("Bracket 2 verificado el")
    assert all(f["br"] == 2 for f in com)  # los 10 de demo no usan estas heurísticas; si alguno saliera 3, el informe lo dice


def test_game_changer_pasa_a_bracket_3_con_aviso(tmp_path):
    c = preparar(tmp_path)
    carta = next(iter(mz.cartas_de(c, "demo-com-01")))
    c.execute("UPDATE carta_scryfall SET datos=json_set(datos,'$.gc',json('true')) WHERE json_extract(datos,'$.name')=?", (carta,)); c.commit()
    informe, _ = cli.verificar(c)
    f = next(x for x in informe if x["id"] == "demo-com-01")
    assert f["br"] == 3 and carta in f["flags"]["gc"]
    reg = json.loads(c.execute("SELECT registro FROM mazo WHERE id='demo-com-01'").fetchone()[0])
    assert "Game Changers" in mz.frase_bracket(reg) and carta in mz.frase_bracket(reg)


def test_frase_sin_verificar():
    assert mz.frase_bracket({"br": 2}) == "Bracket 2 · Game Changers sin verificar"


def test_semilla_sin_gc_no_se_marca_verificada(tmp_path):
    c = db.conectar(tmp_path / "f.db"); mz.importar_demo(c); inv.aplicar_csv(c, inv.parse_csv(junto()))
    c.execute("UPDATE carta_scryfall SET datos=json_remove(datos,'$.gc')"); c.commit()
    informe, sin_gc = cli.verificar(c)
    assert sin_gc > 0 and all(f["faltan"] > 0 for f in informe)
    for (r,) in c.execute("SELECT registro FROM mazo WHERE origen='demo'").fetchall():
        reg = json.loads(r); assert "verificado_en" not in reg and "verificado" not in mz.frase_bracket(reg)


def test_un_mazo_con_una_carta_sin_gc_no_se_verifica(tmp_path):
    c = preparar(tmp_path); carta = next(iter(mz.cartas_de(c, "demo-com-01")))
    c.execute("UPDATE carta_scryfall SET datos=json_remove(datos,'$.gc') WHERE json_extract(datos,'$.name')=?", (carta,)); c.commit()
    informe, _ = cli.verificar(c)
    f = next(x for x in informe if x["id"] == "demo-com-01"); assert f["faltan"] >= 1 and carta in f["faltan_cartas"] + [carta]
    reg = json.loads(c.execute("SELECT registro FROM mazo WHERE id='demo-com-01'").fetchone()[0]); assert "verificado_en" not in reg
    assert sum("verificado_en" in json.loads(r[0]) for r in c.execute("SELECT registro FROM mazo WHERE origen='demo'")) < 20


def test_muchos_tutores_siguen_en_bracket_2(tmp_path):   # desde el 21-10-2025 Wizards no limita los tutores: solo informan
    c = preparar(tmp_path); cartas = [n for n in mz.cartas_de(c, "demo-com-01") if n not in mz.BAS][:6]
    c.executemany("UPDATE carta_scryfall SET datos=json_set(datos,'$.ot','Search your library for a card, put it into your hand.','$.tl','Sorcery') "
                  "WHERE json_extract(datos,'$.name')=?", [(n,) for n in cartas]); c.commit()
    f = next(x for x in cli.verificar(c)[0] if x["id"] == "demo-com-01")
    assert f["br"] == 2 and len(f["flags"]["tut"]) >= 4
    reg = json.loads(c.execute("SELECT registro FROM mazo WHERE id='demo-com-01'").fetchone()[0]); assert "buscadores" not in mz.frase_bracket(reg)
