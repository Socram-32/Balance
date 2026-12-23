"""Registro de picks: primera aparición, línea de cierre y liquidación.

Todas las funciones reciben una conexión abierta y no hacen red. Lo registrado
(momio, probabilidad, EV y momento) nunca se reescribe ni se borra.
"""

from datetime import datetime, timedelta

from . import db
from .core.liquidar import liquidar
from .cruce import Modelos

METODOS = ("sharp", "poisson", "ponderado")
HORAS_CRUCE = 12


def insertar(con, filas: list[tuple]) -> None:
    """(metodo, evento_id, mercado, linea, seleccion, casa, decimal, p, ev, registrado)."""
    con.executemany(
        "INSERT OR IGNORE INTO picks(metodo,evento_id,mercado,linea_clave,linea,seleccion,casa,"
        "decimal,p,ev,registrado) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        [(f[0], f[1], f[2], db.clave_linea(f[3]), *f[3:]) for f in filas],
    )


def guardar_cierres(con, filas: list[tuple]) -> None:
    """(p_cierre, t_cierre, evento_id, mercado, linea, seleccion) en los picks abiertos."""
    con.executemany(
        "UPDATE picks SET p_cierre=?, t_cierre=? WHERE fraccion IS NULL AND evento_id=? "
        "AND mercado=? AND linea_clave=? AND seleccion=?",
        [(*f[:4], db.clave_linea(f[4]), f[5]) for f in filas],
    )


def registrar(con, analisis: list[tuple], momento: str, ev_minimo: float) -> None:
    """Anota cada apuesta con valor de los tres métodos; las ya anotadas se ignoran."""
    filas = []
    for e, mercados in analisis:
        if e["inicio"] <= momento:
            continue
        for m in mercados:
            probabilidades = {s["clave"]: s for s in m["selecciones"]}
            for c in m["casas"]:
                for seleccion, momio in c["momios"].items():
                    for metodo in METODOS:
                        ev = momio[f"ev_{metodo}"]
                        if ev is not None and ev > 0 and ev >= ev_minimo:
                            filas.append((
                                metodo, e["id"], m["mercado"], m["linea"], seleccion, c["casa"],
                                momio["decimal"], probabilidades[seleccion][f"p_{metodo}"], ev,
                                momento,
                            ))
    insertar(con, filas)


def cerrar(con, analisis: list[tuple], momento: str, casa_sharp: str) -> None:
    """Guarda el precio justo de la sharp mientras el partido no haya empezado."""
    abiertos = {f[0] for f in con.execute(
        "SELECT DISTINCT evento_id FROM picks WHERE fraccion IS NULL")}
    filas = []
    for e, mercados in analisis:
        if e["inicio"] <= momento or e["id"] not in abiertos:
            continue
        for m in mercados:
            sharp = next((c for c in m["casas"] if c["casa"] == casa_sharp), None)
            if sharp is None or any(s["p_sharp"] is None for s in m["selecciones"]):
                continue
            # La hora del cierre es la última vez que se vio el precio de la sharp.
            filas += [
                (s["p_sharp"], sharp["visto"], e["id"], m["mercado"], m["linea"], s["clave"])
                for s in m["selecciones"]
            ]
    guardar_cierres(con, filas)


def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def _marcador_api(modelos: Modelos, evento) -> tuple[int, int] | None:
    """Resultado de API-Football del mismo cruce a 12 h o menos del inicio."""
    equipos = modelos.cruce(evento["deporte"], evento["local"], evento["visita"])
    if equipos is None:
        return None
    inicio, margen = _instante(evento["inicio"]), timedelta(hours=HORAS_CRUCE)
    hallados = {
        (r.goles_local, r.goles_visita) for r in modelos.resultados(evento["deporte"])
        if (r.local, r.visita) == equipos and abs(_instante(r.fecha) - inicio) <= margen
    }
    return hallados.pop() if len(hallados) == 1 else None


def liquidar_pendientes(con, momento: str, alias: dict) -> None:
    """Liquida lo que tenga marcador final; sin marcador sigue pendiente."""
    eventos = con.execute(
        "SELECT * FROM eventos WHERE inicio<=? AND id IN "
        "(SELECT evento_id FROM picks WHERE fraccion IS NULL)", (momento,),
    ).fetchall()
    if not eventos:
        return
    ligas = sorted({e["deporte"] for e in eventos if e["deporte"].startswith("soccer")})
    marcas = ",".join("?" * len(ligas))
    modelos = Modelos(
        con.execute(f"SELECT * FROM resultados WHERE liga IN ({marcas}) ORDER BY fecha", ligas),
        alias,
    )
    for e in eventos:
        futbol = e["deporte"].startswith("soccer")
        marcador = _marcador_api(modelos, e) if futbol else None
        if marcador is None:
            fila = con.execute(
                "SELECT goles_local, goles_visita FROM finales WHERE evento_id=?", (e["id"],)
            ).fetchone()
            marcador = None if fila is None else (fila[0], fila[1])
        if marcador is None:
            continue
        empate = futbol or con.execute(
            "SELECT 1 FROM vistos WHERE evento_id=? AND seleccion='empate' LIMIT 1", (e["id"],)
        ).fetchone() is not None
        liquidados = []
        for p in con.execute(
            "SELECT id, mercado, linea, seleccion FROM picks "
            "WHERE evento_id=? AND fraccion IS NULL", (e["id"],),
        ):
            try:
                fraccion = liquidar(p["mercado"], p["linea"], p["seleccion"], *marcador,
                                    empate=empate)
            except ValueError:
                continue
            liquidados.append((*marcador, fraccion, p["id"]))
        con.executemany(
            "UPDATE picks SET goles_local=?, goles_visita=?, fraccion=? WHERE id=?", liquidados
        )


def deportes_pendientes(con, desde: str, hasta: str) -> list[str]:
    """Deportes con picks sin liquidar de partidos iniciados en ese intervalo."""
    return [f[0] for f in con.execute(
        "SELECT DISTINCT e.deporte FROM picks p JOIN eventos e ON e.id=p.evento_id "
        "WHERE p.fraccion IS NULL AND e.inicio>=? AND e.inicio<=? ORDER BY e.deporte",
        (desde, hasta),
    )]


def leer(con, metodo: str) -> list:
    """Picks de un método con su partido, del más reciente al más antiguo."""
    return con.execute(
        "SELECT p.*, e.deporte, e.liga, e.inicio, e.local, e.visita FROM picks p "
        "JOIN eventos e ON e.id=p.evento_id WHERE p.metodo=? "
        "ORDER BY p.registrado DESC, p.id DESC", (metodo,),
    ).fetchall()


def sembrar(con, historia: list[dict], momento: str, alias: dict) -> None:
    """Historial ficticio de la demo: pasa por las mismas funciones que los datos reales."""
    for partido in historia:
        evento = partido["evento"]
        db.guardar_evento(con, evento, True)
        evento_id = con.execute(
            "SELECT id FROM eventos WHERE externo=?", (evento.externo,)
        ).fetchone()[0]
        insertar(con, [(p[0], evento_id, *p[1:]) for p in partido["picks"]])
        guardar_cierres(con, [(c[0], c[1], evento_id, *c[2:]) for c in partido["cierres"]])
        con.execute(
            "INSERT OR REPLACE INTO finales VALUES(?,?,?)", (evento_id, *partido["marcador"])
        )
    liquidar_pendientes(con, momento, alias)
