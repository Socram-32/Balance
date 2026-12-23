"""Interfaz común de los proveedores de datos."""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

# httpx registra la URL completa (con apiKey) en nivel INFO.
for _nombre in ("httpx", "httpcore"):
    logging.getLogger(_nombre).setLevel(logging.WARNING)


class ErrorProveedor(Exception):
    """Fallo de un proveedor. El mensaje nunca contiene claves."""


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def a_iso(momento: datetime) -> str:
    return momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalizar_fecha(texto: str) -> str:
    momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return a_iso(momento)


@dataclass(frozen=True)
class Precio:
    casa: str
    mercado: str  # "h2h" o "totales"
    linea: float | None
    seleccion: str  # local, empate, visita, mas, menos
    decimal: float
    visto: str | None = None  # última vez que el proveedor lo confirmó con la casa


@dataclass(frozen=True)
class EventoProveedor:
    externo: str
    deporte: str
    liga: str
    inicio: str
    local: str
    visita: str
    precios: tuple[Precio, ...] = ()


@dataclass(frozen=True)
class ResultadoProveedor:
    liga: str  # clave del deporte al que alimenta
    fecha: str
    local: str
    visita: str
    goles_local: int
    goles_visita: int


@dataclass
class Descarga:
    eventos: list[EventoProveedor] = field(default_factory=list)
    casas: dict[str, str] = field(default_factory=dict)  # clave -> nombre
    cuota_restante: int | None = None


class ProveedorMomios(Protocol):
    def obtener(self, deportes: tuple[str, ...]) -> Descarga: ...


class ProveedorResultados(Protocol):
    def obtener(self, deporte: str, liga: int, temporada: int) -> list[ResultadoProveedor]: ...
