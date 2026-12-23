"""Datos ficticios y deterministas, relativos a la hora de arranque."""

import random
from datetime import datetime, timedelta

from ..core.modelos import (
    Resultado, fuerzas, poisson, poisson_ambos, poisson_handicap, poisson_totales,
)
from .base import (
    Descarga, EventoProveedor, MarcadorProveedor, Precio, ResultadoProveedor, a_iso,
)

FUTBOL = "soccer_demo_mx"
FUTBOL_SUR = "soccer_demo_sur"
BALONCESTO = "basketball_demo"
AMERICANO = "americanfootball_demo"
BEISBOL = "baseball_demo"
NOMBRES_DEPORTES = {
    FUTBOL: "Liga Demo MX",
    FUTBOL_SUR: "Liga Demo Sur",
    BALONCESTO: "Baloncesto Demo",
    AMERICANO: "Americano Demo",
    BEISBOL: "Béisbol Demo",
}

EQUIPOS = {
    FUTBOL: [
        "Halcones de Arroyo", "Toros del Valle", "Atlético Cantera", "Mineros de Plata",
        "Jaguares del Sur", "Real Salinas", "Coyotes Norteños", "Deportivo Marea",
        "Búhos de la Sierra", "Lobos de Obsidiana", "Cometas Unidos", "Venados de Roble",
    ],
    FUTBOL_SUR: [
        "Pumas del Faro", "Delfines de Coral", "Sporting Ceniza", "Armadillos Rojos",
        "Tucanes de Niebla", "Unión Pedernal", "Caimanes del Estero", "Alacranes de Duna",
        "Cóndor Austral", "Ferroviarios del Llano",
    ],
    BALONCESTO: [
        "Cóndores Urbanos", "Tiburones Bahía", "Rayos del Centro", "Osos Boreales",
        "Panteras Neón", "Zorros del Puerto", "Gigantes de Cobre", "Águilas Doradas",
    ],
    AMERICANO: [
        "Bisontes de Acero", "Centellas del Norte", "Gladiadores del Lago", "Cuervos de Ámbar",
        "Rinos de Cantera", "Vikingos del Desierto", "Linces Escarlata", "Truenos de la Costa",
    ],
    BEISBOL: [
        "Cardos de Valle Alto", "Marlines de Cobalto", "Tejones del Molino", "Faroleros de Puerto",
        "Gavilanes de Arena", "Castores del Río", "Cigarras del Sol", "Búfalos de Granito",
    ],
}
# Horas desde el arranque de cada próximo partido: repartidos en seis días.
HORARIOS = [
    0.7, 2, 3, 5, 7, 9, 11, 22, 24, 26, 28, 30, 32, 46, 48, 50, 52, 54,
    70, 72, 74, 76, 94, 96, 98, 100, 118, 120, 122,
]
# Partidos por liga, en el orden en que se van alternando.
CUPOS = {FUTBOL: 8, FUTBOL_SUR: 6, BALONCESTO: 6, AMERICANO: 4, BEISBOL: 5}
TOTAL_BASE = {BALONCESTO: 214.5, AMERICANO: 41.5, BEISBOL: 7.5}
VENTAJA_BASE = {BALONCESTO: 4.5, AMERICANO: 3.5, BEISBOL: 1.5}
PUNTOS = {BALONCESTO: (108, 10), AMERICANO: (22, 8), BEISBOL: (4.5, 2)}  # media, desviación
# (liga, local, visita, minutos jugados al arrancar, minuto visible, goles local, goles visita)
EN_VIVO = [
    (FUTBOL, 8, 11, 34, 34, 1, 0),
    (BALONCESTO, 6, 1, 55, None, 58, 61),
    (FUTBOL_SUR, 2, 7, 82, 67, 1, 2),
]
MINUTOS_MAX = 90

CASAS = {  # clave: (nombre, margen)
    "pinnacle": ("Pinnacle", 0.025),
    "bet365": ("bet365", 0.060),
    "betsson": ("Betsson", 0.070),
    "draftkings": ("DraftKings", 0.055),
    "fanduel": ("FanDuel", 0.058),
    "bwin": ("bwin", 0.075),
    "betway": ("Betway", 0.065),
}
# Los únicos precios que superan a la línea justa (cinco sueltos o por pares):
# (liga, número de partido en la liga, casa, mercado, selección o None = la menos
# probable, EV frente a la sharp). Los pequeños no alcanzan a formar arbitraje.
OFERTAS = [
    (FUTBOL, 2, "betsson", "h2h", None, 0.05),
    (FUTBOL, 4, "draftkings", "h2h", None, 0.05),
    (FUTBOL_SUR, 3, "bet365", "h2h", None, 0.04),
    (BALONCESTO, 3, "bwin", "totales", "mas", 0.022),
    (BEISBOL, 2, "fanduel", "h2h", "local", 0.035),  # con la siguiente forma un arbitraje
    (BEISBOL, 2, "betway", "h2h", "visita", 0.035),
]
# Bajas inventadas: (liga, número de partido) -> (local, visita).
LESIONES = {
    (FUTBOL, 0): ([("Bruno Ledesma", "Molestia en la rodilla")], []),
    (FUTBOL, 2): ([], [("Iván Cordero", "Suspensión por tarjetas"),
                       ("Tadeo Villar", "Desgarre muscular")]),
    (FUTBOL_SUR, 1): ([("Simón Arrieta", "Esguince de tobillo (duda)")], []),
}
HORAS_HISTORIAL = 48
PASO_HORAS = 4


class Demo:
    def __init__(self, momento: datetime):
        self.momento = momento
        self.resultados = self._resultados()
        self.partidos = self._partidos()

    def _resultados(self) -> list[ResultadoProveedor]:
        salida = []
        for numero, (liga, equipos) in enumerate(EQUIPOS.items()):
            azar = random.Random(7 + numero)
            fuerza = {e: (azar.uniform(0.8, 1.9), azar.uniform(0.7, 1.4)) for e in equipos}

            def goles(media: float) -> int:
                return sum(azar.random() < media / 8 for _ in range(8))

            cruces = [(a, b) for a in equipos for b in equipos if a != b]
            azar.shuffle(cruces)
            for i, (local, visita) in enumerate(cruces):
                if liga in PUNTOS:
                    media, desvio = PUNTOS[liga]
                    a = max(0, round(azar.gauss(media, desvio)))
                    b = max(0, round(azar.gauss(media, desvio)))
                    a += a == b  # sin empates
                else:
                    a = goles(fuerza[local][0] * fuerza[visita][1] * 1.15)
                    b = goles(fuerza[visita][0] * fuerza[local][1] * 0.9)
                fecha = a_iso(self.momento - timedelta(days=len(cruces) - i + 1))
                salida.append(ResultadoProveedor(liga, fecha, local, visita, a, b))
        return salida

    def _mercados(self, liga: str, local: str, visita: str, azar: random.Random) -> list[tuple]:
        """[(mercado, línea, {selección: probabilidad})]."""
        if liga in PUNTOS:
            p = azar.uniform(0.36, 0.64)
            ventaja = VENTAJA_BASE[liga]
            return [
                ("h2h", None, {"local": p, "visita": 1 - p}),
                ("totales", TOTAL_BASE[liga] + azar.randrange(4), {"mas": 0.5, "menos": 0.5}),
                ("handicap", -ventaja if p >= 0.5 else ventaja, {"local": 0.5, "visita": 0.5}),
            ]
        base = [
            Resultado(r.fecha, r.local, r.visita, r.goles_local, r.goles_visita)
            for r in self.resultados if r.liga == liga
        ]
        lambdas = fuerzas(base, local, visita)
        h2h = poisson(*lambdas)
        linea = -0.5 if h2h["local"] >= h2h["visita"] else 0.5
        return [
            ("h2h", None, h2h),
            ("totales", 2.5, poisson_totales(*lambdas, 2.5)),
            ("handicap", linea, poisson_handicap(*lambdas, linea)),
            ("ambos", None, poisson_ambos(*lambdas)),
        ]

    def _partidos(self) -> list[tuple]:
        """(externo, liga, número, local, visita, inicio, mercados)."""
        azar = random.Random(11)
        turnos = [
            (liga, n) for n in range(max(CUPOS.values()))
            for liga, cupo in CUPOS.items() if n < cupo
        ]
        partidos = []
        for i, ((liga, n), horas) in enumerate(zip(turnos, HORARIOS, strict=True)):
            equipos = EQUIPOS[liga]
            vuelta, puesto = divmod(n, len(equipos) // 2)
            local = equipos[2 * puesto]
            visita = equipos[(2 * puesto + 1 + 2 * vuelta) % len(equipos)]
            partidos.append((
                f"demo-{i}", liga, n, local, visita,
                a_iso(self.momento + timedelta(hours=horas)),
                self._mercados(liga, local, visita, azar),
            ))
        for i, (liga, a, b, jugados, *_) in enumerate(EN_VIVO):
            local, visita = EQUIPOS[liga][a], EQUIPOS[liga][b]
            partidos.append((
                f"demo-vivo-{i}", liga, None, local, visita,
                a_iso(self.momento - timedelta(minutes=jugados)),
                self._mercados(liga, local, visita, azar),
            ))
        return partidos

    def instantanea(self, horas_atras: int = 0) -> Descarga:
        eventos = []
        for externo, liga, n, local, visita, inicio, mercados in self.partidos:
            ofertas = {
                (casa, mercado, seleccion): ev
                for de, numero, casa, mercado, seleccion, ev in OFERTAS
                if (de, numero) == (liga, n)
            }
            precios = []
            for casa, (_, margen) in CASAS.items():
                for mercado, linea, probabilidades in mercados:
                    menor = min(probabilidades, key=probabilidades.get)
                    for seleccion, p in probabilidades.items():
                        oferta = ofertas.get((casa, mercado, seleccion))
                        if oferta is None and seleccion == menor:
                            oferta = ofertas.get((casa, mercado, None))
                        final = (1 + oferta) / p if oferta else 1 / (p * (1 + margen))
                        precios.append(Precio(
                            casa, mercado, linea, seleccion,
                            self._mover(final, f"{externo}{casa}{mercado}{seleccion}", horas_atras),
                        ))
            eventos.append(EventoProveedor(
                externo, liga, NOMBRES_DEPORTES[liga], inicio, local, visita, tuple(precios)
            ))
        return Descarga(eventos, {clave: nombre for clave, (nombre, _) in CASAS.items()})

    def marcadores(self, momento: datetime) -> list[MarcadorProveedor]:
        """Se fechan con la hora de la consulta para que la demo no caduque."""
        transcurridos = max(0, int((momento - self.momento).total_seconds() // 60))
        salida = []
        vivos = [p for p in self.partidos if p[2] is None]
        for (externo, liga, _, local, visita, inicio, _), datos in zip(vivos, EN_VIVO, strict=True):
            minuto, goles_local, goles_visita = datos[4:]
            salida.append(MarcadorProveedor(
                externo, liga, NOMBRES_DEPORTES[liga], inicio, local, visita,
                goles_local, goles_visita, a_iso(momento),
                minuto=None if minuto is None else min(MINUTOS_MAX, minuto + transcurridos),
            ))
        return salida

    def lesiones(self) -> dict[str, dict]:
        """externo -> bajas, solo para fútbol; el resto queda sin datos."""
        salida = {}
        for externo, liga, n, *_ in self.partidos:
            if liga in PUNTOS:
                continue
            lados = LESIONES.get((liga, n), ([], []))
            salida[externo] = {
                lado: [{"jugador": j, "motivo": m, "foto": None} for j, m in bajas]
                for lado, bajas in zip(("local", "visita"), lados)
            }
        return salida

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
