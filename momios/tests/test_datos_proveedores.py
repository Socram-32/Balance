"""Proveedores contra respuestas simuladas con la forma documentada (nunca en vivo)."""

import httpx
import pytest

from app.proveedores.api_football import ApiFootball
from app.proveedores.base import ErrorProveedor, Precio
from app.proveedores.the_odds_api import TheOddsApi

CLAVE = "clave-secreta-123"
EVENTO = {
    "id": "abc", "sport_key": "soccer_mexico_ligamx", "sport_title": "Liga MX",
    "commence_time": "2026-05-03T01:00:00Z", "home_team": "A", "away_team": "B",
    "bookmakers": [{
        "key": "pinnacle", "title": "Pinnacle", "last_update": "2026-05-01T00:00:00Z",
        "markets": [
            {"key": "h2h", "outcomes": [
                {"name": "B", "price": 3.1}, {"name": "A", "price": 2.2},
                {"name": "Draw", "price": 3.3}, {"name": "Desconocido", "price": 5}]},
            {"key": "totals", "outcomes": [
                {"name": "Over", "price": 1.9, "point": 2.5},
                {"name": "Under", "price": 1.9, "point": 2.5},
                {"name": "Over", "price": 1.0, "point": 3.5}]},
            {"key": "h2h_lay", "outcomes": [{"name": "A", "price": 2.3}]},
        ],
    }],
}


SELLO = "2026-05-01T00:00:00Z"


def transporte(manejador):
    return httpx.MockTransport(manejador)


def test_the_odds_api():
    pedidos = []

    def responder(peticion):
        pedidos.append(peticion)
        return httpx.Response(200, json=[EVENTO], headers={"x-requests-remaining": "499"})

    descarga = TheOddsApi(CLAVE, "us,eu", transporte(responder)).obtener(("soccer_mexico_ligamx",))
    url = pedidos[0].url
    assert url.host == "api.the-odds-api.com"
    assert url.path == "/v4/sports/soccer_mexico_ligamx/odds"
    assert dict(url.params) == {
        "apiKey": CLAVE, "regions": "us,eu", "markets": "h2h,totals", "oddsFormat": "decimal"}
    assert descarga.cuota_restante == 499 and descarga.casas == {"pinnacle": "Pinnacle"}
    assert set(descarga.eventos[0].precios) == {
        Precio("pinnacle", "h2h", None, "visita", 3.1, SELLO),
        Precio("pinnacle", "h2h", None, "local", 2.2, SELLO),
        Precio("pinnacle", "h2h", None, "empate", 3.3, SELLO),
        Precio("pinnacle", "totales", 2.5, "mas", 1.9, SELLO),
        Precio("pinnacle", "totales", 2.5, "menos", 1.9, SELLO),
    }


@pytest.mark.parametrize("respuesta", [
    httpx.Response(401, json={"message": f"Invalid key {CLAVE}"}),
    httpx.Response(200, text="<html>"),
    httpx.Response(200, json={"message": "x"}),
    httpx.Response(200, json=[{"id": "sin campos"}]),
    httpx.ConnectTimeout(f"timeout ?apiKey={CLAVE}"),
])
def test_the_odds_api_errores_sin_clave(respuesta):
    def responder(peticion):
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    with pytest.raises(ErrorProveedor) as error:
        TheOddsApi(CLAVE, "us", transporte(responder)).obtener(("soccer_epl",))
    assert CLAVE not in str(error.value)
    assert error.value.__cause__ is None
    assert error.value.__context__ is None or error.value.__suppress_context__


def test_api_football():
    pedidos = []

    def responder(peticion):
        pedidos.append(peticion)
        partido = {
            "fixture": {"date": "2026-03-01T19:00:00-06:00", "status": {"short": "FT"}},
            "teams": {"home": {"name": "A"}, "away": {"name": "B"}},
            "goals": {"home": 2, "away": 0},
        }
        sin_goles = {**partido, "goals": {"home": None, "away": None}}
        return httpx.Response(200, json={"errors": [], "response": [partido, sin_goles]})

    (resultado,) = ApiFootball(CLAVE, transporte(responder)).obtener("soccer_x", 262, 2026)
    assert (resultado.liga, resultado.fecha, resultado.goles_local) == (
        "soccer_x", "2026-03-02T01:00:00Z", 2)
    assert pedidos[0].headers["x-apisports-key"] == CLAVE
    assert pedidos[0].url.path == "/fixtures"
    assert dict(pedidos[0].url.params) == {"league": "262", "season": "2026", "status": "FT"}


def test_api_football_errores_con_http_200():
    def responder(peticion):
        return httpx.Response(200, json={"errors": {"token": f"Clave {CLAVE} inválida"},
                                         "response": []})

    with pytest.raises(ErrorProveedor, match="inválida") as error:
        ApiFootball(CLAVE, transporte(responder)).obtener("soccer_x", 262, 2026)
    assert CLAVE not in str(error.value)
