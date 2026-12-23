"""Resultados finalizados desde API-Football (v3)."""

import httpx

from .base import ErrorProveedor, ResultadoProveedor, normalizar_fecha

URL = "https://v3.football.api-sports.io/fixtures"


class ApiFootball:
    def __init__(self, clave: str, transporte: httpx.BaseTransport | None = None):
        self._clave = clave
        self._transporte = transporte

    def obtener(self, deporte: str, liga: int, temporada: int) -> list[ResultadoProveedor]:
        error = None
        try:
            with httpx.Client(transport=self._transporte, timeout=20) as cliente:
                respuesta = cliente.get(
                    URL,
                    params={"league": liga, "season": temporada, "status": "FT"},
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
                    resultados = [
                        r for f in datos["response"] if (r := self._resultado(deporte, f))
                    ]
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError) as exc:
            error = f"No se pudo conectar con API-Football ({type(exc).__name__})"
        except (KeyError, TypeError, ValueError, AttributeError):
            error = "API-Football devolvió un formato inesperado"
        if error:
            raise ErrorProveedor(error)
        return resultados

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
        )
