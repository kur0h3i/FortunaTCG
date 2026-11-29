# Fortuna

Web autoalojada para gestionar tu colección de cartas y tus mazos de **Magic: The Gathering** (y, de forma opcional y experimental, Riftbound y Pokémon). Sin cuentas ni usuarios: pensada para correr en tu casa, en una red de confianza.

- **Colección:** colecciones propias con lotes (acabado, estado, idioma), valor estimado con precios de Scryfall, deseados y compras, importar/exportar CSV. Opcionalmente lee tu colección de [GatheRs](https://codeberg.org/morosanmihail/gathers).
- **Mazos:** marca qué mazos tienes **construidos** y Fortuna calcula qué otros puedes montar con las copias que te quedan libres («tengo N · en uso en: mazo X · libres M»).
- **Generar:** un motor en Python propone mazos nuevos (Modern, Commander, Brawl, Oathbreaker y otros formatos) usando solo tus cartas libres, con índice de calidad, guía automática y bracket sugerido de Commander.
- **Constructor:** planes de mazo a mano, aunque no tengas las cartas, con consistencia de maná y lista de lo que falta.
- **Precons:** busca mazos preconstruidos en MTGJSON y compáralos con lo que ya tienes.
- **Tier y meta:** tier estimado (1–6) de los mazos de 60 cartas, con índice de meta por cartas, parecido con los arquetipos del meta y una página «Tier» por mazo; «Generar» puede partir de un arquetipo del meta. Ver [Datos del meta](#datos-del-meta).
- **Buscador global:** busca cartas de Magic, Riftbound y Pokémon sin tildes ni mayúsculas y, si descargas los nombres traducidos, en varios idiomas.
- **Reportar un fallo:** guarda informes en `reportes.jsonl` junto a la BD (sin datos de tu colección); opcionalmente ofrece enviarlos por correo o abrir una incidencia.

> Proyecto de fans no oficial, sin relación con Wizards of the Coast, Riot Games ni The Pokémon Company. Lee [ATRIBUCIONES.md](ATRIBUCIONES.md) antes de desplegarlo: fuentes de datos, licencias y política de imágenes.

## Capturas

Hechas con los datos de ejemplo del repositorio (colección sintética y mazos de demostración), con `tests/e2e/capturas.js`.

| Primer arranque | Inventario | Posibles mazos |
|---|---|---|
| ![Primer arranque con la colección vacía](docs/capturas/1-primer-arranque.png) | ![Inventario con la colección de ejemplo](docs/capturas/2-inventario.png) | ![Rejilla de formatos de Posibles mazos](docs/capturas/3-posibles.png) |

| Ficha de un mazo | Colección |
|---|---|
| ![Ficha de un mazo de demostración](docs/capturas/4-ficha.png) | ![Pantalla Colección](docs/capturas/5-coleccion.png) |

## Instalación con Docker

¿Solo quieres usarla en tu PC con Windows, sin Docker? Hay una **app de escritorio** (un `.exe`): ver [escritorio/LEEME.md](escritorio/LEEME.md).

```bash
git clone <url-de-este-repo> fortuna && cd fortuna
cp .env.example .env            # revisa los valores
mkdir data && sudo chown 10001 data   # el contenedor corre como el uid 10001
docker compose up -d --build
```

Abre `http://127.0.0.1:8120` (o la IP de tu servidor si cambias el puerto publicado; ver Seguridad). El primer arranque crea `data/fortuna.db` con una **colección vacía** y 20 **mazos de demostración** (10 Modern y 10 Commander) que salen como «bloqueados» hasta que tengas cartas. Para empezar:

1. **Colección → Añadir cartas** o **Importar CSV** (formato propio de Fortuna o el CSV de GatheRs/MagicSQLite `Set,CollectorNumber,Quantity,FoilQuantity,Provider`). Para probar, importa los ficheros de `datos/muestra-csv/` desde **Inventario → Importar CSV**: es una colección sintética de ejemplo.
2. **Inventario → Datos de las cartas → Refrescar** completa los datos de Scryfall (necesita salida a internet).
3. **Posibles mazos** muestra qué puedes montar; **Generar** crea mazos con tus cartas libres. Los mazos de demostración se pueden borrar desde su ficha.

Sin Docker:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -c constraints.txt
FORTUNA_DB=data/fortuna.db uvicorn fortuna.main:app --host 127.0.0.1 --port 8120 --workers 1
```

Usa siempre **un solo worker**: el candado de «un trabajo de generación a la vez» vive en el proceso.

## Variables de entorno

Todas son opcionales. Copia `.env.example` a `.env`; `compose.yaml` lo lee.

| Variable | Por defecto | Qué hace |
|---|---|---|
| `FORTUNA_DB` | `data/fortuna.db` (`/data/fortuna.db` en Docker) | Ruta de la base SQLite. |
| `FORTUNA_DATOS` | `datos/` | Carpeta de la semilla (catálogo y mazos de demostración). |
| `FORTUNA_HOSTS` | — | Nombres de host extra admitidos en la cabecera `Host`, separados por comas. Ya se aceptan IP, `localhost`, nombres sin punto y los sufijos `.local`, `.lan`, `.home.arpa`, `.internal` y `.ts.net`. Frena el DNS rebinding. |
| `FORTUNA_JUEGOS` | `mtg` | Juegos activos: `mtg` siempre, más `riftbound` y/o `pokemon` (experimentales). |
| `FORTUNA_MONEDA` | `EUR` | `EUR` (Cardmarket vía Scryfall) o `USD`. Nunca se suman monedas. |
| `FORTUNA_PRECIOS` | `1` | `0` no pide precios al arrancar (el botón «Actualizar precios» sigue). `FORTUNA_PRECIOS_<JUEGO>=0` lo apaga para un juego. |
| `FORTUNA_IMAGENES` | `1` | `0` apaga todas las imágenes de cartas. Con `1`, el **navegador** las pide al CDN del proveedor (que ve tu IP); el servidor no las descarga. `FORTUNA_IMAGENES_<JUEGO>` enciende/apaga por juego (Riftbound, apagado por defecto). |
| `FORTUNA_TIPOS_EXCLUIDOS` | — | Tipos de producto de MTGJSON extra que se ocultan en Precons. |
| `GATHERS_URL` | — | URL de tu instancia de GatheRs, p. ej. `http://gathers-api:5234`. Sin ella, Fortuna funciona solo con colecciones propias. Nunca se acepta una URL desde la web (evita SSRF). |
| `FORTUNA_COLECCIONES` | — | Ids de las colecciones de GatheRs (de Magic) que cuentan como inventario, separados por comas. |
| `FORTUNA_REPORTAR_A` | — | Correo al que ofrecer «Enviar por correo» en «Reportar un fallo» (abre tu programa de correo con un `mailto:` prellenado). Sin ella, o si no parece un correo, el botón no sale. Los informes se guardan siempre en `reportes.jsonl`, junto a la BD, y se revisan en Inventario → Soporte (o con `GET /api/reportes`). |
| `FORTUNA_REPORTAR_URL` | — | Página de alta de incidencias (p. ej. `https://github.com/<usuario>/<repo>/issues/new`) para «Abrir incidencia», con título y cuerpo prellenados. Solo `http(s)://`; si no, se ignora. |
| `FORTUNA_GATHERS_ESCRITURA` | `0` | `1` permite que «Añadir a Precons» escriba en una colección «Precons» de GatheRs (solo esa, con vista previa y «Deshacer»). Apagado, los precons van a una colección propia de Fortuna. |

El contenedor necesita salida HTTPS a `api.scryfall.com` y `mtgjson.com` (y, si los usas, `json.commanderspellbook.com`, `api.riftcodex.com`, `tcgcsv.com`, `api.tcgdex.net`; para el meta, `api.github.com` y `raw.githubusercontent.com`). Sin red, todo funciona con lo que ya está en caché.

## Datos del meta

El tier 1–3 y «Generar basado en un arquetipo» necesitan datos de torneos. **El repositorio no los incluye**: se descargan solo cuando pulsas **Inventario → Actualizar meta de <formato>** (formatos de 60 cartas: Modern, Standard, Pioneer, Legacy, Pauper y Vintage). `fortuna/meta.py` lee las listas de torneo de los últimos 60 días de [fbettega/MTG_decklistcache](https://github.com/fbettega/MTG_decklistcache) y las reglas de arquetipo de [Badaro/MTGOFormatData](https://github.com/Badaro/MTGOFormatData), y guarda solo un resumen agregado (`meta_<formato>.json`, junto a la BD: cuota, winrate y lista media por arquetipo, presencia de cada carta); las listas originales no se guardan. Sin esos datos, el tier se queda en 4–6 (estimación por consistencia y poder) y la interfaz lo avisa. Licencias de esas fuentes: [ATRIBUCIONES.md](ATRIBUCIONES.md).

Los nombres traducidos del buscador funcionan igual: `nombres_<juego>.json` se descarga bajo demanda (AtomicCards de MTGJSON para Magic, TCGdex para Pokémon).

## Seguridad

- **No hay login.** Cualquiera que llegue al puerto puede ver y cambiar tu colección y tus mazos, importar CSV o lanzar trabajos. **No lo expongas a internet.** Úsalo en tu LAN o en una red privada de confianza (p. ej. Tailscale/WireGuard), o ponlo detrás de un proxy inverso con autenticación.
- `compose.yaml` publica el puerto solo en `127.0.0.1`; cámbialo (p. ej. a la IP de tu interfaz de LAN o de Tailscale) solo si confías en quién más está en esa red.
- Las rutas que escriben exigen `application/json` (o `text/csv`) y rechazan un `Origin` distinto del `Host`; la web usa CSP `default-src 'self'` y pinta todo con `textContent`.
- Contenedor sin root, sistema de ficheros de solo lectura, `cap_drop: ALL` y límites de memoria/CPU. El generador corre como subproceso con entorno mínimo, `nice`, tiempo máximo y `oom_score_adj` alto.

Más detalle y cómo avisar de un fallo: [SECURITY.md](SECURITY.md).

## Copias de seguridad

Copiar en caliente un SQLite en modo WAL puede dar una copia inconsistente. Usa el volcado:

```bash
docker compose exec -T fortuna python -m fortuna.respaldo > fortuna.sql
# restaurar en una BD que no exista:
docker compose run --rm -T fortuna python -m fortuna.respaldo --restaurar /data/fortuna.db < fortuna.sql
```

## Órdenes de servidor

`python -m fortuna.cli <orden>`: `enriquecer [--forzar]` (datos de Scryfall), `dorado` (compara la semilla con Scryfall), `verificar-mazos` (Game Changers y legalidad de los mazos de demostración), `huella RUTA` (foto de solo lectura para comparar una BD antes y después de migrar), `pasar-a-propia` (convierte las colecciones de GatheRs en propias) y `riftbound-catalogo`.

## Desarrollo y tests

```bash
pip install -r requirements-dev.txt -c constraints.txt
pytest                       # unos 2 min, sin red (la red real está bloqueada en los tests)
pytest -m lento              # barrido completo del motor (minutos)
pytest -m red                # contra Scryfall real
cd generador && python3 validate.py   # los mazos de demostración son válidos: «problemas: 0»
```

Recorridos de navegador (Playwright + Chrome; no forman parte de pytest):

```bash
python tests/e2e/servidor_dev.py /tmp/devdb &        # GatheRs y Scryfall simulados, puerto 8121
mkdir -p /tmp/capturas/shots
NODE_PATH=$(npm root -g) node tests/e2e/recorrido.js /tmp/capturas
python tests/e2e/servidor_precons.py /tmp/devdb2 &   # MTGJSON simulado, puerto 8122
NODE_PATH=$(npm root -g) node tests/e2e/precons.js /tmp/capturas
```

`recorrido.js` cubre también Riftbound si el servidor arranca con `FORTUNA_JUEGOS=mtg,riftbound`.

## Estructura

`fortuna/` (API FastAPI, SQLite y migraciones, clientes de Scryfall, MTGJSON, GatheRs y otros juegos) · `generador/` (motor de mazos; `run.py` es el punto de entrada del subproceso) · `datos/` (catálogo de ejemplo, colección sintética y mazos de demostración) · `static/` (web sin paso de build) · `tests/`.

## Licencia

Código: MIT ([LICENSE](LICENSE)). Datos de terceros, imágenes y marcas: ver [ATRIBUCIONES.md](ATRIBUCIONES.md). Fuentes tipográficas: SIL OFL 1.1 (`static/fonts/OFL.txt`).
