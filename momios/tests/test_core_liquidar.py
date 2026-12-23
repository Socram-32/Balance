import pytest

from app.core.liquidar import ganancia, liquidar


@pytest.mark.parametrize("mercado,linea,seleccion,marcador,esperado", [
    ("h2h", None, "local", (2, 1), 1), ("h2h", None, "visita", (2, 1), -1),
    ("h2h", None, "empate", (1, 1), 1), ("h2h", None, "local", (1, 1), -1),
    ("totales", 2.5, "mas", (2, 1), 1), ("totales", 2.5, "menos", (2, 1), -1),
    ("totales", 3.0, "mas", (2, 1), 0), ("totales", 3.0, "menos", (2, 1), 0),
    ("totales", 2.75, "mas", (2, 1), 0.5), ("totales", 2.75, "menos", (2, 1), -0.5),
    ("totales", 3.25, "mas", (2, 1), -0.5), ("totales", 3.25, "menos", (2, 1), 0.5),
    ("handicap", -1.0, "local", (2, 1), 0), ("handicap", -1.0, "visita", (2, 1), 0),
    ("handicap", -0.75, "local", (2, 1), 0.5), ("handicap", -0.75, "visita", (2, 1), -0.5),
    ("handicap", -1.25, "local", (2, 1), -0.5), ("handicap", -1.25, "visita", (2, 1), 0.5),
    ("handicap", 0.25, "local", (1, 1), 0.5), ("handicap", -0.25, "local", (1, 1), -0.5),
    ("handicap", -0.25, "visita", (1, 1), 0.5), ("handicap", 1.5, "local", (0, 1), 1),
    ("handicap", -2.5, "visita", (2, 0), 1), ("handicap", -0.5, "local", (0, 0), -1),
    ("ambos", None, "si", (1, 1), 1), ("ambos", None, "si", (2, 0), -1),
    ("ambos", None, "no", (0, 0), 1), ("ambos", None, "no", (1, 2), -1),
])
def test_cada_mercado(mercado, linea, seleccion, marcador, esperado):
    assert liquidar(mercado, linea, seleccion, *marcador) == esperado


def test_empate_en_deporte_sin_empate_se_devuelve():
    assert liquidar("h2h", None, "local", 3, 3, empate=False) == 0


def test_ganancia_por_unidad():
    assert [ganancia(f, 3.0) for f in (1, 0.5, 0, -0.5, -1)] == [2, 1, 0, -0.5, -1]


@pytest.mark.parametrize("args", [
    ("totales", None, "mas", 1, 1), ("totales", 2.1, "mas", 1, 1), ("h2h", None, "mas", 1, 1),
    ("h2h", None, "local", -1, 0), ("h2h", None, "local", float("nan"), 0),
])
def test_entradas_invalidas(args):
    with pytest.raises(ValueError):
        liquidar(*args)
