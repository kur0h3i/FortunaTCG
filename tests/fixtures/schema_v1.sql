-- Fortuna, esquema v1 (PRAGMA user_version = 1). Todas las consultas de la app son parametrizadas.

-- Caché de impresiones. gathers_id es el uuid de GatheRs, o la clave sintética 'csv:<set>:<num>'
-- (semilla y CSV). No hay UNIQUE(set,collector): la misma impresión puede llegar por las dos vías.
CREATE TABLE impresion (
  gathers_id  TEXT PRIMARY KEY,
  scryfall_id TEXT,
  set_code    TEXT NOT NULL,
  collector   TEXT NOT NULL,
  nombre      TEXT NOT NULL            -- nombre Scryfall completo ("A // B"): la clave de propiedad
);
CREATE INDEX ix_impresion_sc ON impresion(set_code, collector);

-- Caché de Scryfall con la forma de cards_full.json (+ gc, tk). scryfall_id sintético en la semilla.
CREATE TABLE carta_scryfall (
  scryfall_id TEXT PRIMARY KEY,
  set_code    TEXT NOT NULL,
  collector   TEXT NOT NULL,
  datos       TEXT NOT NULL,           -- JSON {s,n,name,tl,mc,cmc,ci,col,r,er,usd,kw,pw,tg,pm,lay,lg,ot,gc,tk}
  obtenido    TEXT NOT NULL            -- ISO; caduca a los 7 días
);
CREATE UNIQUE INDEX ux_carta_sc ON carta_scryfall(set_code, collector);

CREATE TABLE sincronizacion (
  id INTEGER PRIMARY KEY,
  fuente TEXT CHECK(fuente IN ('gathers','csv')),
  inicio TEXT, fin TEXT,
  estado TEXT CHECK(estado IN ('ok','error')),
  filas INTEGER, copias INTEGER, aviso TEXT, error TEXT
);
-- Solo filas de la última sincronización 'ok'. wantQuantity NO se guarda: no cuenta como poseída.
CREATE TABLE fila_coleccion (
  coleccion_id TEXT NOT NULL,
  impresion_id TEXT NOT NULL REFERENCES impresion(gathers_id),
  cantidad INTEGER NOT NULL CHECK(cantidad>=0),
  foil INTEGER NOT NULL CHECK(foil>=0),
  PRIMARY KEY(coleccion_id, impresion_id)
);
CREATE VIEW poseidas AS
  SELECT i.nombre AS nombre, SUM(f.cantidad+f.foil) AS copias
  FROM fila_coleccion f JOIN impresion i ON i.gathers_id=f.impresion_id GROUP BY i.nombre;

CREATE TABLE trabajo (
  id INTEGER PRIMARY KEY,
  formato TEXT CHECK(formato IN ('mod','com')),
  huella TEXT NOT NULL,
  estado TEXT CHECK(estado IN ('en_cola','corriendo','hecho','fallido','cancelado')),
  hecho INTEGER DEFAULT 0, total INTEGER DEFAULT 0, pid INTEGER,
  inicio TEXT, fin TEXT, error TEXT, rss_max_kb INTEGER
);
-- uno a la vez, garantizado por la BD
CREATE UNIQUE INDEX un_trabajo_vivo ON trabajo((1)) WHERE estado IN ('en_cola','corriendo');

CREATE TABLE mazo (
  id TEXT PRIMARY KEY,
  formato TEXT CHECK(formato IN ('mod','com','otro')),
  titulo TEXT NOT NULL, colores TEXT, tema TEXT, comandante TEXT,
  registro TEXT NOT NULL,              -- JSON con la forma de page_data (+ gd, tk, br, flags)
  origen TEXT CHECK(origen IN ('demo','generado')),
  trabajo_id INTEGER REFERENCES trabajo(id),
  construido INTEGER NOT NULL DEFAULT 0, construido_en TEXT,
  favorito INTEGER NOT NULL DEFAULT 0,
  guardado INTEGER NOT NULL DEFAULT 1, -- sugerencias: 0 hasta que se guardan
  creado TEXT NOT NULL
);
CREATE TABLE mazo_carta (
  mazo_id TEXT NOT NULL REFERENCES mazo(id) ON DELETE CASCADE,
  nombre TEXT NOT NULL,
  copias INTEGER NOT NULL CHECK(copias>0),
  es_comandante INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(mazo_id, nombre)
);
CREATE TABLE tachada (
  mazo_id TEXT NOT NULL REFERENCES mazo(id) ON DELETE CASCADE,
  nombre TEXT NOT NULL,
  PRIMARY KEY(mazo_id, nombre)
);
