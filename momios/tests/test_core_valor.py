import math

import pytest

from app.core.momios import americano_a_decimal
from app.core.valor import arbitraje, kelly, valor_esperado


def test_ev_de_la_guia():
    assert valor_esperado(0.50, americano_a_decimal(120)) == pytest.approx(0.10)


def test_ev_extremos():
    assert valor_esperado(0, 2.0) == -1
    assert valor_esperado(1, 2.0) == 1
    assert valor_esperado(0.5, 2.0) == 0


@pytest.mark.parametrize(
    "p, d",
    [(-0.1, 2), (1.1, 2), (math.nan, 2), (math.inf, 2), (0.5, 1.0), (0.5, 0), (0.5, math.inf)],
)
def test_ev_invalido(p, d):
    with pytest.raises(ValueError):
        valor_esperado(p, d)
    with pytest.raises(ValueError):
        kelly(p, d)


def test_kelly():
    # (0.5*2.2 - 1) / 1.2 = 1/12; un cuarto = 1/48
    assert kelly(0.5, 2.2) == pytest.approx(1 / 48)
    assert kelly(0.5, 2.2, fraccion=1) == pytest.approx(1 / 12)


def test_kelly_nunca_negativo():
    assert kelly(0.3, 2.0) == 0
    assert kelly(0, 2.0) == 0


@pytest.mark.parametrize("fraccion", [-0.1, 1.5, math.nan, math.inf])
def test_kelly_fraccion_invalida(fraccion):
    with pytest.raises(ValueError):
        kelly(0.5, 2.2, fraccion)


def test_arbitraje():
    r = arbitraje([2.10, 2.10])
    assert r["ganancia"] == pytest.approx(0.05)
    assert r["repartos"] == pytest.approx([0.5, 0.5])


def test_arbitraje_tres_resultados_paga_igual():
    mejores = [3.0, 4.0, 3.0]  # suma = 11/12
    r = arbitraje(mejores)
    assert r["ganancia"] == pytest.approx(1 / 11)
    assert r["repartos"] == pytest.approx([4 / 11, 3 / 11, 4 / 11])
    assert sum(r["repartos"]) == pytest.approx(1)
    for reparto, d in zip(r["repartos"], mejores):
        assert reparto * d == pytest.approx(12 / 11)


@pytest.mark.parametrize("mejores", [[2.0, 2.0], [1.9, 1.9], [2.5, 2.5, 5.0]])
def test_sin_arbitraje(mejores):
    assert arbitraje(mejores) is None


@pytest.mark.parametrize("mejores", [[], [3.0], [2.1, 1.0], [2.1, 0], [2.1, math.nan], [2.1, math.inf]])
def test_arbitraje_invalido(mejores):
    with pytest.raises(ValueError):
        arbitraje(mejores)
