import sqlite3
import time

ESQUEMA = """
create table if not exists ofertas (
  clave text primary key, tienda text, titulo text, url text,
  precio real, precio_antes real, descuento real,
  primera_vez real, ultima_vez real, comparado_en real,
  ml_n int, ml_mediana real, ml_p25 real, ml_url text,
  am_n int, am_mediana real, am_p25 real, am_url text,
  venta_ml real, venta_am real, util_ml real, util_am real,
  mejor text, utilidad real, roi real, ok int default 0, notificado int default 0
);
create table if not exists estado (k text primary key, v text);
"""


def abrir(ruta="reventa.db"):
    db = sqlite3.connect(ruta, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(ESQUEMA)
    return db


def estado(db, k, v):
    db.execute("insert or replace into estado values (?,?)", (k, str(v)))
    db.commit()


def ahora():
    return time.time()
