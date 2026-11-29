# Fixtures reales de MTGJSON (pendientes de pegar)

Aquí van **5 ficheros reales** de `https://mtgjson.com/api/v5/decks/<fileName>.json`, guardados con el nombre exacto `<fileName>.json`:

- `BuckleUp_NEC.json`
- `DraconicDissent_CLB.json`
- `GraveDanger_SCD.json`
- `RedWhite_FIN.json`
- `BlueBlack_FIN.json`

Cómo ponerlos (desde una máquina con acceso a mtgjson.com; el contenedor de desarrollo no lo tiene):

```
cd tests/fixtures/mtgjson
for f in BuckleUp_NEC DraconicDissent_CLB GraveDanger_SCD RedWhite_FIN BlueBlack_FIN; do
  curl -fsS "https://mtgjson.com/api/v5/decks/$f.json" -o "$f.json"
done
```

No los edites ni los resumas: deben ser la respuesta literal. `tests/test_contrato_mtgjson.py` los valida con el esquema pydantic de `fortuna/mtgjson.py` (`Mazo` + `proyectar`) y se salta los que no estén. Si alguno falla, el esquema o los supuestos del código no coinciden con MTGJSON real y hay que corregir el código, no el fichero.

Los datos de MTGJSON van con licencia MIT; al añadirlos, comprueba que el aviso de MTGJSON de ATRIBUCIONES.md sigue al día.
