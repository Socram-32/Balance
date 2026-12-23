import math
from dataclasses import FrozenInstanceError

import pytest

from app.core.modelos import (
    Resultado, fuerzas, marcador_probable, poisson, poisson_ambos, poisson_handicap,
    poisson_totales, ponderado,
)


def partidos(n, local, visita, gl, gv, mes=1):
    return [
        Resultado(f"2026-{mes:02d}-{i + 1:02d}T00:00:00Z", local, visita, gl, gv)
        for i in range(n)
    ]


LIGA = partidos(5, "A", "C", 3, 0) + partidos(5, "D", "B", 1, 2)


def test_resultado_congelado():
    with pytest.raises(FrozenInstanceError):
        LIGA[0].goles_local = 9


def test_fuerzas_a_mano():
    # medias: local 2, visita 1; contracción con 4 partidos ficticios
    # local: (23/9)/2 * (13/9)/2 * 2 = 299/162; visita: (14/9) * (4/9) * 1 = 56/81
    assert fuerzas(LIGA, "A", "B") == pytest.approx((299 / 162, 56 / 81))


def test_fuerzas_no_depende_del_orden():
    assert fuerzas(LIGA[::-1], "A", "B") == pytest.approx(fuerzas(LIGA, "A", "B"))


def test_fuerzas_sin_datos():
    assert fuerzas([], "A", "B") is None
    assert fuerzas([], "A", "B", min_partidos=0) is None
    assert fuerzas(LIGA, "A", "Z") is None
    assert fuerzas(LIGA, "A", "B", min_partidos=6) is None


@pytest.mark.parametrize("gl, gv", [(0, 0), (1, 0), (0, 1)])
def test_fuerzas_media_de_liga_en_cero(gl, gv):
    assert fuerzas(partidos(5, "A", "B", gl, gv), "A", "B") is None


@pytest.mark.parametrize("goles", [-1, math.nan, math.inf])
def test_marcador_invalido(goles):
    malos = LIGA + partidos(1, "A", "B", goles, 0, mes=2)
    with pytest.raises(ValueError):
        fuerzas(malos, "A", "B")
    with pytest.raises(ValueError):
        ponderado(malos, "A", "B")


def test_poisson_truncado_a_mano():
    # con lambdas 1 y max 1 gol las cuatro celdas pesan igual
    assert poisson(1, 1, max_goles=1) == pytest.approx(
        {"local": 0.25, "empate": 0.5, "visita": 0.25}
    )


def test_poisson_suma_uno_y_simetria():
    p = poisson(1.8, 0.9)
    assert sum(p.values()) == pytest.approx(1)
    assert p["local"] > p["visita"]
    q = poisson(0.9, 1.8)
    assert q["local"] == pytest.approx(p["visita"])
    assert q["empate"] == pytest.approx(p["empate"])


def test_poisson_bordes():
    assert poisson(0, 0) == {"local": 0, "empate": 1, "visita": 0}
    assert sum(poisson(1000, 1000).values()) == pytest.approx(1)


@pytest.mark.parametrize("lam", [-1, math.nan, math.inf, 1001])
def test_lambda_invalida(lam):
    with pytest.raises(ValueError):
        poisson(lam, 1)
    with pytest.raises(ValueError):
        poisson_totales(1, lam, 2.5)


def test_max_goles_invalido():
    with pytest.raises(ValueError):
        poisson(1, 1, max_goles=-1)


def test_totales_a_mano():
    # total ~ Poisson(2): P(<=2) = e^-2 (1 + 2 + 2)
    p = poisson_totales(1, 1, 2.5)
    assert p["menos"] == pytest.approx(5 * math.exp(-2))
    assert p["mas"] == pytest.approx(1 - 5 * math.exp(-2))


@pytest.mark.parametrize("linea", [2, 2.25, 2.75, -0.5, 0, math.nan, math.inf, 1e15 + 0.5])
def test_totales_linea_invalida(linea):
    with pytest.raises(ValueError):
        poisson_totales(1, 1, linea)


def test_ponderado_a_mano():
    # forma y localía: (11,1,1)/13; H2H: (6,1,1)/8
    p = ponderado(partidos(5, "A", "B", 2, 0), "A", "B")
    assert p["local"] == pytest.approx(0.75 * 11 / 13 + 0.25 * 6 / 8)
    assert p["empate"] == pytest.approx(0.75 / 13 + 0.25 / 8)
    assert p["visita"] == pytest.approx(p["empate"])


def test_ponderado_sin_h2h_reparte_peso():
    # A gana 5 en casa; B pierde 5 fuera: ambos componentes (11,1,1)/13
    p = ponderado(partidos(5, "A", "C", 1, 0) + partidos(5, "D", "B", 1, 0), "A", "B")
    assert p == pytest.approx({"local": 11 / 13, "empate": 1 / 13, "visita": 1 / 13})


def test_ponderado_ordena_por_fecha():
    # El más antiguo (A pierde 0-3) debe salir de forma y H2H, no de localía.
    datos = partidos(5, "A", "B", 2, 0, mes=6) + partidos(1, "A", "B", 0, 3, mes=1)
    # forma y H2H como arriba; localía: 10 a favor y 2 en contra -> (11,1,3)/15
    esperado = 0.5 * 11 / 13 + 0.25 * 11 / 15 + 0.25 * 6 / 8
    assert ponderado(datos, "A", "B")["local"] == pytest.approx(esperado)
    assert ponderado(datos[::-1], "A", "B")["local"] == pytest.approx(esperado)


def test_ponderado_sin_datos():
    assert ponderado([], "A", "B") is None
    assert ponderado(partidos(4, "A", "B", 1, 0), "A", "B") is None
    assert ponderado(LIGA, "A", "Z") is None


def test_marcador_probable():
    m = marcador_probable(1.6, 0.4)
    assert (m["local"], m["visita"]) == (1, 0)
    esperado = 1.6 * math.exp(-1.6) * math.exp(-0.4)
    assert m["p"] == pytest.approx(esperado)


def test_ambos_anotan():
    p = poisson_ambos(1.5, 1.0)
    assert p["si"] == pytest.approx((1 - math.exp(-1.5)) * (1 - math.exp(-1.0)))
    assert p["si"] + p["no"] == pytest.approx(1)
    assert poisson_ambos(0, 2)["si"] == 0


def test_handicap_coincide_con_1x2():
    base = poisson(1.7, 1.1)
    menos = poisson_handicap(1.7, 1.1, -0.5)
    mas = poisson_handicap(1.7, 1.1, 0.5)
    assert menos["local"] == pytest.approx(base["local"])
    assert mas["local"] == pytest.approx(base["local"] + base["empate"])
    for linea in (-2.5, -0.5, 1.5):
        assert math.fsum(poisson_handicap(1.7, 1.1, linea).values()) == pytest.approx(1)


@pytest.mark.parametrize("linea", [0, -1, 0.25, math.nan, math.inf, 1000.5])
def test_handicap_solo_medias_lineas(linea):
    with pytest.raises(ValueError):
        poisson_handicap(1, 1, linea)


@pytest.mark.parametrize("funcion", [marcador_probable, poisson_ambos])
def test_modelos_nuevos_validan_lambdas(funcion):
    with pytest.raises(ValueError):
        funcion(-1, 1)
