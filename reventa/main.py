import sqlite3
import sys
import time
import yaml
from calc import evaluar
from agentes import explorador, valuador, avisador, capturador


def ciclo(cfg, db):
    for f in cfg["fuentes"]:
        try:
            ofertas = list(capturador.leer(f, cfg, db) if f["tipo"] == "telegram" else explorador.leer(f))
        except Exception as e:
            avisador.texto(cfg, f"⚠️ Fuente '{f.get('nombre')}' falló o está bloqueada: {e}")
            continue
        for d in ofertas:
            clave = f"{d['tienda']}|{d['titulo']}|{d['precio']}"
            if db.execute("select 1 from vistos where k=?", (clave,)).fetchone():
                continue
            db.execute("insert into vistos values (?)", (clave,))
            venta = valuador.valuar(d)
            if not venta:
                if f["tipo"] == "telegram":
                    avisador.texto(cfg, f"❓ No encontré precio de venta para {d['titulo']}. Agrégalo en hallazgos.csv.")
                continue
            res = evaluar(d["precio"], venta, cfg)
            if res.ok:
                avisador.avisar(cfg, d, venta, res)
            elif f["tipo"] == "telegram":
                avisador.texto(cfg, f"❌ No conviene: {d['titulo']} → utilidad ${res.utilidad:.0f} ({res.roi:.0%}), venta est. ${venta:.0f}")
    db.commit()


if __name__ == "__main__":
    cfg = yaml.safe_load(open("config.yaml", encoding="utf-8"))
    db = sqlite3.connect("vistos.db")
    db.execute("create table if not exists vistos (k text primary key)")
    while True:
        ciclo(cfg, db)
        if "--una-vez" in sys.argv:
            break
        time.sleep(cfg["intervalo_minutos"] * 60)
