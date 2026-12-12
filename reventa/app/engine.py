"""Ciclo completo: tiendas → ofertas de liquidación → comparación con ML/Amazon → utilidad → alerta."""
import json
import time
from . import db as D, extract, mercado
from .precios import evaluar

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from agentes import avisador  # noqa: E402

REVISAR_CADA = 12 * 3600


def _es_liquidacion(p, pagina, cfg):
    if pagina.get("liquidacion"):
        return True
    return bool(p["precio_antes"]) and (1 - p["precio"] / p["precio_antes"]) >= cfg["descuento_minimo"]


def escanear_tiendas(cfg, descargar):
    for t in cfg["tiendas"]:
        for pag in t["paginas"]:
            try:
                for p in extract.productos(descargar(pag["url"]), pag["url"]):
                    if _es_liquidacion(p, pag, cfg):
                        yield t["nombre"], p
            except Exception as e:
                yield t["nombre"], {"error": f"{pag['url']}: {e}"}


def procesar(cfg, db, tienda, p, descargar, presupuesto_comparaciones):
    t = D.ahora()
    clave = f"{tienda}|{p['url'] or p['titulo']}"
    fila = db.execute("select * from ofertas where clave=?", (clave,)).fetchone()
    desc = round(1 - p["precio"] / p["precio_antes"], 3) if p["precio_antes"] else None
    if fila and fila["precio"] == p["precio"] and t - (fila["comparado_en"] or 0) < REVISAR_CADA:
        db.execute("update ofertas set ultima_vez=? where clave=?", (t, clave))
        return 0
    if presupuesto_comparaciones <= 0:
        return 0
    c = mercado.comparar(p["titulo"], descargar)
    ml, am = c["mercadolibre"], c["amazon"]
    estr = cfg.get("estrategia_precio", "p25")
    ventas = {"mercadolibre": ml and ml[estr if estr in ml else "p25"], "amazon": am and am[estr if estr in am else "p25"]}
    ev = evaluar(p["precio"], ventas, cfg)
    pc = ev["por_canal"]
    nuevo_ok = ev["ok"] and not (fila and fila["notificado"] and fila["precio"] == p["precio"])
    db.execute("""insert into ofertas (clave,tienda,titulo,url,precio,precio_antes,descuento,primera_vez,ultima_vez,comparado_en,
        ml_n,ml_mediana,ml_p25,ml_url,am_n,am_mediana,am_p25,am_url,venta_ml,venta_am,util_ml,util_am,mejor,utilidad,roi,ok,notificado)
        values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)
        on conflict(clave) do update set precio=excluded.precio, precio_antes=excluded.precio_antes, descuento=excluded.descuento,
        ultima_vez=excluded.ultima_vez, comparado_en=excluded.comparado_en,
        ml_n=excluded.ml_n, ml_mediana=excluded.ml_mediana, ml_p25=excluded.ml_p25, ml_url=excluded.ml_url,
        am_n=excluded.am_n, am_mediana=excluded.am_mediana, am_p25=excluded.am_p25, am_url=excluded.am_url,
        venta_ml=excluded.venta_ml, venta_am=excluded.venta_am, util_ml=excluded.util_ml, util_am=excluded.util_am,
        mejor=excluded.mejor, utilidad=excluded.utilidad, roi=excluded.roi, ok=excluded.ok""",
               (clave, tienda, p["titulo"], p["url"], p["precio"], p["precio_antes"], desc, t, t, t,
                ml and ml["n"], ml and ml["mediana"], ml and ml["p25"], ml and ml["url"],
                am and am["n"], am and am["mediana"], am and am["p25"], am and am["url"],
                ventas["mercadolibre"], ventas["amazon"], pc.get("mercadolibre"), pc.get("amazon"),
                ev["mejor"], ev["utilidad"], ev["roi"], int(ev["ok"])))
    if nuevo_ok:
        class R:  # compatibilidad con avisador.avisar
            utilidad, roi = ev["utilidad"], ev["roi"]
        avisador.avisar(cfg, {"titulo": p["titulo"], "tienda": tienda, "precio": p["precio"], "url": p["url"]},
                        ventas[ev["mejor"]], R)
        db.execute("update ofertas set notificado=1 where clave=?", (clave,))
    return 1


def ciclo(cfg, db, descargar):
    comp, vistas, errores = cfg.get("max_comparaciones_por_ciclo", 25), 0, []
    for tienda, p in escanear_tiendas(cfg, descargar):
        if "error" in p:
            errores.append(p["error"])
            continue
        vistas += 1
        comp -= procesar(cfg, db, tienda, p, descargar, comp)
        db.commit()
    D.estado(db, "ultimo_ciclo", int(time.time()))
    D.estado(db, "ultimo_resumen", json.dumps({"ofertas_vistas": vistas, "errores": errores}))
    if errores and vistas == 0:
        avisador.texto(cfg, "⚠️ Ninguna tienda respondió en este ciclo: " + "; ".join(errores)[:300])
    return vistas, errores
