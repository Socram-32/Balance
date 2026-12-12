import os, sys, sqlite3
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from agentes import capturador


def test_texto(monkeypatch):
    monkeypatch.setattr(capturador, "_claude", lambda c: {"titulo": "Oster 4L", "tienda": "Walmart", "precio": 599})
    d = capturador.interpretar({"text": "freidora oster 599 walmart"}, "t")
    assert d["precio"] == 599 and d["tienda"] == "Walmart"


def test_sin_precio(monkeypatch):
    monkeypatch.setattr(capturador, "_claude", lambda c: {"error": "sin precio"})
    assert capturador.interpretar({"text": "hola"}, "t") is None
