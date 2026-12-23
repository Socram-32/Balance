"""Datos ficticios y deterministas, relativos a la hora de arranque."""

import random
from datetime import datetime, timedelta

from ..core.modelos import Resultado, fuerzas, poisson, poisson_totales
from .base import Descarga, EventoProveedor, Precio, ResultadoProveedor, a_iso

FUTBOL = "soccer_demo_mx"
BALONCESTO = "basketball_demo"
NOMBRES_DEPORTES = {FUTBOL: "Liga Demo MX", BALONCESTO: "Baloncesto Demo"}

EQUIPOS_FUTBOL = [
    "Halcones de Arroyo", "Toros del Valle", "Atlético Cantera", "Mineros de Plata",
    "Jaguares del Sur", "Real Salinas", "Coyotes Norteños", "Deportivo Marea",
    "Búhos de la Sierra", "Lobos de Obsidiana", "Cometas Unidos", "Venados de Roble",
]
PARTIDOS_BALONCESTO = [  # local, visita, p_local, línea de puntos
    ("Cóndores Urbanos", "Tiburones Bahía", 0.58, 218.5),
    ("Rayos del Centro", "Osos Boreales", 0.47, 224.5),
    ("Panteras Neón", "Zorros del Puerto", 0.66, 209.5),
    ("Gigantes de Cobre", "Águilas Doradas", 0.39, 231.5),
]
CASAS = {  # clave: (nombre, margen)
    "pinnacle": ("Pinnacle", 0.025),
    "bet365": ("bet365", 0.060),
    "betsson": ("Betsson", 0.070),
    "draftkings": ("DraftKings", 0.055),
    "fanduel": ("FanDuel", 0.058),
    "bwin": ("bwin", 0.075),
    "betway": ("Betway", 0.065),
}
# (partido, casa, selección) -> EV frente a la sharp en el mercado h2h.
# Solo estos precios superan a la línea justa; el resto de partidos no tiene valor.
OFERTAS = {
    (0, "betsson", "local"): 0.07,
    (2, "draftkings", "visita"): 0.09,
    (6, "fanduel", "local"): 0.04,  # con el siguiente forma un arbitraje
    (6, "betway", "visita"): 0.04,
}
HORAS_HISTORIAL = 48
PASO_HORAS = 4


class Demo:
    def __init__(self, momento: datetime):
        self.momento = momento
        self.resultados = self._resultados()
        self.partidos = self._partidos()

    def _resultados(self) -> list[ResultadoProveedor]:
        azar = random.Random(7)
        fuerza = {e: (azar.uniform(0.8, 1.9), azar.uniform(0.7, 1.4)) for e in EQUIPOS_FUTBOL}

        def goles(media: float) -> int:
            return sum(azar.random() < media / 8 for _ in range(8))

        cruces = [(a, b) for a in EQUIPOS_FUTBOL for b in EQUIPOS_FUTBOL if a != b]
        azar.shuffle(cruces)
        return [
            ResultadoProveedor(
                FUTBOL,
                a_iso(self.momento - timedelta(days=len(cruces) - i + 1)),
                local,
                visita,
                goles(fuerza[local][0] * fuerza[visita][1] * 1.15),
                goles(fuerza[visita][0] * fuerza[local][1] * 0.9),
            )
            for i, (local, visita) in enumerate(cruces)
        ]

    def _partidos(self) -> list[tuple]:
        """(deporte, local, visita, inicio, [(mercado, línea, {selección: p})])."""
        base = [
            Resultado(r.fecha, r.local, r.visita, r.goles_local, r.goles_visita)
            for r in self.resultados
        ]
        partidos = []
        for i in range(6):
            local, visita = EQUIPOS_FUTBOL[2 * i], EQUIPOS_FUTBOL[2 * i + 1]
            lambdas = fuerzas(base, local, visita)
            partidos.append((FUTBOL, local, visita, [
                ("h2h", None, poisson(*lambdas)),
                ("totales", 2.5, poisson_totales(*lambdas, 2.5)),
            ]))
        for local, visita, p, linea in PARTIDOS_BALONCESTO:
            partidos.append((BALONCESTO, local, visita, [
                ("h2h", None, {"local": p, "visita": 1 - p}),
                ("totales", linea, {"mas": 0.5, "menos": 0.5}),
            ]))
        return [
            (deporte, local, visita, a_iso(self.momento + timedelta(hours=8 + 7 * i)), mercados)
            for i, (deporte, local, visita, mercados) in enumerate(partidos)
        ]

    def instantanea(self, horas_atras: int = 0) -> Descarga:
        eventos = []
        for i, (deporte, local, visita, inicio, mercados) in enumerate(self.partidos):
            precios = []
            for casa, (_, margen) in CASAS.items():
                for mercado, linea, probabilidades in mercados:
                    for seleccion, p in probabilidades.items():
                        oferta = OFERTAS.get((i, casa, seleccion)) if mercado == "h2h" else None
                        final = (1 + oferta) / p if oferta else 1 / (p * (1 + margen))
                        precios.append(Precio(
                            casa, mercado, linea, seleccion,
                            self._mover(final, f"{i}{casa}{mercado}{seleccion}", horas_atras),
                        ))
            eventos.append(EventoProveedor(
                f"demo-{i}", deporte, NOMBRES_DEPORTES[deporte], inicio, local, visita,
                tuple(precios),
            ))
        return Descarga(eventos, {clave: nombre for clave, (nombre, _) in CASAS.items()})

    @staticmethod
    def _mover(final: float, semilla: str, horas_atras: int) -> float:
        if horas_atras:
            azar = random.Random(f"{semilla}-{horas_atras}")
            deriva = random.Random(semilla).uniform(-0.08, 0.08)
            final *= 1 + deriva * horas_atras / HORAS_HISTORIAL + azar.choice((-0.01, 0, 0, 0.01))
        return max(1.01, round(final, 3))

    def historial(self):
        """Instantáneas de la más antigua a la actual."""
        for horas in range(HORAS_HISTORIAL, -1, -PASO_HORAS):
            yield self.momento - timedelta(hours=horas), self.instantanea(horas)
