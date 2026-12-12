"""python -m app.diagnostico  → prueba cada página configurada y dice cuántos productos logra leer."""
import os
import yaml
from . import extract
from .navegador import Navegador

cfg = yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml"), encoding="utf-8"))
nav = Navegador()
for t in cfg["tiendas"]:
    for pag in t["paginas"]:
        try:
            ps = extract.productos(nav.descargar(pag["url"]), pag["url"])
            print(f"{'OK ' if ps else 'VACÍO'} {t['nombre']}: {len(ps)} productos  {pag['url']}")
            for p in ps[:3]:
                print("   ", p["precio"], p["precio_antes"], p["titulo"][:70])
        except Exception as e:
            print(f"FALLA {t['nombre']}: {pag['url']} → {e}")
nav.cerrar()
