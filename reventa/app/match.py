"""Decide si una publicación de Mercado Libre/Amazon es el mismo producto que la oferta de la tienda."""
import re
import statistics
import unicodedata

STOP = {"de", "la", "el", "con", "para", "y", "en", "por", "un", "una", "del", "los", "las", "pack", "set",
        "nuevo", "nueva", "original", "envio", "gratis"}


def tokens(t):
    t = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    return {x for x in re.findall(r"[a-z0-9]+", t) if x not in STOP and len(x) > 1}


def mismo_producto(a, b):
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    modelos = {x for x in ta if any(c.isdigit() for c in x) and any(c.isalpha() for c in x)}  # ej. tune510bt
    if modelos and not (modelos & tb):
        return False
    return len(ta & tb) / len(ta | tb) >= 0.35


def resumen(titulo, publicaciones, minimo=3):
    ps = sorted(p["precio"] for p in publicaciones if mismo_producto(titulo, p["titulo"]))
    if len(ps) < minimo:
        return None
    ref = next(p for p in publicaciones if mismo_producto(titulo, p["titulo"]))
    return {"n": len(ps), "mediana": statistics.median(ps), "p25": ps[len(ps) // 4], "min": ps[0], "url": ref["url"]}
