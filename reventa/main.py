import sqlite3
import sys
import time
import yaml
from calc import evaluar
from agentes import explorador, valuador, avisador


def ciclo(cfg, db):
    for f in cfg["fuentes"]:
        for d in explorador.leer(f):
            clave = f"{d['tienda']}|{d['titulo']}|{d['precio']}"
            if db.execute("select 1 from vistos where k=?", (clave,)).fetchone():
                continue
            db.execute("insert into vistos values (?)", (clave,))
            venta = valuador.valuar(d)
            if not venta:
                continue
            res = evaluar(d["precio"], venta, cfg)
            if res.ok:
                avisador.avisar(cfg, d, venta, res)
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
