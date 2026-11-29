"""Motor falso para test_trabajos: mismos argumentos que run.py. --modo ok|lento|error|invalido"""
import argparse, json, sys, time
p = argparse.ArgumentParser()
p.add_argument("--modo"); p.add_argument("--mazo"); p.add_argument("--formato"); p.add_argument("--entrada"); p.add_argument("--salida")
a = p.parse_args()
if a.modo == "lento":
    print(json.dumps({"hecho": 1, "total": 3}), flush=True); time.sleep(30)
if a.modo == "sordo":  # ignora SIGTERM: solo kill lo para
    import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN)
    print(json.dumps({"hecho": 1, "total": 3}), flush=True); time.sleep(30)
if a.modo == "error":
    sys.stderr.write("boom"); sys.exit(3)
for i in (1, 2, 3):
    print(json.dumps({"hecho": i, "total": 3}), flush=True)
m = json.load(open(a.mazo))
if a.modo == "invalido":
    m["txt"] = m["txt"].replace("Deck\n", "Deck\n40 Carta Inventada\n", 1)
json.dump({"mazos": [m], "rss_max_kb": 1234}, open(a.salida, "w"))
print(json.dumps({"fin": True, "rss_max_kb": 1234}), flush=True)
