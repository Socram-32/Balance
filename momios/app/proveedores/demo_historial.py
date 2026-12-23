"""Historial ficticio y determinista de picks para la pantalla de rendimiento en demo."""

import random
from datetime import datetime, timedelta

from ..core.liquidar import liquidar
from .base import EventoProveedor, a_iso
from .demo import EQUIPOS, FUTBOL, FUTBOL_SUR, NOMBRES_DEPORTES

PARTIDOS = 70
# metodo: (fracción de partidos con pick, CLV medio, dispersión del CLV, casa)
METODOS = {
    "sharp": (0.93, 0.024, 0.030, "betsson"),
    "poisson": (0.90, 0.000, 0.050, "draftkings"),
    "ponderado": (0.88, -0.038, 0.045, "bet365"),
}
MERCADOS = [
    ("h2h", None, "local"), ("h2h", None, "visita"), ("totales", 2.5, "mas"),
    ("h2h", None, "local"), ("handicap", -0.75, "local"), ("totales", 2.0, "menos"),
    ("h2h", None, "visita"), ("ambos", None, "si"), ("totales", 2.25, "mas"),
    ("handicap", 0.5, "visita"), ("h2h", None, "empate"),
]


def _marcador(azar: random.Random, mercado, linea, seleccion, p: float) -> tuple[int, int]:
    """Un marcador en el que la selección gana con probabilidad cercana a `p`."""
    def goles():
        return azar.choices(range(5), weights=(25, 33, 24, 12, 6))[0]

    gana = azar.random() < p
    exacto = linea is None or linea % 1 == 0.5
    while True:
        marcador = goles(), goles()
        # Las líneas enteras o de cuarto salen libres para que haya medios y devoluciones.
        if not exacto or (liquidar(mercado, linea, seleccion, *marcador) > 0) == gana:
            return marcador


def historial_de_picks(momento: datetime) -> list[dict]:
    azar = random.Random(23)
    salida = []
    for i in range(PARTIDOS):
        liga = (FUTBOL, FUTBOL_SUR)[i % 2]
        local, visita = azar.sample(EQUIPOS[liga], 2)
        inicio = momento - timedelta(hours=30 + 9 * (PARTIDOS - 1 - i))
        mercado, linea, seleccion = MERCADOS[i % len(MERCADOS)]
        p_cierre = azar.uniform(0.22, 0.34) if seleccion == "empate" else azar.uniform(0.34, 0.66)
        # Unos pocos cierres quedan lejos del inicio y no cuentan para el CLV.
        t_cierre = a_iso(inicio - timedelta(minutes=180 if i % 17 == 5 else 10))
        picks = []
        for metodo, (cobertura, media, dispersion, casa) in METODOS.items():
            if azar.random() > cobertura:
                continue
            decimal = round((1 + azar.gauss(media, dispersion)) / p_cierre, 3)
            ev = azar.uniform(0.022, 0.085)
            p = (1 + ev) / decimal
            picks.append((
                metodo, mercado, linea, seleccion, casa, decimal, p, ev,
                a_iso(inicio - timedelta(hours=20)),
            ))
        salida.append({
            "evento": EventoProveedor(
                f"demo-hist-{i}", liga, NOMBRES_DEPORTES[liga], a_iso(inicio), local, visita),
            "picks": picks,
            "cierres": [(p_cierre, t_cierre, mercado, linea, seleccion)],
            "marcador": _marcador(azar, mercado, linea, seleccion, p_cierre),
        })
    return salida
