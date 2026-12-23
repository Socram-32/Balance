"""Conversión de momios y eliminación de la comisión (vig). Funciones puras."""

import math


def _validar_decimal(d: float) -> None:
    if not math.isfinite(d) or d <= 1:
        raise ValueError(f"momio decimal inválido: {d} (debe ser mayor que 1)")


def americano_a_decimal(a: float) -> float:
    if not math.isfinite(a) or abs(a) < 100:
        raise ValueError(f"momio americano inválido: {a} (|a| debe ser al menos 100)")
    return 1 + a / 100 if a > 0 else 1 + 100 / abs(a)


def decimal_a_americano(d: float) -> int:
    _validar_decimal(d)
    americano = (d - 1) * 100 if d >= 2 else -100 / (d - 1)
    if not math.isfinite(americano):
        raise ValueError(f"momio decimal fuera de rango: {d}")
    return round(americano)


def prob_implicita(d: float) -> float:
    _validar_decimal(d)
    return 1 / d


def _implicitas(decimales: list[float]) -> list[float]:
    if len(decimales) < 2:
        raise ValueError("se necesitan al menos 2 resultados")
    return [prob_implicita(d) for d in decimales]


def quitar_vig(decimales: list[float]) -> list[float]:
    """Probabilidades justas, repartiendo la comisión proporcionalmente."""
    implicitas = _implicitas(decimales)
    suma = math.fsum(implicitas)
    return [p / suma for p in implicitas]


def vig(decimales: list[float]) -> float:
    return math.fsum(_implicitas(decimales)) - 1
