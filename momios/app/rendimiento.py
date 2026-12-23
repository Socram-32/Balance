"""Cifras de validación: CLV, ROI, calibración y veredicto. Sin E/S."""

import math
from datetime import datetime, timedelta

from .core.liquidar import ganancia
from .cruce import nombres_de

MINUTOS_CIERRE_FIABLE = 60
MINUTOS_ANTES_DEL_CIERRE = 30
PARTIDOS_MINIMOS = 50
PICKS_LISTADOS = 200
TRAMOS = 5


def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def _clv(fila, momento: str) -> float | None:
    """Solo de partidos ya iniciados con cierre a 60 min o menos del inicio vigente."""
    if fila["p_cierre"] is None or fila["inicio"] > momento:
        return None
    antelacion = _instante(fila["inicio"]) - _instante(fila["t_cierre"])
    if not timedelta(0) <= antelacion <= timedelta(minutes=MINUTOS_CIERRE_FIABLE):
        return None
    # Detectado con el mismo precio del cierre, el CLV sería el propio EV: siempre
    # positivo por definición. Solo cuenta si la línea tuvo tiempo de moverse.
    previo = _instante(fila["t_cierre"]) - _instante(fila["registrado"])
    if previo < timedelta(minutes=MINUTOS_ANTES_DEL_CIERRE):
        return None
    return fila["decimal"] * fila["p_cierre"] - 1


def _media(valores: list) -> float | None:
    return math.fsum(valores) / len(valores) if valores else None


def _resultado(fraccion: float | None) -> str | None:
    nombres = {1: "ganado", 0.5: "medio_ganado", 0: "devuelto", -0.5: "medio_perdido",
               -1: "perdido"}
    return None if fraccion is None else nombres[fraccion]


def veredicto(por_partido: list[float]) -> dict:
    """Intervalo de 95% del CLV medio entre partidos (no entre picks)."""
    n = len(por_partido)
    if n < PARTIDOS_MINIMOS:
        return {"nivel": "insuficiente", "texto":
                f"Todavía no hay muestra suficiente: {n} de {PARTIDOS_MINIMOS} partidos con "
                "línea de cierre."}
    media = _media(por_partido)
    varianza = math.fsum((x - media) ** 2 for x in por_partido) / (n - 1)
    margen = 1.96 * math.sqrt(varianza / n)
    if media - margen > 0:
        return {"nivel": "favorable", "texto":
                "Los momios tomados han sido mejores que el precio justo al cierre. "
                "Es una buena señal, no una garantía de ganancias."}
    if media + margen < 0:
        return {"nivel": "desfavorable", "texto":
                "Los momios tomados han sido peores que el precio justo al cierre. "
                "Con estos datos no conviene seguir este método."}
    return {"nivel": "neutral", "texto":
            "No se distingue del azar: los momios tomados no han sido claramente mejores ni "
            "peores que el precio justo al cierre."}


def _calibracion(filas) -> list[dict]:
    """Probabilidad estimada contra acierto real; sin devoluciones ni medios."""
    tramos = [[] for _ in range(TRAMOS)]
    for f in filas:
        if f["fraccion"] in (1, -1):
            tramos[min(int(f["p"] * TRAMOS), TRAMOS - 1)].append((f["p"], f["fraccion"] == 1))
    return [
        {"desde": i / TRAMOS, "hasta": (i + 1) / TRAMOS, "n": len(t),
         "p_media": _media([p for p, _ in t]), "acierto": sum(a for _, a in t) / len(t)}
        for i, t in enumerate(tramos) if t
    ]


def calcular(filas: list, momento: str, escudos) -> dict:
    """`filas`: picks de un método unidos a su partido, del más reciente al más antiguo."""
    clvs = [_clv(f, momento) for f in filas]
    validos = [c for c in clvs if c is not None]
    por_partido: dict[int, list] = {}
    for f, clv in zip(filas, clvs):
        if clv is not None:
            por_partido.setdefault(f["evento_id"], []).append(clv)

    liquidadas = [f for f in filas if f["fraccion"] is not None]
    unidades = (math.fsum(ganancia(f["fraccion"], f["decimal"]) for f in liquidadas)
                if liquidadas else None)
    resumen = {
        "picks": len(filas),
        "partidos": len({f["evento_id"] for f in filas}),
        "con_cierre": len(validos),
        "clv_promedio": _media(validos),
        "clv_positivos": sum(c > 0 for c in validos) / len(validos) if validos else None,
        "liquidados": len(liquidadas),
        "partidos_liquidados": len({f["evento_id"] for f in liquidadas}),
        "pendientes": len(filas) - len(liquidadas),
        "ganados": sum(f["fraccion"] > 0 for f in liquidadas),
        "perdidos": sum(f["fraccion"] < 0 for f in liquidadas),
        "devueltos": sum(f["fraccion"] == 0 for f in liquidadas),
        "unidades": unidades,
        "roi": unidades / len(liquidadas) if liquidadas else None,
        "ev_promedio": _media([f["ev"] for f in liquidadas]),
    }

    lista = []
    for f, clv in zip(filas[:PICKS_LISTADOS], clvs):
        fraccion = f["fraccion"]
        lista.append({
            "evento_id": f["evento_id"],
            **{k: f[k] for k in ("liga", "inicio", "local", "visita")},
            "escudos": escudos.de_partido(f["deporte"], f["local"], f["visita"]),
            **{k: f[k] for k in ("mercado", "linea", "seleccion")},
            "seleccion_nombre": nombres_de(f, f["mercado"], f["linea"])[f["seleccion"]],
            **{k: f[k] for k in ("casa", "decimal", "p", "ev", "registrado")},
            "clv": clv,
            "resultado": _resultado(fraccion),
            "ganancia": None if fraccion is None else ganancia(fraccion, f["decimal"]),
        })
    return {
        "resumen": resumen,
        "veredicto": veredicto([_media(v) for v in por_partido.values()]),
        "calibracion": _calibracion(filas),
        "picks": lista,
    }
