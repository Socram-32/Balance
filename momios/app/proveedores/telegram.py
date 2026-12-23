"""Envío de mensajes de texto plano por la API de bots de Telegram."""

import httpx

from . import base  # noqa: F401  (silencia el log de httpx, que incluiría el token)
from .base import ErrorProveedor


class Telegram:
    def __init__(self, token: str, chat_id: str, transporte: httpx.BaseTransport | None = None):
        self._token = token
        self._chat_id = chat_id
        self._transporte = transporte

    def enviar(self, texto: str) -> None:
        """Vuelve solo si Telegram confirmó el envío."""
        # El token va en la URL: el error se lanza fuera del except para que la
        # excepción original (que la contiene) no quede encadenada.
        error = None
        try:
            with httpx.Client(transport=self._transporte, timeout=10) as cliente:
                respuesta = cliente.post(
                    f"https://api.telegram.org/bot{self._token}/sendMessage",
                    json={"chat_id": self._chat_id, "text": texto,
                          "disable_web_page_preview": True},
                )
            if respuesta.status_code != 200:
                error = f"Telegram respondió HTTP {respuesta.status_code}"
            elif respuesta.json().get("ok") is not True:
                error = "Telegram no confirmó el envío"
        except Exception as exc:
            error = f"No se pudo enviar a Telegram ({type(exc).__name__})"
        if error:
            raise ErrorProveedor(error)
