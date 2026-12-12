import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from agentes import avisador


def test_whatsapp_callmebot(monkeypatch):
    llamadas = []
    monkeypatch.setenv("WHATSAPP_DESTINOS", '[{"telefono":"+520000000001","apikey":"a"},{"telefono":"+520000000002","apikey":"b"}]')
    class R: ok = True
    monkeypatch.setattr(avisador.requests, "get", lambda url, **kw: llamadas.append(kw["params"]["phone"]) or R())
    avisador.texto({"canales_aviso": ["whatsapp"]}, "hola")
    assert llamadas == ["+520000000001", "+520000000002"]


def test_sin_config_imprime(capsys):
    avisador.texto({"canales_aviso": ["whatsapp"]}, "hola")
    assert "hola" in capsys.readouterr().out
