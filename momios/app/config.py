"""Configuración desde el entorno y un archivo .env opcional."""

import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from .proveedores.base import url_imagen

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
    escudos: dict = field(default_factory=dict)  # nombre de equipo -> url https
    db_path: Path | None = None
    puerto: int = 8000
    handicap: bool = False
    ambos: bool = False
    en_vivo: bool = False
    lesiones: bool = False
    telegram_token: str = field(default="", repr=False)
    telegram_chat_id: str = field(default="", repr=False)
    alerta_ev_min: float = 0.03
    zona_horaria: str = "America/Mexico_City"
    cierre_auto: bool = False
    resultados_auto: bool = False
    avisos: tuple[str, ...] = ()

    @property
    def demo(self) -> bool:
        return not self.odds_api_key

    @property
    def funciones(self) -> dict[str, bool]:
        """Extras disponibles. En demo, todos."""
        if self.demo:
            return {"vivo": True, "lesiones": True, "ambos": True, "handicap": True}
        return {
            "vivo": self.en_vivo,
            "lesiones": self.lesiones and bool(self.api_football_key),
            "ambos": self.ambos,
            "handicap": self.handicap,
        }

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


def _interruptor(valores, clave, avisos: list) -> bool:
    texto = valores.get(clave, "").lower()
    if texto in ("1", "true", "si", "sí"):
        return True
    if texto not in ("", "0", "false", "no"):
        avisos.append(f"{clave} debe ser 0 o 1; queda apagado.")
    return False


def _objeto_json(texto: str, nombre: str, avisos: list) -> dict:
    try:
        dato = json.loads(texto)
        if not isinstance(dato, dict):
            raise ValueError
        return dato
    except ValueError:
        avisos.append(f"{nombre} no es un objeto JSON válido; se ignora.")
        return {}


def _archivo_json(valores: dict, clave: str, avisos: list) -> dict:
    """Objeto JSON del archivo cuya ruta está en `clave`."""
    if not valores.get(clave):
        return {}
    ruta = Path(valores[clave])
    ruta = ruta if ruta.is_absolute() else RAIZ / ruta
    try:
        return _objeto_json(ruta.read_text(encoding="utf-8-sig"), clave, avisos)
    except (OSError, UnicodeError):
        avisos.append(f"No se pudo leer el archivo de {clave}.")
        return {}


def zona(nombre: str) -> ZoneInfo | None:
    """La zona horaria, o None si no existe (o faltan los datos de zonas)."""
    try:
        return ZoneInfo(nombre)
    except (KeyError, ValueError, OSError):  # ZoneInfoNotFoundError es un KeyError
        return None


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

    alias = _archivo_json(valores, "ALIAS_EQUIPOS", avisos)
    alias = {k: v for k, v in alias.items() if isinstance(v, str)}

    escudos = {}
    for equipo, url in _archivo_json(valores, "ESCUDOS", avisos).items():
        if url_imagen(url):
            escudos[equipo] = url
        else:
            avisos.append(f"El escudo de {equipo} no es una URL https válida; se ignora.")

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

    interruptores = {
        nombre: _interruptor(valores, nombre.upper(), avisos)
        for nombre in (
            "handicap", "ambos", "en_vivo", "lesiones", "cierre_auto", "resultados_auto")
    }
    if interruptores["lesiones"] and not valores.get("API_FOOTBALL_KEY"):
        avisos.append("LESIONES=1 requiere API_FOOTBALL_KEY; no se consultan lesiones.")

    zona_horaria = valores.get("ZONA_HORARIA") or "America/Mexico_City"
    if zona(zona_horaria) is None:
        avisos.append("ZONA_HORARIA no es válida o faltan los datos de zonas; "
                      "las alertas muestran la hora en UTC.")
    token = valores.get("TELEGRAM_TOKEN", "")
    chat = valores.get("TELEGRAM_CHAT_ID", "")
    if bool(token) != bool(chat):
        avisos.append("Las alertas de Telegram requieren TELEGRAM_TOKEN y TELEGRAM_CHAT_ID.")

    return Config(
        **interruptores,
        telegram_token=token,
        telegram_chat_id=chat,
        alerta_ev_min=_numero(valores, "ALERTA_EV_MIN", 0.03, float, 0.0),
        zona_horaria=zona_horaria,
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
        escudos=escudos,
        afiliados=afiliados,
        db_path=Path(valores["DB_PATH"]) if valores.get("DB_PATH") else None,
        puerto=puerto,
        avisos=tuple(avisos),
    )
