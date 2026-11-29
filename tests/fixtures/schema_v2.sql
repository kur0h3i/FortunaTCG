-- Fortuna, esquema v2 (PRAGMA user_version = 2). Todo con IF NOT EXISTS: la migración v1->v2 reutiliza este fichero para las tablas nuevas. Todas las consultas de la app son parametrizadas.

-- Caché de impresiones. gathers_id es el uuid de GatheRs, o la clave sintética 'csv:<set>:<num>'
-- (semilla y CSV). No hay UNIQUE(set,collector): la misma impresión puede llegar por las dos vías.
CREATE TABLE IF NOT EXISTS impresion (
  gathers_id  TEXT PRIMARY KEY,
  scryfall_id TEXT,
  set_code    TEXT NOT NULL,
  collector   TEXT NOT NULL,
  nombre      TEXT NOT NULL            -- nombre Scryfall completo ("A // B"): la clave de propiedad
);
CREATE INDEX IF NOT EXISTS ix_impresion_sc ON impresion(set_code, collector);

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
-- Solo filas de la última sincronización 'ok'. wantQuantity NO se guarda: no cuenta como poseída.
CREATE TABLE IF NOT EXISTS fila_coleccion (
  coleccion_id TEXT NOT NULL,
  impresion_id TEXT NOT NULL REFERENCES impresion(gathers_id),
  cantidad INTEGER NOT NULL CHECK(cantidad>=0),
  foil INTEGER NOT NULL CHECK(foil>=0),
  PRIMARY KEY(coleccion_id, impresion_id)
);
CREATE VIEW IF NOT EXISTS poseidas AS
  SELECT i.nombre AS nombre, SUM(f.cantidad+f.foil) AS copias
  FROM fila_coleccion f JOIN impresion i ON i.gathers_id=f.impresion_id GROUP BY i.nombre;

CREATE TABLE IF NOT EXISTS trabajo (
  id INTEGER PRIMARY KEY,
  formato TEXT CHECK(formato IN ('mod','com')),
  huella TEXT NOT NULL,
  estado TEXT CHECK(estado IN ('en_cola','corriendo','hecho','fallido','cancelado')),
  hecho INTEGER DEFAULT 0, total INTEGER DEFAULT 0, pid INTEGER,
  inicio TEXT, fin TEXT, error TEXT, rss_max_kb INTEGER
);
-- uno a la vez, garantizado por la BD
CREATE UNIQUE INDEX IF NOT EXISTS un_trabajo_vivo ON trabajo((1)) WHERE estado IN ('en_cola','corriendo');

CREATE TABLE IF NOT EXISTS mazo (
  id TEXT PRIMARY KEY,
  formato TEXT CHECK(formato IN ('mod','com','otro')),
  titulo TEXT NOT NULL, colores TEXT, tema TEXT, comandante TEXT,
  registro TEXT NOT NULL,              -- JSON con la forma de page_data (+ gd, tk, br, flags)
  origen TEXT CHECK(origen IN ('demo','generado','precon')),
  trabajo_id INTEGER REFERENCES trabajo(id),
  construido INTEGER NOT NULL DEFAULT 0, construido_en TEXT,
  favorito INTEGER NOT NULL DEFAULT 0,
  guardado INTEGER NOT NULL DEFAULT 1, -- sugerencias: 0 hasta que se guardan
  creado TEXT NOT NULL
);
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
