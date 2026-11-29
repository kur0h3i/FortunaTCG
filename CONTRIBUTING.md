# Contribuir

Gracias por ayudar. Unas pocas normas:

1. **Tests verdes:** `pip install -r requirements-dev.txt -c constraints.txt && pytest`. Los tests no pueden usar la red real (está bloqueada); usa los dobles de `tests/` (`gathers_falso.py`, `mtgjson_falso.py`, `sf_precons.py`…). Si tocas la interfaz, pasa también `tests/e2e/recorrido.js` (ver README).
2. **Sin datos personales:** nada de colecciones, mazos, nombres de host, IPs, rutas de tu equipo ni claves en el código, los fixtures o las capturas. Los datos de ejemplo son sintéticos (`datos/muestra-csv/`, `tests/fixtures/`); si necesitas más, genéralos.
3. **Sin imágenes de cartas** en el repositorio ni en la imagen Docker. Respeta las condiciones de cada fuente ([ATRIBUCIONES.md](ATRIBUCIONES.md)); si añades una fuente de datos nueva, cítala allí con su licencia.
4. **Cambios pequeños y explicados:** un PR por tema, con el porqué en la descripción. El código y la interfaz están en español.
5. **Migraciones:** cualquier cambio del esquema SQLite va en `fortuna/migraciones.py` con su test (ver `tests/test_migracion*.py`); nunca edites una BD existente a mano.

Al contribuir aceptas que tu aportación se publique con la licencia MIT del proyecto.
