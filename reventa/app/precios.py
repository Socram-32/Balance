def utilidad(costo, venta, canal, envio=True):
    """Utilidad neta tras comisión (+IVA sobre comisión), cargo fijo y envío."""
    fijo = canal.get("cargo_fijo", 0) if venta < canal.get("cargo_fijo_hasta", 10**9) else 0
    com = venta * canal["comision_pct"] * (1 + canal.get("iva_comision", 0.16))
    ship = canal.get("envio", 0) if envio else 0
    return round(venta - com - fijo - ship - costo, 2)


def evaluar(costo, ventas, cfg):
    """ventas = {'mercadolibre': precio|None, 'amazon': precio|None}. Devuelve mejor canal y banderas."""
    res = {}
    for nombre, v in ventas.items():
        if v:
            res[nombre] = utilidad(costo, v, cfg["canales"][nombre])
    if not res:
        return {"mejor": None, "utilidad": None, "roi": None, "ok": False, "por_canal": {}}
    mejor = max(res, key=res.get)
    u = res[mejor]
    roi = u / costo if costo else 0
    ok = costo <= cfg["presupuesto_por_articulo"] and u >= cfg["utilidad_minima"] and roi >= cfg["roi_minimo"]
    return {"mejor": mejor, "utilidad": u, "roi": round(roi, 3), "ok": ok, "por_canal": res}
