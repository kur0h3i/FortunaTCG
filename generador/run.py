"""Punto de entrada del subproceso de Fortuna:
  run.py --formato mod|com|std|pio|his|tim|leg|vin|pau|bra|oat --entrada X.json --salida Y.json [--combos WU,BR] [--max-trabajos N]
Progreso por stdout como líneas JSON {"hecho":12,"total":390}. FORTUNA_ENTRADA debe apuntar a la misma entrada."""
import argparse, json, os, sys
try: import resource
except ImportError: resource = None   # Windows (app de escritorio): no hay getrusage; el pico de memoria no se mide
sys.path.insert(0, ".")
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--formato", choices=["std", "pio", "his", "tim", "mod", "leg", "vin", "pau", "bra", "com", "oat"], required=True)
    p.add_argument("--entrada", required=True); p.add_argument("--salida", required=True)
    p.add_argument("--combos"); p.add_argument("--max-trabajos", type=int)
    a = p.parse_args()
    if os.environ.get("FORTUNA_ENTRADA") != a.entrada:
        sys.exit("FORTUNA_ENTRADA debe coincidir con --entrada")
    try:  # si el contenedor se queda sin memoria, que muera el generador y no la web
        open("/proc/self/oom_score_adj", "w").write("500")
    except OSError: pass
    from barrido import barrer_mod, barrer_com
    from elegir import elegir_mod, registros_mod, elegir_com, registros_com, auto
    def prog(h, t): print(json.dumps({"hecho": h, "total": t}), flush=True)
    cb = a.combos.split(",") if a.combos else None
    f = a.formato   # opciones (colores, obligatorias, tema...): en la entrada, que lee lib.py
    if f in ("com", "bra", "oat"):
        recs = registros_com(elegir_com(barrer_com(prog, cb, a.max_trabajos, f), fmt=f), f)
    else:
        from arquetipo import llenar, OPC, META
        if OPC.get("arquetipo"):   # «Basado en un arquetipo del meta»: un mazo, sin barrido
            prog(0, 1); r = llenar(META.get("arquetipo") or {}, f); recs = [r] if r else []; prog(1, 1)
        else:
            recs = registros_mod(elegir_mod(barrer_mod(prog, cb, a.max_trabajos, f)), f)
            # tier objetivo 1–3: también las listas medias de los arquetipos rellenadas con tus cartas (la web elige por tier)
            if not OPC.get("obligatorias") and not OPC.get("tema"):   # sin cartas obligatorias ni tema: una lista media no los respeta
                recs += [r for x in META.get("arquetipos") or [] if (r := llenar(x, f))]
    recs = [auto(r) for r in recs]
    rss = {"rss_max_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} if resource else {}
    json.dump({"mazos": recs, **rss}, open(a.salida, "w"), ensure_ascii=False)
    print(json.dumps({"fin": True, "mazos": len(recs), **rss}), flush=True)
main()
