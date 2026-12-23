"""Modelos orientativos de probabilidad: fuerzas + Poisson y ponderado."""

import math
from dataclasses import dataclass
from datetime import datetime, timezone

PARTIDOS_FICTICIOS = 4
ULTIMOS = 5
MIN_PARTIDOS = 5
LAMBDA_MAX = 1000.0
LINEA_MAX = 1000.0


@dataclass(frozen=True)
class Resultado:
    fecha: str  # ISO-8601 UTC
    local: str
    visita: str
    goles_local: int
    goles_visita: int


def _instante(resultado: Resultado) -> datetime:
    t = datetime.fromisoformat(resultado.fecha.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _ordenar(resultados: list[Resultado]) -> list[Resultado]:
    """Valida los marcadores y devuelve los resultados del más antiguo al más nuevo."""
    for r in resultados:
        for goles in (r.goles_local, r.goles_visita):
            if not math.isfinite(goles) or goles < 0:
                raise ValueError(f"marcador inválido: {goles}")
    return sorted(resultados, key=_instante)


def _juega(r: Resultado, equipo: str) -> bool:
    return equipo in (r.local, r.visita)


def fuerzas(
    resultados: list[Resultado], local: str, visita: str, min_partidos: int = 5
) -> tuple[float, float] | None:
    """Goles esperados (local, visita), o None si no hay datos suficientes."""
    datos = _ordenar(resultados)
    if any(sum(_juega(r, e) for r in datos) < min_partidos for e in (local, visita)):
        return None
    if not datos:
        return None
    media_local = sum(r.goles_local for r in datos) / len(datos)
    media_visita = sum(r.goles_visita for r in datos) / len(datos)
    # Con una media de liga en 0 no hay escala con la cual comparar equipos.
    if media_local == 0 or media_visita == 0:
        return None

    en_casa = [r for r in datos if r.local == local]
    fuera = [r for r in datos if r.visita == visita]

    def fuerza(goles: list[int], media: float) -> float:
        contraido = (sum(goles) + PARTIDOS_FICTICIOS * media) / (
            len(goles) + PARTIDOS_FICTICIOS
        )
        return contraido / media

    lam_local = (
        fuerza([r.goles_local for r in en_casa], media_local)
        * fuerza([r.goles_local for r in fuera], media_local)
        * media_local
    )
    lam_visita = (
        fuerza([r.goles_visita for r in fuera], media_visita)
        * fuerza([r.goles_visita for r in en_casa], media_visita)
        * media_visita
    )
    return lam_local, lam_visita


def _validar_lambda(lam: float) -> None:
    if not math.isfinite(lam) or not 0 <= lam <= LAMBDA_MAX:
        raise ValueError(f"goles esperados inválidos: {lam}")


def _log_pmf(k: int, lam: float) -> float:
    if lam == 0:
        return 0.0 if k == 0 else -math.inf
    return k * math.log(lam) - lam - math.lgamma(k + 1)


def _marginal(lam: float, max_goles: int) -> list[float]:
    """Poisson truncada y renormalizada; en logaritmos para no quedar en cero."""
    logs = [_log_pmf(k, lam) for k in range(max_goles + 1)]
    tope = max(logs)
    pesos = [math.exp(x - tope) for x in logs]
    total = math.fsum(pesos)
    return [p / total for p in pesos]


def poisson(lam_local: float, lam_visita: float, max_goles: int = 15) -> dict:
    _validar_lambda(lam_local)
    _validar_lambda(lam_visita)
    if max_goles < 0:
        raise ValueError(f"max_goles inválido: {max_goles}")
    goles_l = _marginal(lam_local, max_goles)
    goles_v = _marginal(lam_visita, max_goles)
    celdas: dict[str, list[float]] = {"local": [], "empate": [], "visita": []}
    for i, pl in enumerate(goles_l):
        for j, pv in enumerate(goles_v):
            clave = "local" if i > j else "visita" if i < j else "empate"
            celdas[clave].append(pl * pv)
    sumas = {clave: math.fsum(v) for clave, v in celdas.items()}
    total = math.fsum(sumas.values())
    return {clave: s / total for clave, s in sumas.items()}


def poisson_totales(lam_local: float, lam_visita: float, linea: float) -> dict:
    _validar_lambda(lam_local)
    _validar_lambda(lam_visita)
    if not math.isfinite(linea) or not 0 < linea <= LINEA_MAX or linea % 1 != 0.5:
        raise ValueError(f"línea inválida: {linea} (debe ser positiva y terminar en .5)")
    lam = lam_local + lam_visita  # el total de dos Poisson también es Poisson
    menos = min(1.0, math.fsum(math.exp(_log_pmf(k, lam)) for k in range(int(linea) + 1)))
    return {"mas": 1 - menos, "menos": menos}


def _celdas(lam_local: float, lam_visita: float, max_goles: int):
    """(goles local, goles visita, probabilidad) de cada marcador, renormalizadas."""
    _validar_lambda(lam_local)
    _validar_lambda(lam_visita)
    if max_goles < 0:
        raise ValueError(f"max_goles inválido: {max_goles}")
    goles_l = _marginal(lam_local, max_goles)
    goles_v = _marginal(lam_visita, max_goles)
    for i, pl in enumerate(goles_l):
        for j, pv in enumerate(goles_v):
            yield i, j, pl * pv


def marcador_probable(lam_local: float, lam_visita: float, max_goles: int = 15) -> dict:
    """El marcador exacto más probable: {"local", "visita", "p"}."""
    i, j, p = max(_celdas(lam_local, lam_visita, max_goles), key=lambda c: c[2])
    return {"local": i, "visita": j, "p": p}


def poisson_ambos(lam_local: float, lam_visita: float) -> dict:
    """Ambos anotan: {"si", "no"}."""
    _validar_lambda(lam_local)
    _validar_lambda(lam_visita)
    si = math.expm1(-lam_local) * math.expm1(-lam_visita)  # (1-e^-a)(1-e^-b)
    return {"si": si, "no": 1 - si}


def poisson_handicap(lam_local: float, lam_visita: float, linea: float,
                     max_goles: int = 15) -> dict:
    """{"local", "visita"} con la línea del local (la visita juega con la contraria)."""
    if not math.isfinite(linea) or abs(linea) > LINEA_MAX or linea % 1 != 0.5:
        raise ValueError(f"línea inválida: {linea} (debe terminar en .5)")
    sumas: dict[str, list[float]] = {"local": [], "visita": []}
    for i, j, p in _celdas(lam_local, lam_visita, max_goles):
        sumas["local" if i + linea > j else "visita"].append(p)
    totales = {clave: math.fsum(v) for clave, v in sumas.items()}
    total = math.fsum(totales.values())
    return {clave: s / total for clave, s in totales.items()}


def _marcador(r: Resultado, equipo: str) -> int:
    """1 si `equipo` ganó, 0 si empató, -1 si perdió."""
    diferencia = r.goles_local - r.goles_visita
    if r.visita == equipo:
        diferencia = -diferencia
    return (diferencia > 0) - (diferencia < 0)


def _laplace(del_local: list[int], del_visita: list[int]) -> dict:
    """Junta los marcadores de ambos: la derrota del visitante apoya al local."""
    votos = del_local + [-m for m in del_visita]
    return {
        clave: (votos.count(signo) + 1) / (len(votos) + 3)
        for clave, signo in (("local", 1), ("empate", 0), ("visita", -1))
    }


def ponderado(resultados: list[Resultado], local: str, visita: str) -> dict | None:
    datos = _ordenar(resultados)
    de_local = [r for r in datos if _juega(r, local)]
    de_visita = [r for r in datos if _juega(r, visita)]
    if len(de_local) < MIN_PARTIDOS or len(de_visita) < MIN_PARTIDOS:
        return None

    forma = _laplace(
        [_marcador(r, local) for r in de_local[-ULTIMOS:]],
        [_marcador(r, visita) for r in de_visita[-ULTIMOS:]],
    )
    localia = _laplace(
        [_marcador(r, local) for r in de_local if r.local == local],
        [_marcador(r, visita) for r in de_visita if r.visita == visita],
    )
    componentes = [(0.50, forma), (0.25, localia)]

    directos = [r for r in de_local if _juega(r, visita)][-ULTIMOS:]
    if directos:
        componentes.append((0.25, _laplace([_marcador(r, local) for r in directos], [])))

    peso_total = sum(peso for peso, _ in componentes)
    return {
        clave: sum(peso * c[clave] for peso, c in componentes) / peso_total
        for clave in ("local", "empate", "visita")
    }
