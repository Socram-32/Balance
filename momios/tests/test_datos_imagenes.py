"""Escudos y fotos: origen, validación de URL y cruce. Sin red; URLs ficticias."""

import json
import sqlite3
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Config, cargar_config
from app.proveedores.base import HOST_API_FOOTBALL, url_imagen
from app.web import crear_app

from .test_datos_ampliaciones import MundoTodo
from .test_datos_api import JSON, Reloj, casa, fixtures, partido

LOGO = "https://media.api-sports.io/football/teams/1.png"
LOGO2 = "https://media-4.api-sports.io/football/teams/2.png"
FOTO = "https://media.api-sports.io/football/players/9.png"
PROPIO = "https://imagenes.ejemplo.test/escudo.svg"
SHARP = casa("pinnacle", (2.0, 3.6, 3.9))
BLANDA = casa("betx", (2.6, 3.4, 3.5))


def con_logos(local="Club América", visita="Toluca FC", logo_local=LOGO, logo_visita=LOGO2):
    datos = fixtures(local, visita)
    logos = {local: logo_local, visita: logo_visita}
    for f in datos["response"]:
        for equipo in f["teams"].values():
            equipo["logo"] = logos.get(equipo["name"])
    return datos


def mundo(tmp_path, resultados, equipo_lesion="Club América", **config):
    m = MundoTodo(tmp_path, [partido([SHARP, BLANDA], horas=24)], **config)
    m.resultados = resultados
    m.lesiones = [{
        "player": {"name": "Inventado", "reason": "Rodilla", "photo": FOTO},
        "team": {"name": equipo_lesion, "logo": LOGO},
    }]
    m.actualizar()
    return m


def escudos(m):
    return m.web.get("/api/eventos").json()["eventos"][0]["escudos"]


@pytest.mark.parametrize("url", [
    None, 7, "", "http://media.api-sports.io/a.png", "https://otro.test/a.png",
    "https://media.api-sports.io.otro.test/a.png", "https://xmedia.api-sports.io/a.png",
    "https://media-x.api-sports.io/a.png", "https://u@media.api-sports.io/a.png",
    "https://media.api-sports.io:443/a.png", "https://otro.test\\@media.api-sports.io/a.png",
    "https://media.api-sports.io/a b.png", "https://[mal/a.png", "//media.api-sports.io/a.png",
    "javascript:alert(1)",
])
def test_url_rechazada(url):
    assert url_imagen(url, HOST_API_FOOTBALL) is None


def test_url_admitida():
    assert url_imagen(LOGO, HOST_API_FOOTBALL) == LOGO
    assert url_imagen(LOGO2, HOST_API_FOOTBALL) == LOGO2
    assert url_imagen(PROPIO) == PROPIO


def test_escudos_y_foto_por_nombre_normalizado(tmp_path):
    m = mundo(tmp_path, con_logos())
    esperado = {"local": LOGO, "visita": LOGO2}
    assert escudos(m) == esperado
    assert m.web.get("/api/eventos/1").json()["evento"]["escudos"] == esperado
    assert m.web.get("/api/valor").json()["apuestas"][0]["escudos"] == esperado
    (baja,) = m.web.get("/api/eventos/1/estadisticas").json()["lesiones"]["local"]
    assert baja["foto"] == FOTO


def test_arbitraje_lleva_escudos(tmp_path):
    m = MundoTodo(tmp_path, [partido([
        casa("a", (3.5, 1.1, 1.1)), casa("b", (1.1, 3.5, 3.5))], horas=24)])
    m.resultados = con_logos()
    m.actualizar()
    filas = m.web.get("/api/arbitrajes").json()["arbitrajes"]
    (fila,) = [f for f in filas if f["mercado"] == "h2h"]
    assert fila["escudos"] == {"local": LOGO, "visita": LOGO2}


def test_alias_ambiguo_y_host_ajeno(tmp_path):
    alias = {"alias_equipos": {"América": "Aguilas"}}
    ajeno = "https://otro.test/a.png"
    for i, (local, resultados, config, esperado) in enumerate((
        ("Aguilas", con_logos(local="Aguilas"), alias, {"local": LOGO, "visita": LOGO2}),
        # El host ajeno se descarta y entra el oficial incluido de Liga MX (Toluca).
        ("Club América", con_logos(logo_visita=ajeno), {},
         {"local": LOGO, "visita": "https://media.api-sports.io/football/teams/2281.png"}),
    )):
        carpeta = tmp_path / str(i)
        carpeta.mkdir()
        assert escudos(mundo(carpeta, resultados, local, **config)) == esperado, i
    (tmp_path / "sin").mkdir()  # sin alias no hay cruce: queda el incluido de Liga MX
    m = MundoTodo(tmp_path / "sin", [partido([SHARP], horas=24)])
    m.resultados, m.lesiones = con_logos(local="Aguilas"), []
    m.actualizar()
    assert escudos(m) == {
        "local": "https://media.api-sports.io/football/teams/2287.png", "visita": LOGO2}
    datos = con_logos()  # "Club América" y "América FC" coinciden al normalizar
    datos["response"][2]["teams"]["home"]["name"] = "América FC"
    (tmp_path / "amb").mkdir()
    assert escudos(mundo(tmp_path / "amb", datos))["local"] is None


def test_prioridad_de_escudos_propios(tmp_path):
    m = mundo(tmp_path, con_logos(), escudos={"america": PROPIO})
    assert escudos(m) == {"local": PROPIO, "visita": LOGO2}


def test_se_conserva_si_falla_o_no_trae_logo(tmp_path):
    m = mundo(tmp_path, con_logos())
    m.resultados = fixtures()  # sin logos
    m.lesiones = []
    m.actualizar()
    m.falla_futbol = True
    m.actualizar()
    assert escudos(m) == {"local": LOGO, "visita": LOGO2}


def test_lesiones_guardadas_sin_foto(tmp_path):
    m = mundo(tmp_path, con_logos())
    viejo = {"local": [{"jugador": "Inventado", "motivo": "x"}], "visita": []}
    with sqlite3.connect(m.config.ruta_db) as con:
        con.execute("UPDATE lesiones SET datos=?", (json.dumps(viejo),))
        con.commit()
    lesiones = m.web.get("/api/eventos/1/estadisticas").json()["lesiones"]
    assert lesiones["local"][0]["foto"] is None


def test_config_escudos(tmp_path):
    archivo = tmp_path / "escudos.json"
    archivo.write_text(json.dumps({
        "A": PROPIO, "B": "http://x.test/a.png", "C": "https://u:p@x.test/a.png",
        "D": "https://x.test:8/a.png", "E": 3}), encoding="utf-8")
    config = cargar_config({"ESCUDOS": str(archivo)}, tmp_path / "no")
    assert config.escudos == {"A": PROPIO} and len(config.avisos) == 4
    assert cargar_config({"ESCUDOS": str(tmp_path / "falta")}, tmp_path / "no").avisos


def test_demo_sin_imagenes(tmp_path):
    reloj = Reloj()
    config = Config(db_path=tmp_path / "x.db", escudos={"Halcones de Arroyo": PROPIO})
    web = TestClient(crear_app(config, reloj=reloj), base_url="http://localhost:8000")
    web.post("/api/actualizar", headers=JSON)
    reloj.t += timedelta(minutes=1)
    for e in web.get("/api/eventos").json()["eventos"]:
        assert e["escudos"] == {"local": None, "visita": None}
        lesiones = web.get(f"/api/eventos/{e['id']}/estadisticas").json()["lesiones"]
        for baja in (lesiones["local"] + lesiones["visita"]) if lesiones else []:
            assert baja["foto"] is None


def test_escudos_ligamx_incluidos_sin_clave_de_futbol():
    from app.cruce import ESCUDOS_LIGAMX, Escudos
    e = Escudos([], {}, {})
    assert all(url_imagen(u, HOST_API_FOOTBALL) for u in ESCUDOS_LIGAMX.values())
    dados = e.de_partido("soccer_mexico_ligamx", "CF Pachuca", "Club America")
    assert [u.rsplit("/", 1)[1] for u in dados.values()] == ["2292.png", "2287.png"]
    # Un equipo homónimo de otra liga o deporte no lo hereda.
    assert e.de_partido("soccer_demo_mx", "Pachuca", "León") == {"local": None, "visita": None}
