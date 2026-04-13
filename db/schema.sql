PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS leyes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  clave TEXT NOT NULL UNIQUE,
  nombre TEXT NOT NULL,
  abreviatura TEXT,
  ambito TEXT NOT NULL DEFAULT 'federal',
  autoridad_emisora TEXT,
  fecha_publicacion DATE,
  fecha_ultima_reforma DATE,
  vigente INTEGER NOT NULL DEFAULT 1,
  fuente_url TEXT,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS libros_titulos_capitulos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ley_id INTEGER NOT NULL,
  tipo TEXT NOT NULL CHECK(tipo IN ('libro','titulo','capitulo','seccion')),
  numero TEXT,
  nombre TEXT NOT NULL,
  orden INTEGER NOT NULL,
  parent_id INTEGER,
  FOREIGN KEY (ley_id) REFERENCES leyes(id) ON DELETE CASCADE,
  FOREIGN KEY (parent_id) REFERENCES libros_titulos_capitulos(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS articulos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ley_id INTEGER NOT NULL,
  numero TEXT NOT NULL,
  rubro TEXT,
  texto_vigente TEXT NOT NULL,
  vigente_desde DATE,
  vigente_hasta DATE,
  capitulo_id INTEGER,
  estatus TEXT NOT NULL DEFAULT 'vigente' CHECK(estatus IN ('vigente','derogado','abrogado')),
  UNIQUE(ley_id, numero, vigente_desde),
  FOREIGN KEY (ley_id) REFERENCES leyes(id) ON DELETE CASCADE,
  FOREIGN KEY (capitulo_id) REFERENCES libros_titulos_capitulos(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS reformas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ley_id INTEGER NOT NULL,
  articulo_id INTEGER,
  fecha_publicacion DATE NOT NULL,
  descripcion TEXT NOT NULL,
  dof_url TEXT,
  tipo TEXT NOT NULL DEFAULT 'reforma' CHECK(tipo IN ('reforma','adicion','derogacion','fe_erratas')),
  FOREIGN KEY (ley_id) REFERENCES leyes(id) ON DELETE CASCADE,
  FOREIGN KEY (articulo_id) REFERENCES articulos(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS criterios_judiciales (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rubro TEXT NOT NULL,
  tesis TEXT,
  tipo TEXT NOT NULL CHECK(tipo IN ('jurisprudencia','tesis_aislada','precedente')),
  organo_emisor TEXT,
  epoca TEXT,
  registro_digital TEXT,
  liga_fuente TEXT,
  resumen TEXT
);

CREATE TABLE IF NOT EXISTS articulo_criterio (
  articulo_id INTEGER NOT NULL,
  criterio_id INTEGER NOT NULL,
  relevancia INTEGER NOT NULL DEFAULT 1 CHECK(relevancia BETWEEN 1 AND 5),
  PRIMARY KEY (articulo_id, criterio_id),
  FOREIGN KEY (articulo_id) REFERENCES articulos(id) ON DELETE CASCADE,
  FOREIGN KEY (criterio_id) REFERENCES criterios_judiciales(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_articulos_ley_numero ON articulos(ley_id, numero);
CREATE INDEX IF NOT EXISTS idx_reformas_ley_fecha ON reformas(ley_id, fecha_publicacion DESC);
CREATE INDEX IF NOT EXISTS idx_criterios_tipo ON criterios_judiciales(tipo);
