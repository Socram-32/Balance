"""Momios desde The Odds API (v4)."""

import httpx

from .base import Descarga, ErrorProveedor, EventoProveedor, Precio, normalizar_fecha

BASE = "https://api.the-odds-api.com/v4/sports"


class TheOddsApi:
    def __init__(self, clave: str, regiones: str, transporte: httpx.BaseTransport | None = None):
        self._clave = clave
        self._regiones = regiones
        self._transporte = transporte

    def obtener(self, deportes: tuple[str, ...]) -> Descarga:
        descarga = Descarga()
        with httpx.Client(transport=self._transporte, timeout=20) as cliente:
            for deporte in deportes:
                self._deporte(cliente, deporte, descarga)
        return descarga

    def _pedir(self, cliente: httpx.Client, deporte: str) -> tuple[list, str | None]:
        # Las excepciones de httpx llevan la URL con la clave: se sustituyen
        # fuera del bloque except para que no queden encadenadas.
        error = None
        try:
            respuesta = cliente.get(
                f"{BASE}/{deporte}/odds",
                params={
                    "apiKey": self._clave,
                    "regions": self._regiones,
                    "markets": "h2h,totals",
                    "oddsFormat": "decimal",
                },
            )
            if respuesta.status_code != 200:
                error = f"The Odds API respondió HTTP {respuesta.status_code} para {deporte}"
            else:
                datos = respuesta.json()
                if not isinstance(datos, list):
                    error = f"The Odds API devolvió un formato inesperado para {deporte}"
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            error = f"No se pudo conectar con The Odds API ({type(exc).__name__})"
        except ValueError:
            error = "The Odds API devolvió una respuesta que no es JSON"
        if error:
            raise ErrorProveedor(error)
        return datos, respuesta.headers.get("x-requests-remaining")

    def _deporte(self, cliente, deporte: str, descarga: Descarga) -> None:
        datos, restante = self._pedir(cliente, deporte)
        try:
            descarga.cuota_restante = int(float(restante))
        except (TypeError, ValueError, OverflowError):
            pass
        for crudo in datos:
            try:
                evento = self._evento(deporte, crudo, descarga.casas)
            except (KeyError, TypeError, ValueError, AttributeError):
                raise ErrorProveedor(
                    f"The Odds API devolvió un evento con formato inesperado para {deporte}"
                ) from None
            descarga.eventos.append(evento)

    @staticmethod
    def _evento(deporte: str, crudo: dict, casas: dict) -> EventoProveedor:
        local, visita = str(crudo["home_team"]), str(crudo["away_team"])
        precios = {}
        for casa in crudo.get("bookmakers") or []:
            clave = str(casa["key"]).lower()
            casas[clave] = str(casa.get("title") or clave)
            for mercado in casa.get("markets") or []:
                sello = mercado.get("last_update") or casa.get("last_update")
                visto = normalizar_fecha(sello) if sello else None
                for salida in mercado.get("outcomes") or []:
                    nombre, precio = salida.get("name"), salida.get("price")
                    linea = None
                    if mercado.get("key") == "h2h":
                        tipo = "h2h"
                        seleccion = {local: "local", visita: "visita", "Draw": "empate"}.get(nombre)
                    elif mercado.get("key") == "totals":
                        tipo = "totales"
                        seleccion = {"Over": "mas", "Under": "menos"}.get(nombre)
                        punto = salida.get("point")
                        if not isinstance(punto, (int, float)) or not 0 < punto <= 1000:
                            continue
                        linea = float(punto)
                    else:
                        continue
                    if seleccion is None or not isinstance(precio, (int, float)):
                        continue
                    if not 1 < precio <= 1000:
                        continue
                    precios[(clave, tipo, linea, seleccion)] = Precio(
                        clave, tipo, linea, seleccion, float(precio), visto
                    )
        return EventoProveedor(
            externo=str(crudo["id"]),
            deporte=deporte,
            liga=str(crudo.get("sport_title") or deporte),
            inicio=normalizar_fecha(crudo["commence_time"]),
            local=local,
            visita=visita,
            precios=tuple(precios.values()),
        )
