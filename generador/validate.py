import json, collections, csv, glob, re
cards=json.load(open("../datos/cards_full.json"))
by_sn={(c["s"],c["n"]):c for c in cards}
qty={}
for f in sorted(glob.glob("../datos/muestra-csv/*.csv")):
    for r in csv.DictReader(open(f,encoding="utf-8-sig")):
        k=(r["Set"].lower(),r["CollectorNumber"])
        qty[k]=qty.get(k,0)+int(r["Quantity"] or 0)+int(r["FoilQuantity"] or 0)
own=collections.Counter()           # name -> total
own_set=collections.defaultdict(collections.Counter)  # set -> name -> qty
info={}
for k,q in qty.items():
    c=by_sn[k]; own[c["name"]]+=q; own_set[c["s"]][c["name"]]+=q; info[c["name"]]=c
from reglas import BAS, RULE, parse, validar_mazo
d=json.load(open("../datos/page_data.json"))
probs=[]; total_nonbasic=0
for mod in d["mods"]:
    for i,dk in enumerate(mod["decks"],1):
        pr,n=validar_mazo(f'{mod["id"]} #{i} {dk["t"]}',mod["id"],dk["txt"],info,own,own_set)
        probs+=pr; total_nonbasic+=n
print("cartas no básicas usadas (sumando copias):",total_nonbasic)
print("problemas:",len(probs))
for p in probs: print(p)
