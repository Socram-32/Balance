import math

import pytest

from app.core.momios import (
    americano_a_decimal,
    decimal_a_americano,
    prob_implicita,
    quitar_vig,
    vig,
)

NO_FINITOS = [math.nan, math.inf, -math.inf]


@pytest.mark.parametrize(
    "a, d",
    [(150, 2.50), (-120, 1 + 100 / 120), (100, 2.0), (-100, 2.0), (-110, 1 + 100 / 110)],
)
def test_americano_a_decimal(a, d):
    assert americano_a_decimal(a) == pytest.approx(d)


def test_ejemplos_de_la_guia():
    assert americano_a_decimal(150) == 2.50
    assert americano_a_decimal(-120) == pytest.approx(1.8333, abs=1e-4)
    assert prob_implicita(2.50) == pytest.approx(0.40)
    assert prob_implicita(americano_a_decimal(-120)) == pytest.approx(0.545, abs=1e-3)


@pytest.mark.parametrize("a", [0, 99, -99.9, *NO_FINITOS])
def test_americano_invalido(a):
    with pytest.raises(ValueError):
        americano_a_decimal(a)


@pytest.mark.parametrize(
    "d, a", [(2.50, 150), (2.0, 100), (1.5, -200), (1 + 100 / 120, -120), (3.0, 200)]
)
def test_decimal_a_americano(d, a):
    resultado = decimal_a_americano(d)
    assert resultado == a
    assert isinstance(resultado, int)


@pytest.mark.parametrize("d", [1.0, 0, -2, 1e308, *NO_FINITOS])
def test_decimal_invalido(d):
    with pytest.raises(ValueError):
        decimal_a_americano(d)


@pytest.mark.parametrize("d", [1.0, 0, 0.5, *NO_FINITOS])
def test_prob_implicita_invalida(d):
    with pytest.raises(ValueError):
        prob_implicita(d)


def test_vig_menos_110():
    d = americano_a_decimal(-110)
    assert prob_implicita(d) == pytest.approx(0.5238, abs=1e-4)
    assert vig([d, d]) == pytest.approx(0.0476, abs=1e-4)
    assert quitar_vig([d, d]) == pytest.approx([0.5, 0.5])


def test_quitar_vig_tres_resultados():
    # implícitas .5, .4, .2 -> suma 1.1
    assert quitar_vig([2.0, 2.5, 5.0]) == pytest.approx([5 / 11, 4 / 11, 2 / 11])
    assert vig([2.0, 2.5, 5.0]) == pytest.approx(0.1)


def test_vig_negativo():
    assert vig([2.10, 2.10]) == pytest.approx(2 / 2.1 - 1)
    assert vig([2.10, 2.10]) < 0


@pytest.mark.parametrize("decimales", [[], [2.0], [2.0, 1.0], [2.0, math.nan], [2.0, 0]])
def test_mercado_invalido(decimales):
    with pytest.raises(ValueError):
        quitar_vig(decimales)
    with pytest.raises(ValueError):
        vig(decimales)
