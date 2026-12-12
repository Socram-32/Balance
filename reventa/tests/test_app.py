import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import yaml
from app import extract, match, db as D, engine
from app.precios import evaluar

CFG = yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml"), encoding="utf-8"))
CFG["telegram"] = {}; CFG["canales_aviso"] = []

TIENDA = """<html><body><div class=c><a href="/p/1">Freidora de aire Oster 4L DiamondForce</a><span>$1,299.00</span><s>$599.00</s></div>
<div class=c><a href="/p/2">Audifonos JBL Tune510BT inalambricos</a><span>$449</span></div></body></html>"""

def listado(precios, base="Freidora de aire Oster 4L DiamondForce"):
    items = "".join(f'<div><a href="/m/{i}">{base} negra</a><span>${p}</span></div>' for i, p in enumerate(precios))
    return f"<html><body>{items}</body></html>"

def test_extract_tarjetas():
    ps = extract.productos(TIENDA, "https://t.mx/")
    assert {p["precio"] for p in ps} == {599.0, 449.0} and any(p["precio_antes"] == 1299.0 for p in ps)

def test_extract_jsonld():
    h = '<script type="application/ld+json">{"@type":"Product","name":"X Y Z 123","offers":{"price":"99.5"},"url":"/x"}</script>'
    assert extract.de_jsonld(extract.BeautifulSoup(h, "html.parser"), "https://t.mx")[0]["precio"] == 99.5

def test_match():
    assert not match.mismo_producto("Audifonos JBL Tune510BT", "Audifonos JBL Tune 230NC")
    assert match.mismo_producto("Freidora Oster 4L", "Freidora de aire Oster 4L negra")

def test_evaluar():
    r = evaluar(599, {"mercadolibre": 1199, "amazon": 1100}, CFG)
    assert r["ok"] and r["mejor"] == "mercadolibre" and r["utilidad"] > 250
    assert not evaluar(599, {"mercadolibre": 700}, CFG)["ok"]

def test_ciclo_completo(tmp_path):
    cfg = dict(CFG, tiendas=[{"nombre": "Walmart", "paginas": [{"url": "https://t.mx/", "liquidacion": True}]}])
    def fake(url):
        if "t.mx" in url: return TIENDA
        return listado([1199, 1249, 1299, 1150])
    db = D.abrir(str(tmp_path / "t.db"))
    vistas, errs = engine.ciclo(cfg, db, fake)
    assert vistas == 2 and not errs
    r = db.execute("select * from ofertas where titulo like '%Oster%'").fetchone()
    assert r["ok"] == 1 and r["venta_ml"] and r["util_ml"] > 150 and r["notificado"] == 1
