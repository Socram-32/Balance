"""Compara un producto contra Mercado Libre y Amazon México."""
import os
import urllib.parse
import requests
from . import extract, match


def _consulta(titulo):
    return " ".join(titulo.split()[:8])


def publicaciones_ml(titulo, descargar):
    q = _consulta(titulo)
    tok = os.getenv("ML_TOKEN")
    if tok:
        try:
            r = requests.get("https://api.mercadolibre.com/sites/MLM/search", timeout=20,
                             headers={"Authorization": f"Bearer {tok}"}, params={"q": q, "condition": "new", "limit": 30})
            r.raise_for_status()
            return [{"titulo": x["title"], "precio": x["price"], "url": x["permalink"]} for x in r.json()["results"]]
        except Exception:
            pass
    url = "https://listado.mercadolibre.com.mx/" + urllib.parse.quote(q.replace(" ", "-"))
    return extract.productos(descargar(url), url)


def publicaciones_amazon(titulo, descargar):
    url = "https://www.amazon.com.mx/s?k=" + urllib.parse.quote_plus(_consulta(titulo))
    return extract.productos(descargar(url), url)


def comparar(titulo, descargar):
    out = {}
    for nombre, f in (("mercadolibre", publicaciones_ml), ("amazon", publicaciones_amazon)):
        try:
            out[nombre] = match.resumen(titulo, f(titulo, descargar))
        except Exception:
            out[nombre] = None
    return out
