"""Momios y marcadores desde The Odds API (v4)."""

from dataclasses import replace
from datetime import timedelta
from urllib.parse import quote

import httpx

from .base import (
    Descarga, ErrorProveedor, EventoProveedor, MarcadorProveedor, Precio, a_iso, ahora,
    normalizar_fecha,
)

BASE = "https://api.the-odds-api.com/v4/sports"
HORAS_AMBOS = 48


class _ErrorHttp(ErrorProveedor):
    def __init__(self, mensaje: str, estado: int):
        super().__init__(mensaje)
        self.estado = estado


class TheOddsApi:
    def __init__(self, clave: str, regiones: str, transporte: httpx.BaseTransport | None = None,
                 handicap: bool = False, ambos: bool = False, reloj=ahora):
        self._clave = clave
        self._regiones = regiones
        self._transporte = transporte
        self._handicap = handicap
        self._ambos = ambos
        self._reloj = reloj

    def _cliente(self) -> httpx.Client:
        return httpx.Client(transport=self._transporte, timeout=20)

    def obtener(self, deportes: tuple[str, ...]) -> Descarga:
        descarga = Descarga()
        with self._cliente() as cliente:
            for deporte in deportes:
                self._deporte(cliente, deporte, descarga)
            if self._ambos:
                self._ambos_anotan(cliente, descarga)
        return descarga

    def marcadores(
        self, deportes: tuple[str, ...], dias: int | None = None
    ) -> tuple[list[MarcadorProveedor], int | None]:
        """Con `dias` incluye los terminados de esos días (cuesta 2 créditos por deporte)."""
        parametros = {} if dias is None else {"daysFrom": dias}
        lista, cuota = [], None
        momento = a_iso(self._reloj())
        with self._cliente() as cliente:
            for deporte in deportes:
                datos, restante = self._pedir(cliente, f"{deporte}/scores", parametros, deporte)
                cuota = self._cuota(restante, cuota)
                try:
                    if not isinstance(datos, list):
                        raise ValueError
                    lista += [self._marcador(deporte, x, momento) for x in datos]
                except (KeyError, TypeError, ValueError, AttributeError):
                    raise ErrorProveedor(
                        f"The Odds API devolvió un formato inesperado para {deporte}"
                    ) from None
        return lista, cuota

    def _pedir(self, cliente: httpx.Client, ruta: str, parametros: dict, deporte: str):
        # Las excepciones de httpx llevan la URL con la clave: se sustituyen
        # fuera del bloque except para que no queden encadenadas.
        error, estado = None, 0
        try:
            respuesta = cliente.get(f"{BASE}/{ruta}", params={"apiKey": self._clave, **parametros})
            estado = respuesta.status_code
            if estado != 200:
                error = f"The Odds API respondió HTTP {estado} para {deporte}"
            else:
                datos = respuesta.json()
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            error = f"No se pudo conectar con The Odds API ({type(exc).__name__})"
        except ValueError:
            error = "The Odds API devolvió una respuesta que no es JSON"
        if error:
            raise _ErrorHttp(error, estado)
        return datos, respuesta.headers.get("x-requests-remaining")

    def _momios(self, mercados: str) -> dict:
        return {"regions": self._regiones, "markets": mercados, "oddsFormat": "decimal"}

    @staticmethod
    def _cuota(restante, previa: int | None) -> int | None:
        try:
            return int(float(restante))
        except (TypeError, ValueError, OverflowError):
            return previa

    def _deporte(self, cliente, deporte: str, descarga: Descarga) -> None:
        mercados = "h2h,totals,spreads" if self._handicap else "h2h,totals"
        try:
            datos, restante = self._pedir(
                cliente, f"{deporte}/odds", self._momios(mercados), deporte)
        except _ErrorHttp as exc:
            if not self._handicap or exc.estado != 422:
                raise
            # El extra no debe tirar los momios principales.
            datos, restante = self._pedir(
                cliente, f"{deporte}/odds", self._momios("h2h,totals"), deporte)
            descarga.avisos.append(f"No se consultó el hándicap de {deporte}.")
        descarga.cuota_restante = self._cuota(restante, descarga.cuota_restante)
        if not isinstance(datos, list):
            raise ErrorProveedor(f"The Odds API devolvió un formato inesperado para {deporte}")
        for crudo in datos:
            try:
                evento = self._evento(deporte, crudo, descarga.casas)
            except (KeyError, TypeError, ValueError, AttributeError):
                raise ErrorProveedor(
                    f"The Odds API devolvió un evento con formato inesperado para {deporte}"
                ) from None
            descarga.eventos.append(evento)

    def _ambos_anotan(self, cliente, descarga: Descarga) -> None:
        """`btts` solo existe por partido: fútbol en las próximas 48 h."""
        momento = self._reloj()
        desde, hasta = a_iso(momento), a_iso(momento + timedelta(hours=HORAS_AMBOS))
        fallos, motivo = 0, ""
        for i, e in enumerate(descarga.eventos):
            if not e.deporte.startswith("soccer") or not desde < e.inicio <= hasta:
                continue
            ruta = f"{e.deporte}/events/{quote(e.externo, safe='')}/odds"
            try:
                datos, restante = self._pedir(cliente, ruta, self._momios("btts"), e.deporte)
                extra = self._evento(e.deporte, datos, descarga.casas)
            except ErrorProveedor as exc:
                fallos, motivo = fallos + 1, str(exc)
                continue
            except (KeyError, TypeError, ValueError, AttributeError):
                fallos, motivo = fallos + 1, "formato inesperado"
                continue
            descarga.cuota_restante = self._cuota(restante, descarga.cuota_restante)
            nuevos = tuple(p for p in extra.precios if p.mercado == "ambos")
            descarga.eventos[i] = replace(e, precios=e.precios + nuevos)
        if fallos:
            descarga.avisos.append(f"Falló «ambos anotan» en {fallos} partido(s): {motivo}")

    @staticmethod
    def _marcador(deporte: str, crudo: dict, momento: str) -> MarcadorProveedor:
        local, visita = str(crudo["home_team"]), str(crudo["away_team"])
        goles = {}
        for salida in crudo.get("scores") or []:
            try:
                goles[salida["name"]] = int(salida["score"])
            except (TypeError, ValueError):
                pass  # sin marcador numérico no se inventa
        completo = local in goles and visita in goles
        sello = crudo.get("last_update")
        return MarcadorProveedor(
            externo=str(crudo["id"]),
            deporte=deporte,
            liga=str(crudo.get("sport_title") or deporte),
            inicio=normalizar_fecha(crudo["commence_time"]),
            local=local,
            visita=visita,
            goles_local=goles[local] if completo else None,
            goles_visita=goles[visita] if completo else None,
            visto=min(normalizar_fecha(sello), momento) if sello else momento,
            finalizado=crudo.get("completed") is True,
        )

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
                    elif mercado.get("key") == "spreads":
                        tipo = "handicap"
                        seleccion = {local: "local", visita: "visita"}.get(nombre)
                        punto = salida.get("point")
                        if not isinstance(punto, (int, float)) or not -1000 <= punto <= 1000:
                            continue
                        # Se agrupa por la línea del local; + 0.0 evita el -0.0.
                        linea = float(punto if seleccion == "local" else -punto) + 0.0
                    elif mercado.get("key") == "btts":
                        tipo = "ambos"
                        seleccion = {"Yes": "si", "No": "no"}.get(nombre)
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
