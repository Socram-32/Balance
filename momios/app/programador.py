"""Actualizaciones automáticas: cada MINUTOS_ACTUALIZAR y cerca del inicio (CIERRE_AUTO)."""

import logging
import threading
from datetime import datetime, timedelta

from . import db
from .errores import ErrorApp
from .proveedores.base import a_iso

registro = logging.getLogger("momios")

SEGUNDOS_REVISION = 60
MINUTOS_CIERRE = 10
MINUTOS_REINTENTO = 5


class Programador:
    """Usa `servicio.actualizar`, cuyo candado impide dos actualizaciones a la vez."""

    def __init__(self, servicio, reloj):
        self.servicio = servicio
        self.config = servicio.config
        self.reloj = reloj
        self._periodica = reloj()  # la primera periódica espera un intervalo completo
        self._reintentar: datetime | None = None

    def correr(self, detener: threading.Event) -> None:
        while not detener.wait(SEGUNDOS_REVISION):
            try:
                self.revisar()
            except Exception as exc:  # el hilo no debe morir
                registro.error("Fallo en el programador: %s", type(exc).__name__)

    def _toca_periodica(self, momento: datetime) -> bool:
        minutos = self.config.minutos_actualizar
        return minutos > 0 and momento - self._periodica >= timedelta(minutes=minutos)

    def _toca_cierre(self, momento: datetime) -> bool:
        if not self.config.cierre_auto:
            return False
        margen = timedelta(minutes=MINUTOS_CIERRE)
        with db.conexion(self.servicio.ruta) as con:
            ultima = db.leer_meta(con, "ultima_actualizacion")
            if ultima and ultima >= a_iso(momento - margen):
                return False
            marcas = ",".join("?" * len(self.servicio.deportes))
            return con.execute(
                f"SELECT 1 FROM eventos WHERE inicio>? AND inicio<=? AND deporte IN ({marcas}) "
                "LIMIT 1",
                (a_iso(momento), a_iso(momento + margen), *self.servicio.deportes),
            ).fetchone() is not None

    def revisar(self) -> bool:
        """Actualiza si toca. Devuelve True si actualizó."""
        momento = self.reloj()
        if self._reintentar is not None and momento < self._reintentar:
            return False
        periodica = self._toca_periodica(momento)
        if not periodica and not self._toca_cierre(momento):
            return False
        try:
            self.servicio.actualizar()
        except ErrorApp as exc:
            if exc.codigo != 409:  # 409: ya hay otra en curso, no es un fallo
                self._fallo(momento, f"Falló la actualización automática: {exc.mensaje}")
            return False
        except Exception as exc:
            registro.error("Fallo en la actualización automática: %s", type(exc).__name__)
            self._fallo(momento, "Falló la actualización automática.")
            return False
        self._periodica = momento
        self._reintentar = None
        self.servicio.aviso_automatico = None
        return True

    def _fallo(self, momento: datetime, aviso: str) -> None:
        self._reintentar = momento + timedelta(minutes=MINUTOS_REINTENTO)
        self.servicio.aviso_automatico = aviso
