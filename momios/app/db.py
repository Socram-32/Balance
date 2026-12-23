"""Persistencia SQLite: una conexión por operación."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .proveedores.base import Descarga, MarcadorProveedor, ResultadoProveedor

ESQUEMA = """
CREATE TABLE IF NOT EXISTS meta(clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS eventos(
    id INTEGER PRIMARY KEY, externo TEXT NOT NULL UNIQUE, deporte TEXT NOT NULL,
    liga TEXT NOT NULL, inicio TEXT NOT NULL, local TEXT NOT NULL, visita TEXT NOT NULL,
    demo INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS momios(
    id INTEGER PRIMARY KEY, evento_id INTEGER NOT NULL, casa TEXT NOT NULL,
    mercado TEXT NOT NULL, linea REAL, seleccion TEXT NOT NULL, decimal REAL NOT NULL,
    capturado TEXT NOT NULL, manual INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS momios_clave ON momios(evento_id, mercado, seleccion, casa);
CREATE TABLE IF NOT EXISTS vistos(
    evento_id INTEGER NOT NULL, casa TEXT NOT NULL, mercado TEXT NOT NULL,
    linea_clave TEXT NOT NULL, linea REAL, seleccion TEXT NOT NULL, decimal REAL NOT NULL,
    visto TEXT NOT NULL, manual INTEGER NOT NULL, vigente INTEGER NOT NULL,
    PRIMARY KEY(evento_id, casa, mercado, linea_clave, seleccion));
CREATE TABLE IF NOT EXISTS casas(clave TEXT PRIMARY KEY, nombre TEXT NOT NULL, manual INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS resultados(
    liga TEXT NOT NULL, fecha TEXT NOT NULL, local TEXT NOT NULL, visita TEXT NOT NULL,
    goles_local INTEGER NOT NULL, goles_visita INTEGER NOT NULL,
    UNIQUE(liga, fecha, local, visita));
CREATE INDEX IF NOT EXISTS eventos_inicio ON eventos(inicio);
CREATE TABLE IF NOT EXISTS marcadores(
    evento_id INTEGER PRIMARY KEY, goles_local INTEGER NOT NULL, goles_visita INTEGER NOT NULL,
    minuto INTEGER, visto TEXT NOT NULL, finalizado INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS lesiones(
    evento_id INTEGER PRIMARY KEY, datos TEXT NOT NULL, visto TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS equipos(
    liga TEXT NOT NULL, nombre TEXT NOT NULL, escudo TEXT, PRIMARY KEY(liga, nombre));
-- Fases 2 y 3: solo tablas nuevas, así las bases existentes se abren sin cambios.
CREATE TABLE IF NOT EXISTS picks(
    id INTEGER PRIMARY KEY, metodo TEXT NOT NULL, evento_id INTEGER NOT NULL,
    mercado TEXT NOT NULL, linea_clave TEXT NOT NULL, linea REAL, seleccion TEXT NOT NULL,
    casa TEXT NOT NULL, decimal REAL NOT NULL, p REAL NOT NULL, ev REAL NOT NULL,
    registrado TEXT NOT NULL, p_cierre REAL, t_cierre TEXT,
    goles_local INTEGER, goles_visita INTEGER, fraccion REAL,
    UNIQUE(evento_id, mercado, linea_clave, seleccion, casa, metodo));
CREATE INDEX IF NOT EXISTS picks_metodo ON picks(metodo, registrado);
CREATE TABLE IF NOT EXISTS finales(
    evento_id INTEGER PRIMARY KEY, goles_local INTEGER NOT NULL, goles_visita INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS alertas(
    evento_id INTEGER NOT NULL, mercado TEXT NOT NULL, linea_clave TEXT NOT NULL,
    seleccion TEXT NOT NULL, casa TEXT NOT NULL, ev REAL NOT NULL, enviada TEXT NOT NULL,
    PRIMARY KEY(evento_id, mercado, linea_clave, seleccion, casa));
"""
TABLAS = (
    "eventos", "momios", "vistos", "casas", "resultados", "marcadores", "lesiones",
    "equipos", "picks", "finales", "alertas", "meta")


def _conectar(ruta: Path) -> sqlite3.Connection:
    con = sqlite3.connect(ruta, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    return con


@contextmanager
def conexion(ruta: Path, escritura: bool = False):
    """Una transacción completa: se confirma al salir o se revierte si hay error."""
    con = _conectar(ruta)
    try:
        con.execute("BEGIN IMMEDIATE" if escritura else "BEGIN")
        try:
            yield con
        except BaseException:
            con.execute("ROLLBACK")
            raise
        con.execute("COMMIT")
    finally:
        con.close()


def inicializar(ruta: Path, demo: bool) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    modo = "demo" if demo else "real"
    con = _conectar(ruta)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(ESQUEMA)
    finally:
        con.close()
    with conexion(ruta, escritura=True) as con:
        previo = leer_meta(con, "modo")
        if previo and previo != modo:
            raise RuntimeError(
                f"La base {ruta.name} es de modo {previo}; no se mezcla con datos de modo {modo}."
            )
        guardar_meta(con, "modo", modo)


def vaciar_demo(con: sqlite3.Connection) -> None:
    if leer_meta(con, "modo") != "demo":
        raise RuntimeError("Solo se puede regenerar una base demo.")
    for tabla in TABLAS:
        con.execute(f"DELETE FROM {tabla}")
    guardar_meta(con, "modo", "demo")


def leer_meta(con, clave: str) -> str | None:
    fila = con.execute("SELECT valor FROM meta WHERE clave=?", (clave,)).fetchone()
    return fila["valor"] if fila else None


def guardar_meta(con, clave: str, valor) -> None:
    con.execute(
        "INSERT OR REPLACE INTO meta VALUES(?,?)", (clave, None if valor is None else str(valor))
    )


def clave_linea(linea: float | None) -> str:
    return "" if linea is None else repr(float(linea))


def guardar_precio(con, evento_id, casa, mercado, linea, seleccion, decimal, momento, manual,
                   visto=None):
    """Actualiza el precio vigente; añade historial solo si el precio cambió."""
    linea = None if linea is None else float(linea) + 0.0  # -0.0 y 0.0 son la misma línea
    clave = (evento_id, casa, mercado, clave_linea(linea), seleccion)
    previo = con.execute(
        "SELECT decimal FROM vistos WHERE evento_id=? AND casa=? AND mercado=? "
        "AND linea_clave=? AND seleccion=?",
        clave,
    ).fetchone()
    if previo is None or previo["decimal"] != decimal:
        con.execute(
            "INSERT INTO momios(evento_id,casa,mercado,linea,seleccion,decimal,capturado,manual) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (evento_id, casa, mercado, linea, seleccion, decimal, momento, int(manual)),
        )
    con.execute(
        "INSERT OR REPLACE INTO vistos VALUES(?,?,?,?,?,?,?,?,?,1)",
        (*clave[:4], linea, seleccion, decimal, min(visto or momento, momento), int(manual)),
    )


def guardar_evento(con, e, demo: bool) -> None:
    """Inserta o actualiza un evento (de momios o de marcadores) por su id externo."""
    con.execute(
        "INSERT INTO eventos(externo,deporte,liga,inicio,local,visita,demo) "
        "VALUES(?,?,?,?,?,?,?) ON CONFLICT(externo) DO UPDATE SET deporte=excluded.deporte, "
        "liga=excluded.liga, inicio=excluded.inicio, local=excluded.local, visita=excluded.visita",
        (e.externo, e.deporte, e.liga, e.inicio, e.local, e.visita, int(demo)),
    )


def guardar_marcadores(
    con, marcadores: list[MarcadorProveedor], deportes, momento: str, demo: bool
) -> None:
    """Aplica una consulta de marcadores de los deportes indicados."""
    recibidos = set()
    for m in marcadores:
        if m.inicio > momento:
            continue
        guardar_evento(con, m, demo)
        evento_id = con.execute("SELECT id FROM eventos WHERE externo=?", (m.externo,)).fetchone()[0]
        recibidos.add(evento_id)
        if m.goles_local is not None:
            con.execute(
                "INSERT OR REPLACE INTO marcadores VALUES(?,?,?,?,?,?)",
                (evento_id, m.goles_local, m.goles_visita, m.minuto, m.visto, int(m.finalizado)),
            )
        elif m.finalizado:
            con.execute("UPDATE marcadores SET finalizado=1 WHERE evento_id=?", (evento_id,))
    # Un partido que el proveedor ya no lista dejó de estar en vivo.
    for deporte in deportes:
        previos = con.execute(
            "SELECT m.evento_id FROM marcadores m JOIN eventos e ON e.id=m.evento_id "
            "WHERE e.deporte=? AND m.finalizado=0", (deporte,),
        ).fetchall()
        con.executemany(
            "DELETE FROM marcadores WHERE evento_id=?",
            [(f[0],) for f in previos if f[0] not in recibidos],
        )


def guardar_finales(con, marcadores: list[MarcadorProveedor]) -> None:
    """Solo marcadores terminados y completos de eventos conocidos; nunca uno parcial."""
    con.executemany(
        "INSERT OR REPLACE INTO finales SELECT id,?,? FROM eventos WHERE externo=?",
        [(m.goles_local, m.goles_visita, m.externo) for m in marcadores
         if m.finalizado and m.goles_local is not None and m.goles_visita is not None],
    )


def guardar_descarga(con, descarga: Descarga, deportes, momento: str, demo: bool) -> tuple[int, int]:
    """Aplica una consulta completa. Devuelve (eventos, momios) recibidos y guardados."""
    # Lo que no venga en esta consulta deja de estar vigente. Lo manual no se toca.
    for deporte in deportes:
        con.execute(
            "UPDATE vistos SET vigente=0 WHERE manual=0 AND evento_id IN "
            "(SELECT id FROM eventos WHERE deporte=?)",
            (deporte,),
        )
    for clave, nombre in descarga.casas.items():
        con.execute("INSERT OR REPLACE INTO casas VALUES(?,?,0)", (clave, nombre))
    momios = 0
    for e in descarga.eventos:
        guardar_evento(con, e, demo)
        if e.inicio <= momento:  # los precios en vivo no entran al historial previo
            continue
        evento_id = con.execute("SELECT id FROM eventos WHERE externo=?", (e.externo,)).fetchone()[0]
        for p in e.precios:
            guardar_precio(
                con, evento_id, p.casa, p.mercado, p.linea, p.seleccion, p.decimal, momento, False,
                visto=p.visto,
            )
            momios += 1
    return len(descarga.eventos), momios


def guardar_equipos(con, liga: str, equipos: list[tuple[str, str | None]]) -> None:
    """Nombres vistos en API-Football; un escudo ausente no borra el que ya había."""
    con.executemany(
        "INSERT INTO equipos VALUES(?,?,?) ON CONFLICT(liga, nombre) "
        "DO UPDATE SET escudo=COALESCE(excluded.escudo, escudo)",
        [(liga, nombre, escudo) for nombre, escudo in equipos],
    )


def guardar_resultados(con, deporte: str, resultados: list[ResultadoProveedor]) -> None:
    """Sustituye los resultados del deporte por los recién descargados."""
    con.execute("DELETE FROM resultados WHERE liga=?", (deporte,))
    con.executemany(
        "INSERT OR REPLACE INTO resultados VALUES(?,?,?,?,?,?)",
        [(r.liga, r.fecha, r.local, r.visita, r.goles_local, r.goles_visita) for r in resultados],
    )
    guardar_equipos(
        con, deporte,
        [(r.local, r.escudo_local) for r in resultados]
        + [(r.visita, r.escudo_visita) for r in resultados],
    )
