"""Saca productos (titulo, precio, precio_antes, url) de HTML de listados. JSON-LD primero, heurística de tarjetas después."""
import json
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup

PRECIO = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")


def precios(texto):
    return [float(x.replace(",", "")) for x in PRECIO.findall(texto or "")]


def _nodos(d):
    if isinstance(d, list):
        for x in d:
            yield from _nodos(x)
    elif isinstance(d, dict):
        yield d
        for k in ("@graph", "itemListElement", "item"):
            if k in d:
                yield from _nodos(d[k])


def de_jsonld(soup, base):
    out = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except ValueError:
            continue
        for n in _nodos(data):
            if "Product" not in str(n.get("@type")):
                continue
            o = n.get("offers") or {}
            o = o[0] if isinstance(o, list) and o else o
            p = o.get("price") or o.get("lowPrice") if isinstance(o, dict) else None
            if p is None or not n.get("name"):
                continue
            try:
                out.append({"titulo": n["name"], "precio": float(p), "precio_antes": None,
                            "url": urljoin(base, n.get("url") or o.get("url") or "")})
            except ValueError:
                pass
    return out


def de_tarjetas(soup, base):
    out, vistos = [], set()
    for a in soup.find_all("a", href=True):
        url = urljoin(base, a["href"])
        if url in vistos or url.rstrip("/") == base.rstrip("/"):
            continue
        nodo, ps = a, []
        for _ in range(4):
            nodo = nodo.parent
            if nodo is None:
                break
            ps = precios(nodo.get_text(" ", strip=True))
            if ps:
                break
        if not ps or len(ps) > 4:
            continue
        titulo = a.get_text(" ", strip=True) or a.get("title") or a.get("aria-label") or ""
        titulo = " ".join(PRECIO.sub(" ", titulo).split())[:140]
        if len(titulo) < 12:
            continue
        p, mx = min(ps), max(ps)
        vistos.add(url)
        out.append({"titulo": titulo, "precio": p, "precio_antes": mx if mx > p * 1.05 else None, "url": url})
    return out


def productos(html, base_url):
    soup = BeautifulSoup(html, "html.parser")
    r = de_jsonld(soup, base_url)
    return r if len(r) >= 3 else (r + de_tarjetas(soup, base_url))
