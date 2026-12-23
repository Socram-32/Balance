"""Nombres de equipos y selecciones: cruce con resultados y escudos."""

import json
import re
import unicodedata
from pathlib import Path

from .core.modelos import Resultado, fuerzas, ponderado


def _plano(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin_acentos if not unicodedata.combining(c)).casefold()


def normalizar_equipo(nombre: str) -> str:
    """Sin acentos, mayúsculas, puntuación ni las palabras FC, CF y Club."""
    plano = _plano(nombre).replace(".", "")
    return " ".join(p for p in re.findall(r"[^\W_]+", plano) if p not in ("fc", "cf", "club"))


def _solo_alfanumerico(texto: str) -> str:
    return "".join(c for c in _plano(texto) if c.isalnum())


def claves_de(mercado: str, empate: bool) -> tuple[str, ...]:
    if mercado == "totales":
        return ("mas", "menos")
    if mercado == "ambos":
        return ("si", "no")
    if mercado == "h2h" and empate:
        return ("local", "empate", "visita")
    return ("local", "visita")


def _con_signo(linea: float) -> str:
    return f"{linea:+g}" if linea else "0"


def nombres_de(evento, mercado: str, linea: float | None) -> dict[str, str]:
    if mercado == "totales":
        return {"mas": f"Más de {linea:g}", "menos": f"Menos de {linea:g}"}
    if mercado == "ambos":
        return {"si": "Sí", "no": "No"}
    if mercado == "handicap":
        return {"local": f"{evento['local']} {_con_signo(linea)}",
                "visita": f"{evento['visita']} {_con_signo(-linea)}"}
    return {"local": evento["local"], "empate": "Empate", "visita": evento["visita"]}


class Modelos:
    """Cruce de equipos con resultados. Sin cruce exacto no hay modelo."""

    def __init__(self, filas, alias: dict):
        self._alias = {normalizar_equipo(k): normalizar_equipo(v) for k, v in alias.items()}
        self._ligas: dict[str, list[Resultado]] = {}
        self._formas: dict[tuple[str, str], set[str]] = {}
        for f in filas:
            local, visita = self.canon(f["local"]), self.canon(f["visita"])
            self._formas.setdefault((f["liga"], local), set()).add(f["local"])
            self._formas.setdefault((f["liga"], visita), set()).add(f["visita"])
            self._ligas.setdefault(f["liga"], []).append(
                Resultado(f["fecha"], local, visita, f["goles_local"], f["goles_visita"])
            )

    def canon(self, nombre: str) -> str:
        normal = normalizar_equipo(nombre)
        return self._alias.get(normal, normal)

    def cruce(self, deporte: str, local: str, visita: str) -> tuple[str, str] | None:
        """Nombres canónicos de ambos equipos, o None si no hay cruce exacto."""
        a, b = self.canon(local), self.canon(visita)
        formas = [self._formas.get((deporte, x), ()) for x in (a, b)]
        # Dos equipos distintos con el mismo nombre normalizado serían adivinar.
        if not a or not b or a == b or any(len(f) != 1 for f in formas):
            return None
        return a, b

    def resultados(self, deporte: str) -> list[Resultado]:
        return self._ligas.get(deporte, [])

    def originales(self, deporte: str, canonico: str) -> set[str]:
        return self._formas.get((deporte, canonico), set())

    def calcular(self, deporte: str, local: str, visita: str):
        """(lambdas | None, ponderado | None) usando solo resultados de esa liga."""
        equipos = self.cruce(deporte, local, visita)
        if equipos is None:
            return None, None
        a, b = equipos
        resultados = self._ligas[deporte]
        try:
            lambdas = fuerzas(resultados, a, b)
        except ValueError:
            lambdas = None
        try:
            pesos = ponderado(resultados, a, b)
        except ValueError:
            pesos = None
        return lambdas, pesos


# Escudos oficiales de Liga MX servidos por API-Football; no requieren clave.
ESCUDOS_LIGAMX = json.loads(
    (Path(__file__).parent / "datos" / "escudos_ligamx.json").read_text(encoding="utf-8"))


class Escudos:
    """Escudo por equipo: ESCUDOS, luego API-Football y, en Liga MX, la lista incluida."""

    def __init__(self, filas, alias: dict, propios: dict):
        self._canon = Modelos([], alias).canon
        self._propios: dict[str, set[str]] = {}
        for nombre, url in propios.items():
            self._propios.setdefault(self._canon(nombre), set()).add(url)
        self._ligamx: dict[str, set[str]] = {}
        for nombre, url in ESCUDOS_LIGAMX.items():
            self._ligamx.setdefault(self._canon(nombre), set()).add(url)
        self._equipos: dict[tuple[str, str], dict[str, str | None]] = {}
        for f in filas:
            clave = (f["liga"], self._canon(f["nombre"]))
            self._equipos.setdefault(clave, {})[f["nombre"]] = f["escudo"]

    def de_partido(self, deporte: str, local: str, visita: str) -> dict:
        a, b = self._canon(local), self._canon(visita)
        if a == b:
            return {"local": None, "visita": None}
        return {"local": self._de(deporte, a), "visita": self._de(deporte, b)}

    def _de(self, deporte: str, equipo: str) -> str | None:
        if not equipo:
            return None
        if equipo in self._propios:
            urls = self._propios[equipo]
        else:  # dos nombres distintos que coinciden serían adivinar
            urls = self._equipos.get((deporte, equipo), {}).values()
            if set(urls) <= {None} and deporte == "soccer_mexico_ligamx":
                urls = self._ligamx.get(equipo, set())
        return next(iter(urls)) if len(urls) == 1 else None
