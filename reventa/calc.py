from dataclasses import dataclass


@dataclass
class Resultado:
    utilidad: float
    roi: float
    ok: bool


def evaluar(costo, venta, cfg):
    c = cfg["canal"]
    neto = venta * (1 - c["comision_pct"] - c.get("iva_pct", 0)) - c["cargo_fijo"] - c["envio"]
    utilidad = neto - costo
    roi = utilidad / costo if costo else 0
    ok = (
        costo <= cfg["presupuesto_por_articulo"]
        and utilidad >= cfg["utilidad_minima"]
        and roi >= cfg["roi_minimo"]
    )
    return Resultado(round(utilidad, 2), round(roi, 3), ok)
