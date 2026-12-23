"""Alertas de value bets (método sharp) por Telegram."""

import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from . import db
from .config import Config, zona
from .core.momios import decimal_a_americano
from .errores import ErrorApp
from .proveedores.base import ErrorProveedor, a_iso
from .proveedores.telegram import Telegram

registro = logging.getLogger("momios")

MAXIMO = 10
SUBIDA_PARA_REPETIR = 0.02
SEGUNDOS_ENTRE_PRUEBAS = 30
DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")


def _momio(decimal: float) -> str:
    return f"{decimal_a_americano(decimal):+d} ({decimal:.2f})"


def _clave(a: dict) -> tuple:
    return (a["evento_id"], a["mercado"], db.clave_linea(a["linea"]), a["seleccion"], a["casa"])


class Alertas:
    def __init__(self, config: Config, ruta: Path,
                 transporte: httpx.BaseTransport | None, reloj):
        self.config = config
        self.ruta = ruta
        self.reloj = reloj
        self.aviso: str | None = None
        self.activas = bool(config.telegram_token and config.telegram_chat_id)
        self._telegram = Telegram(config.telegram_token, config.telegram_chat_id, transporte)
        self._zona = zona(config.zona_horaria)
        self._prueba_candado = threading.Lock()
        self._ultima_prueba: datetime | None = None

    def estado(self) -> dict:
        with db.conexion(self.ruta) as con:
            ultima = db.leer_meta(con, "ultima_alerta")
        return {"telegram": self.activas, "ev_min": self.config.alerta_ev_min, "ultima": ultima}

    def probar(self) -> dict:
        if not self.activas:
            raise ErrorApp(404, "Las alertas de Telegram no están configuradas.")
        with self._prueba_candado:
            momento = self.reloj()
            if (self._ultima_prueba is not None and momento - self._ultima_prueba
                    < timedelta(seconds=SEGUNDOS_ENTRE_PRUEBAS)):
                raise ErrorApp(429, "Espera 30 segundos antes de enviar otra prueba.")
            self._ultima_prueba = momento
        try:
            self._telegram.enviar("Momios: mensaje de prueba de las alertas.")
        except ErrorProveedor as exc:
            raise ErrorApp(502, str(exc)) from None
        return {"enviado": True}

    def evaluar(self, analisis: list[tuple]) -> None:
        """Un mensaje con las novedades. Nunca lanza: un fallo se reintenta después."""
        if not self.activas or self.config.demo:
            return
        try:
            self._evaluar(analisis)
        except ErrorProveedor as exc:
            self.aviso = f"Falló la alerta de Telegram: {exc}"
        except Exception as exc:
            registro.error("Fallo al preparar la alerta: %s", type(exc).__name__)
            self.aviso = "Falló la alerta de Telegram."

    def _candidatas(self, analisis: list[tuple]) -> list[dict]:
        momento = a_iso(self.reloj())
        salida = []
        for e, mercados in analisis:
            if e["inicio"] <= momento:
                continue
            for m in mercados:
                selecciones = {s["clave"]: s for s in m["selecciones"]}
                for c in m["casas"]:
                    for seleccion, momio in c["momios"].items():
                        ev = momio["ev_sharp"]
                        if ev is None or ev <= 0 or ev < self.config.alerta_ev_min:
                            continue
                        salida.append({
                            "evento_id": e["id"], "local": e["local"], "visita": e["visita"],
                            "inicio": e["inicio"], "mercado": m["mercado"], "linea": m["linea"],
                            "seleccion": seleccion, "nombre": selecciones[seleccion]["nombre"],
                            "casa": c["casa"], "decimal": momio["decimal"], "ev": ev,
                            "justo": 1 / selecciones[seleccion]["p_sharp"],
                        })
        return salida

    def _evaluar(self, analisis: list[tuple]) -> None:
        candidatas = self._candidatas(analisis)
        with db.conexion(self.ruta) as con:
            avisadas = {
                tuple(f)[:5]: f["ev"] for f in con.execute(
                    "SELECT evento_id,mercado,linea_clave,seleccion,casa,ev FROM alertas")
            }
            casas = dict(con.execute("SELECT clave, nombre FROM casas").fetchall())
        nuevas = sorted(
            (a for a in candidatas
             if _clave(a) not in avisadas
             or a["ev"] - avisadas[_clave(a)] >= SUBIDA_PARA_REPETIR - 1e-9),
            key=lambda a: -a["ev"],
        )
        if not nuevas:
            self.aviso = None
            return
        listadas = nuevas[:MAXIMO]
        # El envío va fuera de cualquier transacción; se marca solo si se confirmó.
        self._telegram.enviar(self._texto(listadas, len(nuevas) - len(listadas), casas))
        momento = a_iso(self.reloj())
        with db.conexion(self.ruta, escritura=True) as con:
            con.executemany(
                "INSERT OR REPLACE INTO alertas VALUES(?,?,?,?,?,?,?)",
                [(*_clave(a), a["ev"], momento) for a in listadas],
            )
            db.guardar_meta(con, "ultima_alerta", momento)
        self.aviso = None

    def _hora(self, inicio: str) -> str:
        momento = datetime.fromisoformat(inicio.replace("Z", "+00:00"))
        local = momento.astimezone(self._zona or timezone.utc)
        nombre = self.config.zona_horaria if self._zona else "UTC"
        return f"{DIAS[local.weekday()]} {local:%d/%m %H:%M} ({nombre})"

    def _texto(self, apuestas: list[dict], resto: int, casas: dict) -> str:
        bloques = ["Apuestas con valor"]
        for a in apuestas:
            bloques.append(
                f"{a['local']} vs {a['visita']}\n"
                f"{self._hora(a['inicio'])}\n"
                f"{a['nombre']}: {casas.get(a['casa'], a['casa'])} @ {_momio(a['decimal'])}\n"
                f"EV +{a['ev']:.1%} · precio justo {_momio(a['justo'])}"
            )
        if resto:
            bloques.append(f"y {resto} más")
        cierre = "Confirma el momio antes de apostar. +18"
        # Telegram admite 4096 caracteres; el aviso final nunca se recorta.
        return "\n\n".join(bloques)[:4000] + "\n\n" + cierre
