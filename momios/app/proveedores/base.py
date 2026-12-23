"""Interfaz común de los proveedores de datos."""

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from urllib.parse import urlsplit

# httpx registra la URL completa (con apiKey) en nivel INFO.
for _nombre in ("httpx", "httpcore"):
    logging.getLogger(_nombre).setLevel(logging.WARNING)


HOST_API_FOOTBALL = re.compile(r"media(-\d+)?\.api-sports\.io")


def url_imagen(url, hosts: re.Pattern | None = None) -> str | None:
    """La URL si es https, sin usuario ni puerto y de un host permitido; si no, None."""
    # Espacios, controles y "\" los interpreta distinto el navegador que urlsplit.
    if not isinstance(url, str) or "\\" in url or any(c <= " " or c == "\x7f" for c in url):
        return None
    try:
        partes = urlsplit(url)
        host = partes.hostname
    except ValueError:
        return None
    if partes.scheme != "https" or not host or partes.netloc.lower() != host:
        return None
    if hosts is not None and not hosts.fullmatch(host):
        return None
    return url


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
    mercado: str  # "h2h", "totales", "handicap" o "ambos"
    linea: float | None  # en handicap, siempre la del local
    seleccion: str  # local, empate, visita, mas, menos, si, no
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
    escudo_local: str | None = None
    escudo_visita: str | None = None


@dataclass
class Descarga:
    eventos: list[EventoProveedor] = field(default_factory=list)
    casas: dict[str, str] = field(default_factory=dict)  # clave -> nombre
    cuota_restante: int | None = None
    avisos: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MarcadorProveedor:
    externo: str
    deporte: str
    liga: str
    inicio: str
    local: str
    visita: str
    goles_local: int | None  # None: el proveedor aún no publica marcador
    goles_visita: int | None
    visto: str
    finalizado: bool = False
    minuto: int | None = None


@dataclass(frozen=True)
class Lesion:
    equipo: str
    jugador: str
    motivo: str
    foto: str | None = None
    escudo: str | None = None  # del equipo


class ProveedorMomios(Protocol):
    def obtener(self, deportes: tuple[str, ...]) -> Descarga: ...


class ProveedorResultados(Protocol):
    def obtener(self, deporte: str, liga: int, temporada: int) -> list[ResultadoProveedor]: ...
