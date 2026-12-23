"""Liquidación de apuestas con el marcador final. Funciones puras."""

import math

SELECCIONES = {
    "h2h": ("local", "empate", "visita"),
    "totales": ("mas", "menos"),
    "handicap": ("local", "visita"),
    "ambos": ("si", "no"),
}


def _signo(x: float) -> float:
    return 1.0 if x > 0 else -1.0 if x < 0 else 0.0


def liquidar(mercado: str, linea: float | None, seleccion: str, goles_local: int,
             goles_visita: int, *, empate: bool = True) -> float:
    """Fracción ganada: 1 gana, 0.5 media ganada, 0 devolución, -0.5 media perdida, -1 pierde.

    `linea` en handicap es la del local. `empate=False` (deporte sin empate)
    devuelve el h2h a local o visita si el marcador queda igualado.
    """
    if seleccion not in SELECCIONES.get(mercado, ()):
        raise ValueError(f"selección inválida: {mercado}/{seleccion}")
    for goles in (goles_local, goles_visita):
        if not math.isfinite(goles) or goles < 0 or goles != int(goles):
            raise ValueError(f"marcador inválido: {goles}")

    diferencia = goles_local - goles_visita
    if mercado == "h2h":
        if diferencia == 0 and not empate:
            return 0.0
        ganadora = "local" if diferencia > 0 else "visita" if diferencia < 0 else "empate"
        return 1.0 if seleccion == ganadora else -1.0
    if mercado == "ambos":
        anotaron = goles_local > 0 and goles_visita > 0
        return 1.0 if anotaron == (seleccion == "si") else -1.0

    if linea is None or not math.isfinite(linea) or linea * 4 % 1:
        raise ValueError(f"línea inválida: {linea}")
    # Una línea de cuarto es media apuesta en cada línea vecina.
    lineas = (linea - 0.25, linea + 0.25) if linea * 2 % 1 else (linea,)
    if mercado == "totales":
        total = goles_local + goles_visita
        partes = [_signo(total - x if seleccion == "mas" else x - total) for x in lineas]
    else:
        lado = 1 if seleccion == "local" else -1
        partes = [_signo(lado * (diferencia + x)) for x in lineas]
    return sum(partes) / len(partes)


def ganancia(fraccion: float, decimal: float) -> float:
    """Unidades ganadas o perdidas por cada unidad apostada."""
    return fraccion * (decimal - 1) if fraccion > 0 else fraccion
