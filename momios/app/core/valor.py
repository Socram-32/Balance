"""Valor esperado, criterio de Kelly y arbitraje. Funciones puras."""

import math

from .momios import prob_implicita


def valor_esperado(p: float, d: float) -> float:
    if not math.isfinite(p) or not 0 <= p <= 1:
        raise ValueError(f"probabilidad inválida: {p} (debe estar entre 0 y 1)")
    prob_implicita(d)  # valida el momio
    return p * d - 1


def kelly(p: float, d: float, fraccion: float = 0.25) -> float:
    """Fracción del bankroll a apostar; 0 si no hay valor."""
    if not math.isfinite(fraccion) or not 0 <= fraccion <= 1:
        raise ValueError(f"fracción de Kelly inválida: {fraccion}")
    ev = valor_esperado(p, d)
    return max(0.0, ev / (d - 1) * fraccion)


def arbitraje(mejores: list[float]) -> dict | None:
    """Recibe el mejor momio de cada resultado posible del mercado."""
    if len(mejores) < 2:
        raise ValueError("se necesitan al menos 2 resultados")
    implicitas = [prob_implicita(d) for d in mejores]
    suma = math.fsum(implicitas)
    if suma >= 1:
        return None
    return {"ganancia": 1 / suma - 1, "repartos": [p / suma for p in implicitas]}
