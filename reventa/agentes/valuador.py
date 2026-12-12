"""Agente 2: estima precio de venta real en Mercado Libre (mediana de publicaciones)."""
import os
import re
import statistics
import requests


def limpiar(titulo):
    t = re.sub(r"\$\s?[\d,\.]+|\d+%|\b(oferta|descuento|envío|gratis)\b", " ", titulo, flags=re.I)
    return " ".join(t.split()[:8])


def precio_ml(titulo):
    h = {}
    if os.getenv("ML_TOKEN"):
        h["Authorization"] = f"Bearer {os.environ['ML_TOKEN']}"
    try:
        r = requests.get("https://api.mercadolibre.com/sites/MLM/search",
                         params={"q": limpiar(titulo), "condition": "new", "limit": 15},
                         headers=h, timeout=15)
        r.raise_for_status()
        precios = [x["price"] for x in r.json().get("results", []) if x.get("price")]
        return statistics.median(precios) if len(precios) >= 3 else None
    except Exception:
        return None


def valuar(deal):
    return deal.get("venta_manual") or precio_ml(deal["titulo"])
