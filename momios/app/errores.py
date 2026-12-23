"""Error con código HTTP y mensaje apto para mostrar al usuario."""


class ErrorApp(Exception):
    def __init__(self, codigo: int, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
