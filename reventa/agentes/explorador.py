"""Agente 1: encuentra ofertas (RSS, CSV manual)."""
import csv
import re
import feedparser


def _precio(texto):
    m = re.search(r"\$\s?([\d,]+(?:\.\d+)?)", texto or "")
    return float(m.group(1).replace(",", "")) if m else None


def leer(fuente):
    if fuente["tipo"] == "csv":
        try:
            with open(fuente["ruta"], newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    yield {
                        "titulo": r["titulo"], "tienda": r["tienda"],
                        "precio": float(r["precio"]), "url": r.get("url", ""),
                        "venta_manual": float(r["precio_venta_manual"]) if r.get("precio_venta_manual") else None,
                    }
        except FileNotFoundError:
            return
    elif fuente["tipo"] == "rss":
        tiendas = [t.lower() for t in fuente.get("filtro_tiendas", [])]
        for e in feedparser.parse(fuente["url"]).entries:
            txt = f"{e.get('title','')} {e.get('summary','')}".lower()
            if tiendas and not any(t in txt for t in tiendas):
                continue
            p = _precio(e.get("title", "")) or _precio(e.get("summary", ""))
            if p:
                yield {"titulo": e.title, "tienda": fuente["nombre"], "precio": p,
                       "url": e.get("link", ""), "venta_manual": None}
