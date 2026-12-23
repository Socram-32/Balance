"""API HTTP (FastAPI). Pensada para escuchar solo en 127.0.0.1."""

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from .config import Config
from .programador import Programador
from .proveedores.base import ahora
from .servicio import ErrorApp, Servicio

ESTATICOS = Path(__file__).resolve().parent / "static"
HOSTS_LOCALES = {"127.0.0.1", "localhost", "::1"}
MENSAJES = {404: "No encontrado.", 405: "Método no permitido."}


def _error(codigo: int, mensaje: str) -> JSONResponse:
    return JSONResponse({"detail": mensaje}, status_code=codigo)


def _host_local(host: str) -> bool:
    try:
        partes = urlsplit(f"//{host}")
        partes.port  # un puerto inválido lanza ValueError
        return partes.hostname in HOSTS_LOCALES and partes.netloc == host and "@" not in host
    except ValueError:
        return False


def crear_app(config: Config, transporte: httpx.BaseTransport | None = None, reloj=ahora) -> FastAPI:
    servicio = Servicio(config, transporte, reloj)

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        detener = threading.Event()
        if config.minutos_actualizar > 0 or config.cierre_auto:
            programador = Programador(servicio, reloj)
            threading.Thread(target=programador.correr, args=(detener,), daemon=True).start()
        yield
        detener.set()

    app = FastAPI(title="Momios", lifespan=ciclo, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.servicio = servicio

    @app.middleware("http")
    async def proteger(request: Request, call_next):
        host = request.headers.get("host", "")
        if not _host_local(host):  # frena DNS rebinding
            return _error(400, "Cabecera Host no permitida.")
        if request.method == "POST":
            tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if tipo != "application/json":
                return _error(415, "Se requiere Content-Type: application/json.")
            origen = request.headers.get("origin")
            if origen is not None and origen != f"http://{host}":
                return _error(403, "Origen no permitido.")
        return await call_next(request)

    @app.exception_handler(ErrorApp)
    async def error_app(request, exc: ErrorApp):
        return _error(exc.codigo, exc.mensaje)

    @app.exception_handler(HTTPException)
    async def error_http(request, exc: HTTPException):
        return _error(exc.status_code, MENSAJES.get(exc.status_code, "Solicitud no válida."))

    @app.exception_handler(RequestValidationError)
    async def error_validacion(request, exc):
        return _error(422, "Parámetros no válidos.")

    @app.exception_handler(Exception)
    async def error_interno(request, exc):
        logging.getLogger("momios").error("Error interno: %s", type(exc).__name__)
        return _error(500, "Error interno.")

    @app.get("/")
    def inicio():
        indice = ESTATICOS / "index.html"
        if not indice.is_file():
            raise HTTPException(404)
        return FileResponse(indice)

    app.mount("/static", StaticFiles(directory=ESTATICOS, check_dir=False), name="static")

    @app.get("/api/estado")
    def estado():
        return servicio.estado()

    @app.get("/api/eventos")
    def eventos(deporte: str | None = None):
        return servicio.eventos(deporte)

    @app.get("/api/eventos/{evento_id}")
    def evento(evento_id: int):
        return servicio.evento(evento_id)

    @app.get("/api/eventos/{evento_id}/estadisticas")
    def estadisticas(evento_id: int):
        return servicio.estadisticas(evento_id)

    @app.get("/api/eventos/{evento_id}/historial")
    def historial(evento_id: int, mercado: str = "h2h", seleccion: str = "local",
                  linea: str | None = None):
        return servicio.historial(evento_id, mercado, seleccion, linea)

    @app.get("/api/valor")
    def valor(metodo: str = "sharp", ev_min: float | None = None):
        return servicio.valor(metodo, ev_min)

    @app.get("/api/arbitrajes")
    def arbitrajes():
        return servicio.arbitrajes()

    @app.get("/api/rendimiento")
    def rendimiento(metodo: str = "sharp"):
        return servicio.rendimiento(metodo)

    @app.post("/api/alertas/prueba")
    def alerta_prueba():
        return servicio.alertas.probar()

    @app.post("/api/actualizar")
    def actualizar():
        return servicio.actualizar()

    @app.post("/api/vivo")
    def vivo():
        return servicio.actualizar_vivo()

    @app.post("/api/momios")
    async def momios(request: Request):
        try:
            cuerpo = await request.json()
        except (ValueError, RecursionError):
            raise ErrorApp(422, "El cuerpo no es JSON válido.") from None
        return await run_in_threadpool(servicio.capturar, cuerpo)

    return app
