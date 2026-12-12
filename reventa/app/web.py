import json
import os
import threading
import time
import yaml
from fastapi import FastAPI, Body
from fastapi.responses import HTMLResponse
from . import db as D, engine
from .navegador import Navegador

RAIZ = os.path.dirname(os.path.dirname(__file__))
cfg = yaml.safe_load(open(os.path.join(RAIZ, "config.yaml"), encoding="utf-8"))
db = D.abrir(os.path.join(RAIZ, "reventa.db"))
app = FastAPI(title="Reventa Tijuana")
_lock = threading.Lock()


def _bucle():
    nav = Navegador()
    while True:
        with _lock:
            try:
                engine.ciclo(cfg, db, nav.descargar)
            except Exception as e:
                D.estado(db, "ultimo_resumen", json.dumps({"errores": [str(e)]}))
        time.sleep(cfg["intervalo_minutos"] * 60)


@app.on_event("startup")
def _inicio():
    if os.getenv("REVENTA_SIN_BUSCAR") != "1":
        threading.Thread(target=_bucle, daemon=True).start()


@app.get("/api/ofertas")
def ofertas(solo_ok: bool = False):
    q = "select * from ofertas" + (" where ok=1" if solo_ok else "") + " order by ok desc, utilidad desc nulls last limit 300"
    return [dict(r) for r in db.execute(q)]


@app.get("/api/estado")
def estado():
    return {r["k"]: r["v"] for r in db.execute("select * from estado")}


@app.post("/api/hallazgo")
def hallazgo(titulo: str = Body(...), tienda: str = Body("Manual"), precio: float = Body(...)):
    """Alta manual/foto: se compara igual que las ofertas automáticas en el siguiente ciclo."""
    with _lock:
        engine.procesar(cfg, db, tienda, {"titulo": titulo, "precio": precio, "precio_antes": None, "url": ""},
                        Navegador().descargar, 1)
        db.commit()
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def panel():
    return open(os.path.join(RAIZ, "app", "panel.html"), encoding="utf-8").read()
