-- Fortuna, esquema v4 (PRAGMA user_version = 4). Todo con IF NOT EXISTS: las migraciones reutilizan este fichero para las tablas nuevas. Todas las consultas de la app son parametrizadas.

-- Caché de impresiones. gathers_id es el uuid de GatheRs, o la clave sintética 'csv:<set>:<num>' (semilla y CSV), 'sf:<scryfall_id>'
-- (alta propia) y, para otros juegos, 'pk:<id>' / 'rb:<id>'. No hay UNIQUE(set,collector): la misma impresión puede llegar por dos vías.
-- Las búsquedas por set+número van siempre con juego: un set de otro juego con el mismo código no se cruza con uno de Magic.
CREATE TABLE IF NOT EXISTS impresion (
  gathers_id  TEXT PRIMARY KEY,
  scryfall_id TEXT,
  set_code    TEXT NOT NULL,
  collector   TEXT NOT NULL,
  nombre      TEXT NOT NULL,           -- nombre Scryfall completo ("A // B"): la clave de propiedad en Magic
  juego       TEXT NOT NULL DEFAULT 'mtg' CHECK(juego IN ('mtg','pokemon','riftbound')),
  ext_id      TEXT,                    -- id de TCGdex o riftbound_id (otros juegos)
  tcgplayer_id INTEGER,
  clave       TEXT                     -- clave de propiedad cuando no es el nombre (otros juegos)
);
CREATE INDEX IF NOT EXISTS ix_impresion_sc ON impresion(juego, set_code, collector);
-- Caché de cartas de Pokémon y Riftbound; carta_scryfall es solo de Magic.
CREATE TABLE IF NOT EXISTS carta_ext (juego TEXT NOT NULL, ext_id TEXT NOT NULL, datos TEXT NOT NULL, obtenido TEXT NOT NULL, PRIMARY KEY(juego, ext_id));

-- Caché de Scryfall con la forma de cards_full.json (+ gc, tk). scryfall_id sintético en la semilla.
CREATE TABLE IF NOT EXISTS carta_scryfall (
  scryfall_id TEXT PRIMARY KEY,
  set_code    TEXT NOT NULL,
  collector   TEXT NOT NULL,
  datos       TEXT NOT NULL,           -- JSON {s,n,name,tl,mc,cmc,ci,col,r,er,usd,kw,pw,tg,pm,lay,lg,ot,gc,tk}
  obtenido    TEXT NOT NULL            -- ISO; caduca a los 7 días
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_carta_sc ON carta_scryfall(set_code, collector);

CREATE TABLE IF NOT EXISTS sincronizacion (
  id INTEGER PRIMARY KEY,
  fuente TEXT CHECK(fuente IN ('gathers','csv')),
  inicio TEXT, fin TEXT,
  estado TEXT CHECK(estado IN ('ok','error')),
  filas INTEGER, copias INTEGER, aviso TEXT, error TEXT
);
-- Colecciones: 'propia' se edita en Fortuna (incluida la del CSV, que se llama 'csv'); 'gathers' es una instantánea de
-- solo lectura de la última sincronización 'ok'. En GatheRs el id de la colección ya es su nombre. Una colección es de un solo juego.
CREATE TABLE IF NOT EXISTS coleccion (
  id INTEGER PRIMARY KEY,
  nombre TEXT NOT NULL CHECK(length(nombre) BETWEEN 1 AND 60),
  origen TEXT NOT NULL DEFAULT 'propia' CHECK(origen IN ('propia','gathers')),
  creado TEXT NOT NULL,
  juego TEXT NOT NULL DEFAULT 'mtg' CHECK(juego IN ('mtg','pokemon','riftbound')),
  UNIQUE(origen, nombre)
);
-- Una fila por lote: colección, impresión, acabado, estado e idioma. '' = sin indicar (con NULL, dos lotes iguales no chocarían en la PK).
-- Los acabados válidos de cada juego los impone la app (Magic: normal, foil, etched). wantQuantity NO se guarda: no cuenta como poseída.
CREATE TABLE IF NOT EXISTS copia (
  coleccion_id INTEGER NOT NULL REFERENCES coleccion(id) ON DELETE CASCADE,
  impresion_id TEXT NOT NULL REFERENCES impresion(gathers_id),
  acabado TEXT NOT NULL DEFAULT 'normal' CHECK(acabado IN ('normal','foil','etched','holo','reverse')),
  estado  TEXT NOT NULL DEFAULT '' CHECK(estado IN ('','NM','LP','MP','HP','DMG')),
  idioma  TEXT NOT NULL DEFAULT '' CHECK(length(idioma)<=3),
  cantidad INTEGER NOT NULL CHECK(cantidad BETWEEN 1 AND 10000),
  creado TEXT NOT NULL,
  cambiado TEXT NOT NULL,
  PRIMARY KEY(coleccion_id, impresion_id, acabado, estado, idioma)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_copia_impresion ON copia(impresion_id);
CREATE TRIGGER IF NOT EXISTS copia_mismo_juego BEFORE INSERT ON copia
  WHEN (SELECT juego FROM coleccion WHERE id=NEW.coleccion_id) IS NOT (SELECT juego FROM impresion WHERE gathers_id=NEW.impresion_id)
  BEGIN SELECT RAISE(ABORT, 'la impresión es de otro juego que la colección'); END;
CREATE TRIGGER IF NOT EXISTS copia_mismo_juego_upd BEFORE UPDATE OF coleccion_id, impresion_id ON copia
  WHEN (SELECT juego FROM coleccion WHERE id=NEW.coleccion_id) IS NOT (SELECT juego FROM impresion WHERE gathers_id=NEW.impresion_id)
  BEGIN SELECT RAISE(ABORT, 'la impresión es de otro juego que la colección'); END;
-- Las mismas columnas que la tabla fila_coleccion de v2 (solo Magic): sus lectores (precons, vistas, trabajos, scryfall, respaldo) no cambian.
-- Etched cuenta como foil aquí y solo aquí.
CREATE VIEW IF NOT EXISTS fila_coleccion AS
  SELECT k.nombre AS coleccion_id, p.impresion_id,
    SUM(CASE p.acabado WHEN 'normal' THEN p.cantidad ELSE 0 END) AS cantidad,
    SUM(CASE p.acabado WHEN 'normal' THEN 0 ELSE p.cantidad END) AS foil
  FROM copia p JOIN coleccion k ON k.id=p.coleccion_id JOIN impresion i ON i.gathers_id=p.impresion_id
  WHERE i.juego='mtg' GROUP BY k.id, p.impresion_id;
CREATE VIEW IF NOT EXISTS poseidas AS
  SELECT i.nombre AS nombre, SUM(f.cantidad+f.foil) AS copias
  FROM fila_coleccion f JOIN impresion i ON i.gathers_id=f.impresion_id GROUP BY i.nombre;
-- Para los demás juegos (own(c, juego)): la clave de propiedad del juego.
CREATE VIEW IF NOT EXISTS poseidas_juego AS
  SELECT i.juego AS juego, COALESCE(i.clave, i.nombre) AS clave, SUM(p.cantidad) AS copias
  FROM copia p JOIN impresion i ON i.gathers_id=p.impresion_id GROUP BY 1, 2;

-- Precios: el último de cada impresión, acabado y moneda, en céntimos. Sin fila = sin precio (nunca se rellena con otra moneda).
CREATE TABLE IF NOT EXISTS precio (
  impresion_id TEXT NOT NULL REFERENCES impresion(gathers_id) ON DELETE CASCADE,
  acabado TEXT NOT NULL, moneda TEXT NOT NULL CHECK(moneda IN ('EUR','USD')),
  valor INTEGER NOT NULL CHECK(valor>=0), fuente TEXT NOT NULL, fecha TEXT NOT NULL,
  PRIMARY KEY(impresion_id, acabado, moneda)
) WITHOUT ROWID;
-- Valor por colección y día (para la gráfica): una fila por moneda, nunca sumadas.
CREATE TABLE IF NOT EXISTS valor_diario (
  fecha TEXT NOT NULL, coleccion_id INTEGER NOT NULL REFERENCES coleccion(id) ON DELETE CASCADE,
  moneda TEXT NOT NULL, valor INTEGER NOT NULL, sin_precio INTEGER NOT NULL,
  PRIMARY KEY(fecha, coleccion_id, moneda)
);
-- Deseados: globales, por nombre (cualquier impresión) o por una impresión concreta, con mazo opcional. No cuentan para own().
CREATE TABLE IF NOT EXISTS deseo (
  id INTEGER PRIMARY KEY,
  juego TEXT NOT NULL DEFAULT 'mtg' CHECK(juego IN ('mtg','pokemon','riftbound')),
  nombre TEXT NOT NULL CHECK(length(nombre) BETWEEN 1 AND 200),
  impresion_id TEXT REFERENCES impresion(gathers_id),
  acabado TEXT,
  cantidad INTEGER NOT NULL CHECK(cantidad BETWEEN 1 AND 10000),
  mazo_id TEXT REFERENCES mazo(id) ON DELETE SET NULL,
  nota TEXT CHECK(length(nota)<=200),
  creado TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_deseo ON deseo(juego, nombre, IFNULL(impresion_id,''), IFNULL(acabado,''), IFNULL(mazo_id,''));
-- Compras: un registro, no la existencia (borrar una copia no borra su compra). Dinero en céntimos.
CREATE TABLE IF NOT EXISTS compra (
  id INTEGER PRIMARY KEY,
  coleccion_id INTEGER REFERENCES coleccion(id) ON DELETE SET NULL,
  impresion_id TEXT NOT NULL REFERENCES impresion(gathers_id),
  acabado TEXT NOT NULL,
  cantidad INTEGER NOT NULL CHECK(cantidad BETWEEN 1 AND 10000),
  precio_unidad INTEGER NOT NULL CHECK(precio_unidad BETWEEN 0 AND 100000000),
  moneda TEXT NOT NULL CHECK(moneda IN ('EUR','USD')),
  fecha TEXT NOT NULL, origen TEXT, nota TEXT CHECK(length(nota)<=200)
);
CREATE INDEX IF NOT EXISTS ix_compra_coleccion ON compra(coleccion_id);

-- formato lo valida la app según el juego (Magic: mod, com; ver mazos.py y main.py).
CREATE TABLE IF NOT EXISTS trabajo (
  id INTEGER PRIMARY KEY,
  formato TEXT,
  huella TEXT NOT NULL,
  estado TEXT CHECK(estado IN ('en_cola','corriendo','hecho','fallido','cancelado')),
  hecho INTEGER DEFAULT 0, total INTEGER DEFAULT 0, pid INTEGER,
  inicio TEXT, fin TEXT, error TEXT, rss_max_kb INTEGER,
  juego TEXT NOT NULL DEFAULT 'mtg' CHECK(juego IN ('mtg','pokemon','riftbound'))
);
-- uno a la vez, garantizado por la BD
CREATE UNIQUE INDEX IF NOT EXISTS un_trabajo_vivo ON trabajo((1)) WHERE estado IN ('en_cola','corriendo');

CREATE TABLE IF NOT EXISTS mazo (
  id TEXT PRIMARY KEY,
  formato TEXT,                        -- lo valida la app según el juego (Magic: mod, com, otro)
  titulo TEXT NOT NULL, colores TEXT, tema TEXT, comandante TEXT,
  registro TEXT NOT NULL,              -- JSON con la forma de page_data (+ gd, tk, br, flags)
  origen TEXT CHECK(origen IN ('demo','generado','precon','manual')),   -- manual: plan de mazo del constructor
  trabajo_id INTEGER REFERENCES trabajo(id),
  construido INTEGER NOT NULL DEFAULT 0, construido_en TEXT,
  favorito INTEGER NOT NULL DEFAULT 0,
  guardado INTEGER NOT NULL DEFAULT 1, -- sugerencias: 0 hasta que se guardan
  creado TEXT NOT NULL,
  juego TEXT NOT NULL DEFAULT 'mtg' CHECK(juego IN ('mtg','pokemon','riftbound'))
);
-- Al borrar un mazo, su deseo pasa a global (ON DELETE SET NULL); si ya hay uno global igual, se suma a él: si no, ux_deseo impediría borrar el mazo.
CREATE TRIGGER IF NOT EXISTS deseo_mazo_borrado BEFORE DELETE ON mazo BEGIN
  UPDATE deseo SET cantidad=MIN(10000, cantidad + (SELECT d.cantidad FROM deseo d WHERE d.mazo_id=OLD.id AND d.juego=deseo.juego AND d.nombre=deseo.nombre
      AND IFNULL(d.impresion_id,'')=IFNULL(deseo.impresion_id,'') AND IFNULL(d.acabado,'')=IFNULL(deseo.acabado,'')))
    WHERE mazo_id IS NULL AND EXISTS (SELECT 1 FROM deseo d WHERE d.mazo_id=OLD.id AND d.juego=deseo.juego AND d.nombre=deseo.nombre
      AND IFNULL(d.impresion_id,'')=IFNULL(deseo.impresion_id,'') AND IFNULL(d.acabado,'')=IFNULL(deseo.acabado,''));
  DELETE FROM deseo WHERE mazo_id=OLD.id AND EXISTS (SELECT 1 FROM deseo g WHERE g.mazo_id IS NULL AND g.juego=deseo.juego AND g.nombre=deseo.nombre
      AND IFNULL(g.impresion_id,'')=IFNULL(deseo.impresion_id,'') AND IFNULL(g.acabado,'')=IFNULL(deseo.acabado,''));
END;
CREATE TABLE IF NOT EXISTS mazo_carta (
  mazo_id TEXT NOT NULL REFERENCES mazo(id) ON DELETE CASCADE,
  nombre TEXT NOT NULL,
  copias INTEGER NOT NULL CHECK(copias>0),
  es_comandante INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(mazo_id, nombre)
);
CREATE TABLE IF NOT EXISTS tachada (
  mazo_id TEXT NOT NULL REFERENCES mazo(id) ON DELETE CASCADE,
  nombre TEXT NOT NULL,
  PRIMARY KEY(mazo_id, nombre)
);

-- Lápidas: mazos de la semilla (demo) que se borraron; _insertar las respeta para que no resuciten al arrancar.
CREATE TABLE IF NOT EXISTS mazo_borrado (id TEXT PRIMARY KEY, origen TEXT NOT NULL, titulo TEXT NOT NULL, borrado_en TEXT NOT NULL);

-- Caché de MTGJSON (solo se rellena por acción del usuario)
CREATE TABLE IF NOT EXISTS mtgjson_meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);       -- 'decklist_en', 'decklist_etag'
CREATE TABLE IF NOT EXISTS precon (                                                           -- de DeckList.json
  file_name TEXT PRIMARY KEY, code TEXT NOT NULL, nombre TEXT NOT NULL, tipo TEXT NOT NULL,
  lanzamiento TEXT, fuente TEXT);
CREATE INDEX IF NOT EXISTS ix_precon_code ON precon(code);
CREATE TABLE IF NOT EXISTS precon_detalle (                                                   -- proyección compacta del fichero de mazo
  file_name TEXT PRIMARY KEY REFERENCES precon(file_name) ON DELETE CASCADE,
  comandantes TEXT NOT NULL,        -- JSON ["Firkraag, Cunning Instigator"]
  cartas TEXT NOT NULL,             -- JSON [{z,uuid,sid,set,num,nombre,n,foil,fin}]  (z = commander|main|side)
  nombres TEXT NOT NULL,            -- nombres en minúsculas separados por '|' (búsqueda por carta)
  total INTEGER NOT NULL, indexado_en TEXT NOT NULL);

-- Alta de un precon en Fortuna y/o GatheRs (registro de operaciones = auditoría + deshacer)
CREATE TABLE IF NOT EXISTS escritura (
  id INTEGER PRIMARY KEY, file_name TEXT NOT NULL, token TEXT UNIQUE, token_caduca TEXT,
  modo TEXT NOT NULL CHECK(modo IN ('gathers_y_mazo','solo_mazo')),
  estado TEXT NOT NULL CHECK(estado IN ('vista_previa','aplicando','hecha','parcial','deshaciendo','deshecha','caducada','fallida')),
  plan TEXT NOT NULL,               -- JSON congelado: líneas, mazo a crear, opciones (lo que se mostró es lo que se envía)
  mazo_id TEXT REFERENCES mazo(id) ON DELETE SET NULL,
  creado TEXT NOT NULL, fin TEXT, error TEXT, ip TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS un_escritura_viva ON escritura((1)) WHERE estado IN ('aplicando','deshaciendo');  -- una a la vez
CREATE TABLE IF NOT EXISTS escritura_linea (
  escritura_id INTEGER NOT NULL REFERENCES escritura(id) ON DELETE CASCADE,
  uuid TEXT NOT NULL, nombre TEXT NOT NULL,
  previo_q INTEGER NOT NULL, previo_f INTEGER NOT NULL,     -- lo que había en GatheRs en Precons ANTES
  destino_q INTEGER NOT NULL, destino_f INTEGER NOT NULL,   -- lo que debe haber DESPUÉS (previo + mazo)
  hecho INTEGER NOT NULL DEFAULT 0,                         -- 1 = comprobado por lectura
  PRIMARY KEY(escritura_id, uuid));
CREATE TABLE IF NOT EXISTS ajuste (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);   -- 'precons_id' = id devuelto por GatheRs
CREATE TABLE IF NOT EXISTS auditoria (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, ip TEXT, accion TEXT NOT NULL, detalle TEXT NOT NULL);
