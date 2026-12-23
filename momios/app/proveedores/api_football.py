"""Resultados finalizados y lesiones desde API-Football (v3)."""

import httpx

from .base import (
    HOST_API_FOOTBALL, ErrorProveedor, Lesion, ResultadoProveedor, normalizar_fecha, url_imagen,
)

BASE = "https://v3.football.api-sports.io"


class ApiFootball:
    def __init__(self, clave: str, transporte: httpx.BaseTransport | None = None):
        self._clave = clave
        self._transporte = transporte

    def obtener(self, deporte: str, liga: int, temporada: int) -> list[ResultadoProveedor]:
        return self._pedir(
            "fixtures",
            {"league": liga, "season": temporada, "status": "FT"},
            lambda filas: [r for f in filas if (r := self._resultado(deporte, f))],
        )

    def lesiones(self, liga: int, temporada: int, fecha: str) -> list[Lesion]:
        """Bajas reportadas para los partidos de una fecha (AAAA-MM-DD, UTC)."""
        return self._pedir(
            "injuries",
            {"league": liga, "season": temporada, "date": fecha},
            lambda filas: [self._lesion(f) for f in filas],
        )

    def _pedir(self, ruta: str, parametros: dict, leer) -> list:
        error = None
        try:
            with httpx.Client(transport=self._transporte, timeout=20) as cliente:
                respuesta = cliente.get(
                    f"{BASE}/{ruta}",
                    params=parametros,
                    headers={"x-apisports-key": self._clave},
                )
            if respuesta.status_code != 200:
                error = f"API-Football respondió HTTP {respuesta.status_code}"
            else:
                datos = respuesta.json()
                # Con HTTP 200 los fallos (clave, cuota, plan) llegan en "errors".
                if datos.get("errors"):
                    error = f"API-Football rechazó la consulta: {self._texto(datos['errors'])}"
                else:
                    resultados = leer(datos["response"])
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError) as exc:
            error = f"No se pudo conectar con API-Football ({type(exc).__name__})"
        except (KeyError, TypeError, ValueError, AttributeError):
            error = "API-Football devolvió un formato inesperado"
        if error:
            raise ErrorProveedor(error)
        return resultados

    @staticmethod
    def _lesion(fila: dict) -> Lesion:
        jugador = fila["player"]
        motivo = str(jugador.get("reason") or "Sin motivo publicado")
        if jugador.get("type") == "Questionable":
            motivo += " (duda)"
        return Lesion(
            str(fila["team"]["name"]), str(jugador["name"]), motivo,
            foto=url_imagen(jugador.get("photo"), HOST_API_FOOTBALL),
            escudo=url_imagen(fila["team"].get("logo"), HOST_API_FOOTBALL),
        )

    def _texto(self, errores) -> str:
        partes = errores.values() if isinstance(errores, dict) else errores
        texto = "; ".join(str(p) for p in partes)
        return texto.replace(self._clave, "***")[:200]

    @staticmethod
    def _resultado(deporte: str, partido: dict) -> ResultadoProveedor | None:
        goles = partido["goals"]
        if goles["home"] is None or goles["away"] is None:
            return None
        return ResultadoProveedor(
            liga=deporte,
            fecha=normalizar_fecha(partido["fixture"]["date"]),
            local=str(partido["teams"]["home"]["name"]),
            visita=str(partido["teams"]["away"]["name"]),
            goles_local=int(goles["home"]),
            goles_visita=int(goles["away"]),
            escudo_local=url_imagen(partido["teams"]["home"].get("logo"), HOST_API_FOOTBALL),
            escudo_visita=url_imagen(partido["teams"]["away"].get("logo"), HOST_API_FOOTBALL),
        )
