# Atribuciones y avisos

El **código** de Fortuna se publica con licencia MIT (ver `LICENSE`). Los **datos y las imágenes de cartas no son de Fortuna**: los sirven terceros, cada uno con sus condiciones, y quien despliega Fortuna es responsable de respetarlas.

## Proyecto no oficial

Fortuna es un proyecto de fans, gratuito y sin ánimo de lucro. **No está afiliado, respaldado, patrocinado ni aprobado** por Wizards of the Coast, Hasbro, Riot Games, The Pokémon Company, Nintendo, Game Freak ni Creatures. Los nombres, textos, símbolos, logotipos e imágenes de las cartas son propiedad de sus respectivos dueños.

- **Magic: The Gathering / Wizards of the Coast.** Fortuna usa contenido no oficial permitido por la [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy) de Wizards. No está aprobado ni respaldado por Wizards. Partes de los materiales usados son propiedad de Wizards of the Coast. © Wizards of the Coast LLC.
- **Riftbound / Riot Games.** *Fortuna was created under Riot Games' "Legal Jibber Jabber" policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project.* (Fortuna se creó bajo la política [«Legal Jibber Jabber»](https://www.riotgames.com/en/legal) de Riot Games usando material propiedad de Riot Games; Riot Games no respalda ni patrocina este proyecto.) Riftbound y League of Legends son marcas de Riot Games, Inc. Las imágenes de Riftbound vienen **apagadas por defecto** (`FORTUNA_IMAGENES_RIFTBOUND`) hasta aclarar si su política permite enlazar su CDN (`cmsassets.rgpub.io`).
- **Pokémon.** © Nintendo, Creatures Inc., GAME FREAK inc. y The Pokémon Company. Soporte experimental, apagado por defecto.

## Imágenes de cartas

**Fortuna no incluye ni redistribuye imágenes de cartas.** El repositorio y la imagen Docker no llevan ninguna. Si `FORTUNA_IMAGENES` está encendido (por defecto en Magic), el **navegador** pide cada imagen directamente al CDN del proveedor (`cards.scryfall.io`, `assets.tcgdex.net`, `cmsassets.rgpub.io`); el servidor solo guarda la URL. Las imágenes no se modifican, recortan ni se cobran. Con `FORTUNA_IMAGENES=0` no se pide ninguna.

## Fuentes de datos

| Fuente | Qué se usa | Condiciones |
|---|---|---|
| [Scryfall](https://scryfall.com) | Datos de cartas de Magic (texto, legalidad, Game Changers), precios y URLs de imágenes, vía su API | [Condiciones de la API](https://scryfall.com/docs/api) y [guía de uso de imágenes](https://scryfall.com/docs/api/images): límite de peticiones, `User-Agent` propio, no reempaquetar ni vender los datos, imágenes sin modificar y sin ocultar el copyright/artista, sin cobrar por el acceso. Fortuna no está afiliado a Scryfall. |
| [MTGJSON](https://mtgjson.com) | Lista de precons y contenido de cada mazo; `AtomicCards` (nombres traducidos del buscador, solo si el usuario los descarga) | Licencia MIT (aviso abajo). |
| [Commander Spellbook](https://commanderspellbook.com) | Combos de 2 cartas para el bracket sugerido (solo se descargan cuando el usuario lo pide) | Crédito y enlace a commanderspellbook.com; se muestra en la interfaz junto al bracket. Licencia de los datos: **por verificar**. |
| [fbettega/MTG_decklistcache](https://github.com/fbettega/MTG_decklistcache) | Listas de torneo de los últimos 60 días (MTGO, Melee, Topdeck) para el meta y el tier (solo cuando el usuario pulsa «Actualizar meta») | **GPL-3.0** según el propio código de Fortuna (**por verificar** contra el `LICENSE` del repositorio). Fortuna **no redistribuye** estas listas: las descarga en el servidor de quien lo despliega y guarda solo un resumen agregado (`meta_<formato>.json`). Las listas proceden a su vez de MTGO, Melee y Topdeck. |
| [Badaro/MTGOFormatData](https://github.com/Badaro/MTGOFormatData) | Reglas de arquetipo y colores de las cartas para clasificar las listas | **MIT**, «Copyright (c) 2021-2026 MTGOFormatData Project Team» según el código de Fortuna (**por verificar** contra su `LICENSE`). No se redistribuye; se descarga bajo demanda. |
| Guía de **Commander Brackets** (beta) de Wizards of the Coast | Criterios del bracket sugerido (Game Changers, destrucción masiva de tierras, turnos extra, combos) | Reglas publicadas por Wizards; Fortuna da una **estimación** propia, no oficial. |
| Riftcodex (`api.riftcodex.com`) | Catálogo de cartas de Riftbound | Proyecto comunitario no oficial; datos de Riot Games (ver arriba). Licencia: **por verificar**. |
| [tcgcsv](https://tcgcsv.com) | Precios de TCGplayer para Riftbound | Condiciones de tcgcsv / TCGplayer. |
| [TCGdex](https://tcgdex.dev) | Datos, imágenes y precios de cartas de Pokémon; listas de cartas en varios idiomas para el buscador (solo si el usuario las descarga) | Licencia MIT de TCGdex (**por verificar**). |
| [GatheRs](https://codeberg.org/morosanmihail/gathers) (opcional) | Lectura de tu colección y, si se enciende, escritura en una colección «Precons» | Servicio que despliega cada usuario; Fortuna solo es cliente de su API. |

**Datos de torneos y nombres traducidos: se descargan bajo demanda, no van en el repositorio ni en la imagen Docker.** El meta (`meta_<formato>.json`) y los nombres (`nombres_<juego>.json`) se crean junto a la BD de cada instalación cuando el usuario lo pide. Si alguien redistribuye esos ficheros (p. ej. dentro de una imagen o una copia de la BD), debe respetar la licencia de su origen: la GPL-3 de MTG_decklistcache afectaría a cómo se distribuye el resumen del meta. La interfaz muestra los créditos de las fuentes del meta junto al botón «Actualizar meta».

### Datos incluidos en el repositorio

- `datos/cards_full.json`: subconjunto de datos públicos de Scryfall (texto y legalidad de unas 400 cartas de Magic) que sirve de catálogo de ejemplo sin red.
- `datos/muestra-csv/*.csv` y `tests/fixtures/riftbound_demo.csv`: **colecciones sintéticas** generadas al azar, no son la colección de nadie.
- `datos/page_data.json`: **mazos de demostración** generados por el motor de Fortuna a partir de la colección sintética; los nombres de los mazos son inventados.
- `datos/riftbound_precons.json`: listas públicas de los mazos preconstruidos oficiales de Riftbound.

### Aviso de MTGJSON

Copia del aviso de licencia de MTGJSON (verifícalo contra el `LICENSE` de https://github.com/mtgjson/mtgjson antes de cada publicación):

```
MIT License

Copyright © 2018-Present Zachary Halpern

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Fuentes tipográficas

Archivo y JetBrains Mono, alojadas en `static/fonts/`, con licencia SIL Open Font License 1.1 (texto completo y copyright en `static/fonts/OFL.txt`).
