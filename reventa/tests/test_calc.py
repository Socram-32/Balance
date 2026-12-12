import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from calc import evaluar

CFG = {"presupuesto_por_articulo": 800, "utilidad_minima": 150, "roi_minimo": 0.3,
       "canal": {"comision_pct": 0.16, "cargo_fijo": 30, "envio": 90, "iva_pct": 0}}


def test_buena_oferta():
    assert evaluar(599, 1199, CFG).ok


def test_mala_oferta():
    assert not evaluar(599, 800, CFG).ok


def test_sobre_presupuesto():
    assert not evaluar(1500, 4000, CFG).ok
