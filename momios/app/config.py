"""Configuración desde el entorno y un archivo .env opcional."""

import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    odds_api_key: str = field(default="", repr=False)
    api_football_key: str = field(default="", repr=False)
    deportes: tuple[str, ...] = ("soccer_mexico_ligamx",)
    regiones: str = "us,eu"
    casa_sharp: str = "pinnacle"
    ev_minimo: float = 0.02
    minutos_vigencia: int = 180
    minutos_actualizar: int = 0
    ligas_football: tuple[tuple[str, int, int], ...] = (("soccer_mexico_ligamx", 262, 2026),)
    alias_equipos: dict = field(default_factory=dict)
    afiliados: dict = field(default_factory=dict)
    db_path: Path | None = None
    puerto: int = 8000
    avisos: tuple[str, ...] = ()

    @property
    def demo(self) -> bool:
        return not self.odds_api_key

    @property
    def ruta_db(self) -> Path:
        """Demo y datos reales nunca comparten archivo."""
        if self.demo:
            return (Path(self.db_path).parent if self.db_path else RAIZ) / "demo.db"
        return Path(self.db_path) if self.db_path else RAIZ / "momios.db"


def leer_env(ruta: Path) -> dict[str, str]:
    valores = {}
    if not ruta.is_file():
        return valores
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.removeprefix("export ").split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        else:
            valor = re.split(r"(?:^|\s+)#", valor)[0].strip()
        valores[clave.strip()] = valor
    return valores


def _numero(valores, clave, defecto, tipo, minimo):
    texto = valores.get(clave, "")
    if not texto:
        return defecto
    try:
        numero = tipo(texto)
    except ValueError:
        raise ValueError(f"{clave} debe ser un número") from None
    if not math.isfinite(numero) or numero < minimo:
        raise ValueError(f"{clave} debe ser mayor o igual a {minimo}")
    return numero


def _objeto_json(texto: str, nombre: str, avisos: list) -> dict:
    try:
        dato = json.loads(texto)
        if not isinstance(dato, dict):
            raise ValueError
        return dato
    except ValueError:
        avisos.append(f"{nombre} no es un objeto JSON válido; se ignora.")
        return {}


def cargar_config(entorno: dict | None = None, ruta_env: Path | None = None) -> Config:
    valores = leer_env(ruta_env or RAIZ / ".env")
    valores.update(os.environ if entorno is None else entorno)
    valores = {k: v.strip() for k, v in valores.items()}
    avisos: list[str] = []

    deportes = tuple(
        d.strip() for d in (valores.get("DEPORTES") or "soccer_mexico_ligamx").split(",") if d.strip()
    )
    if not all(re.fullmatch(r"[a-z0-9_]+", d) for d in deportes):
        raise ValueError("DEPORTES solo admite claves como soccer_mexico_ligamx")

    ligas = []
    for parte in (valores.get("LIGAS_FOOTBALL") or "soccer_mexico_ligamx:262:2026").split(","):
        try:
            deporte, liga, temporada = parte.strip().split(":")
            ligas.append((deporte, int(liga), int(temporada)))
        except ValueError:
            avisos.append("LIGAS_FOOTBALL tiene una entrada inválida (formato deporte:liga:temporada).")

    alias = {}
    ruta_alias = valores.get("ALIAS_EQUIPOS", "")
    if ruta_alias:
        ruta = Path(ruta_alias)
        ruta = ruta if ruta.is_absolute() else RAIZ / ruta
        try:
            alias = _objeto_json(ruta.read_text(encoding="utf-8-sig"), "ALIAS_EQUIPOS", avisos)
        except (OSError, UnicodeError):
            avisos.append("No se pudo leer el archivo de ALIAS_EQUIPOS.")
    alias = {k: v for k, v in alias.items() if isinstance(v, str)}

    afiliados = {}
    if valores.get("AFILIADOS"):
        for casa, url in _objeto_json(valores["AFILIADOS"], "AFILIADOS", avisos).items():
            if isinstance(url, str) and url.startswith("https://"):
                afiliados[casa.lower()] = url
            else:
                avisos.append(f"El enlace de afiliado de {casa} no es https; se ignora.")

    puerto = _numero(valores, "PUERTO", 8000, int, 1)
    if puerto > 65535:
        raise ValueError("PUERTO fuera de rango")

    return Config(
        odds_api_key=valores.get("ODDS_API_KEY", ""),
        api_football_key=valores.get("API_FOOTBALL_KEY", ""),
        deportes=deportes,
        regiones=valores.get("REGIONES") or "us,eu",
        casa_sharp=(valores.get("CASA_SHARP") or "pinnacle").lower(),
        ev_minimo=_numero(valores, "EV_MINIMO", 0.02, float, 0.0),
        minutos_vigencia=_numero(valores, "MINUTOS_VIGENCIA", 180, int, 1),
        minutos_actualizar=_numero(valores, "MINUTOS_ACTUALIZAR", 0, int, 0),
        ligas_football=tuple(ligas),
        alias_equipos=alias,
        afiliados=afiliados,
        db_path=Path(valores["DB_PATH"]) if valores.get("DB_PATH") else None,
        puerto=puerto,
        avisos=tuple(avisos),
    )
