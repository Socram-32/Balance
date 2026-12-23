"""Arranque: python -m app"""

import sys

import uvicorn

from .config import cargar_config
from .web import crear_app


def main() -> None:
    try:
        config = cargar_config()
        app = crear_app(config)
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(f"No se pudo arrancar: {exc}")
    modo = "DEMO (datos ficticios)" if config.demo else "datos reales"
    print(f"Momios en modo {modo}: http://127.0.0.1:{config.puerto}")
    uvicorn.run(app, host="127.0.0.1", port=config.puerto)


if __name__ == "__main__":
    main()
