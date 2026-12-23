"""API, reglas del PLAN y modo demo. Sin red y con bases temporales."""

import logging
import sqlite3
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config, cargar_config
from app.proveedores.base import a_iso
from app.web import crear_app

CLAVE = "clave-secreta-123"
CLAVE_FUTBOL = "futbol-secreto-456"
INICIO = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
LIGA = "soccer_mexico_ligamx"
JSON = {"content-type": "application/json"}


class Reloj:
    def __init__(self):
        self.t = INICIO

    def __call__(self):
        return self.t


def casa(clave, h2h=None, totales=None, local="América", visita="Toluca"):
    mercados = []
    if h2h:
        nombres = (local, "Draw", visita)
        mercados.append({"key": "h2h", "outcomes": [
            {"name": n, "price": p} for n, p in zip(nombres, h2h) if p
        ]})
    if totales:
        punto, mas, menos = totales
        mercados.append({"key": "totals", "outcomes": [
            {"name": "Over", "price": mas, "point": punto},
            {"name": "Under", "price": menos, "point": punto},
        ]})
    return {"key": clave, "title": clave.title(), "markets": mercados}


def partido(casas, ident="e1", deporte=LIGA, local="América", visita="Toluca", horas=48):
    return {
        "id": ident, "sport_key": deporte, "sport_title": "Liga",
        "commence_time": a_iso(INICIO + timedelta(hours=horas)),
        "home_team": local, "away_team": visita, "bookmakers": casas,
    }


def fixtures(local="Club América", visita="Toluca FC"):
    cruces = [(local, visita), (visita, local), (local, "Otro"), (visita, "Otro"),
              ("Otro", local), ("Otro", visita)] * 2
    return {"errors": [], "response": [
        {
            "fixture": {"date": f"2026-03-{i + 1:02d}T01:00:00+00:00", "status": {"short": "FT"}},
            "teams": {"home": {"name": a}, "away": {"name": b}},
            "goals": {"home": 2, "away": 1},
        }
        for i, (a, b) in enumerate(cruces)
    ]}


class Mundo:
    """Proveedores simulados y app en modo real."""

    def __init__(self, tmp_path, eventos, resultados=None, **config):
        self.eventos = eventos
        self.resultados = resultados or fixtures()
        self.falla_momios = self.falla_futbol = False
        self.reloj = Reloj()
        self.config = Config(
            odds_api_key=CLAVE, api_football_key=CLAVE_FUTBOL,
            db_path=tmp_path / "momios.db", **config,
        )
        self.app = crear_app(self.config, httpx.MockTransport(self.responder), self.reloj)
        self.web = TestClient(self.app, base_url="http://127.0.0.1:8000")

    def responder(self, peticion):
        if "football" in peticion.url.host:
            if self.falla_futbol:
                return httpx.Response(200, json={"errors": {"token": f"mala {CLAVE_FUTBOL}"}})
            return httpx.Response(200, json=self.resultados)
        if self.falla_momios:
            raise httpx.ConnectError(f"sin red {peticion.url}", request=peticion)
        deporte = peticion.url.path.split("/")[3]
        return httpx.Response(
            200, json=[e for e in self.eventos if e["sport_key"] == deporte],
            headers={"x-requests-remaining": "41"},
        )

    def actualizar(self):
        respuesta = self.web.post("/api/actualizar", headers=JSON)
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()

    def detalle(self, mercado="h2h", evento=1):
        mercados = self.web.get(f"/api/eventos/{evento}").json()["mercados"]
        return next((m for m in mercados if m["mercado"] == mercado), None)


SHARP = casa("pinnacle", (2.0, 3.6, 3.9), (2.5, 1.95, 1.95))
BLANDA = casa("betx", (2.3, 3.4, 3.5), (2.5, 1.9, 1.9))


def por_casa(mercado):
    return {c["casa"]: c for c in mercado["casas"]}


@pytest.fixture
def mundo(tmp_path):
    m = Mundo(tmp_path, [partido([SHARP, BLANDA])])
    assert m.actualizar() == {"eventos": 1, "momios": 10, "cuota_restante": 41}
    return m


# --- Regla 1 ---

def test_regla1_conjunto_incompleto_no_da_p_real(tmp_path):
    m = Mundo(tmp_path, [partido([casa("pinnacle", (2.0, None, 3.9)), casa("betx", (9, 9, 9))])])
    m.actualizar()
    h2h = m.detalle()
    assert [s["p_sharp"] for s in h2h["selecciones"]] == [None] * 3
    assert por_casa(h2h)["pinnacle"]["vig"] is None
    assert m.web.get("/api/valor").json() == {"apuestas": []}


def test_regla1_vig_de_la_misma_casa_mercado_y_linea(tmp_path):
    sharp = casa("pinnacle", totales=(2.5, 1.8, 2.1))
    otra = casa("betx", totales=(3.5, 3.0, 1.4))
    m = Mundo(tmp_path, [partido([sharp, otra])])
    m.actualizar()
    mercados = m.web.get("/api/eventos/1").json()["mercados"]
    lineas = {x["linea"]: x for x in mercados}
    p = 1 / 1.8 / (1 / 1.8 + 1 / 2.1)
    assert lineas[2.5]["selecciones"][0]["p_sharp"] == pytest.approx(p)
    assert lineas[3.5]["selecciones"][0]["p_sharp"] is None


# --- Regla 2 ---

def test_regla2_precios_vencidos_y_eventos_iniciados(mundo):
    mundo.reloj.t += timedelta(minutes=181)
    assert mundo.detalle() is None
    assert mundo.web.get("/api/valor").json()["apuestas"] == []
    assert mundo.web.get("/api/eventos").json()["eventos"][0]["casas"] == 0
    serie = mundo.web.get("/api/eventos/1/historial?mercado=h2h&seleccion=local&linea=").json()
    assert {s["casa"] for s in serie["series"]} == {"pinnacle", "betx"}

    mundo.reloj.t = INICIO + timedelta(hours=49)
    mundo.actualizar()
    assert mundo.web.get("/api/eventos").json()["eventos"] == []
    assert mundo.detalle() is None
    assert len(mundo.web.get("/api/eventos/1/historial").json()["series"]) == 2


def test_regla2_precio_que_la_casa_no_ha_refrescado(tmp_path):
    vieja = {**BLANDA, "last_update": a_iso(INICIO - timedelta(minutes=181))}
    m = Mundo(tmp_path, [partido([SHARP, vieja])])
    m.actualizar()
    assert set(por_casa(m.detalle())) == {"pinnacle"}
    assert m.web.get("/api/valor").json()["apuestas"] == []


def test_historial_solo_guarda_cambios(mundo):
    def filas():
        with sqlite3.connect(mundo.config.ruta_db) as con:
            return con.execute("SELECT COUNT(*) FROM momios").fetchone()[0]

    mundo.reloj.t += timedelta(minutes=10)
    mundo.actualizar()
    assert filas() == 10
    mundo.eventos = [partido([SHARP, casa("betx", (2.4, 3.4, 3.5), (2.5, 1.9, 1.9))])]
    mundo.reloj.t += timedelta(minutes=10)
    mundo.actualizar()
    assert filas() == 11
    series = mundo.web.get("/api/eventos/1/historial").json()["series"]
    assert [p["decimal"] for p in series[0]["puntos"]] == [2.3, 2.4]


# --- Regla 3 ---

def test_regla3_mercado_retirado_deja_de_ser_vigente(mundo):
    mundo.eventos = [partido([SHARP, casa("betx", totales=(2.5, 1.9, 1.9))])]
    mundo.actualizar()
    assert set(por_casa(mundo.detalle())) == {"pinnacle"}
    assert set(por_casa(mundo.detalle("totales"))) == {"pinnacle", "betx"}
    mundo.eventos = []  # el evento desaparece por completo
    mundo.actualizar()
    assert mundo.detalle() is None and mundo.detalle("totales") is None


# --- Regla 4 ---

def test_regla4_sharp_no_compite_consigo_misma(mundo):
    h2h = mundo.detalle()
    assert all(x["ev_sharp"] is None for x in por_casa(h2h)["pinnacle"]["momios"].values())
    apuestas = mundo.web.get("/api/valor?ev_min=-1").json()["apuestas"]
    assert apuestas and all(a["casa"] == "betx" and a["ev"] > 0 for a in apuestas)
    local = apuestas[0]
    assert local["seleccion"] == "local" and local["seleccion_nombre"] == "América"
    assert local["ev"] == pytest.approx(local["p_real"] * 2.3 - 1)
    assert local["p_implicita"] == pytest.approx(1 / 2.3)
    assert local["kelly"] > 0


# --- Regla 5 ---

def test_regla5_cruce_por_nombre_normalizado(mundo):
    assert mundo.detalle()["selecciones"][0]["p_poisson"] is not None
    assert mundo.detalle()["selecciones"][0]["p_ponderado"] is not None


def test_regla5_sin_cruce_exacto_no_hay_modelo_y_el_alias_lo_resuelve(tmp_path):
    eventos = [partido([SHARP, BLANDA])]
    otros = fixtures(local="Aguilas del America")
    for alias, hay in (({}, False), ({"América": "Águilas del América"}, True)):
        carpeta = tmp_path / str(hay)
        carpeta.mkdir()
        m = Mundo(carpeta, eventos, otros, alias_equipos=alias)
        m.actualizar()
        seleccion = m.detalle()["selecciones"][0]
        assert (seleccion["p_poisson"] is not None) is hay
        assert (seleccion["p_ponderado"] is not None) is hay


def test_deporte_sin_empate_no_usa_modelos(tmp_path):
    baloncesto = casa("pinnacle")
    baloncesto["markets"] = [{"key": "h2h", "outcomes": [
        {"name": "América", "price": 1.9}, {"name": "Toluca", "price": 1.9}]}]
    m = Mundo(
        tmp_path, [partido([baloncesto], deporte="basketball_nba")],
        deportes=("basketball_nba",), ligas_football=(("basketball_nba", 1, 2026),),
    )
    m.actualizar()
    selecciones = m.detalle()["selecciones"]
    assert [s["clave"] for s in selecciones] == ["local", "visita"]
    assert all(s["p_poisson"] is None and s["p_ponderado"] is None for s in selecciones)
    assert [s["p_sharp"] for s in selecciones] == [0.5, 0.5]


def test_linea_entera_da_ev_sharp_sin_poisson(tmp_path):
    m = Mundo(tmp_path, [partido([
        casa("pinnacle", totales=(3.0, 1.95, 1.95)), casa("betx", totales=(3.0, 2.2, 1.7))])])
    m.actualizar()
    totales = m.detalle("totales")
    assert totales["selecciones"][0]["p_poisson"] is None
    assert por_casa(totales)["betx"]["momios"]["mas"]["ev_sharp"] == pytest.approx(0.1)


# --- Regla 6 ---

def test_regla6_ev_por_separado(mundo):
    momio = por_casa(mundo.detalle())["betx"]["momios"]["local"]
    s = mundo.detalle()["selecciones"][0]
    for metodo in ("sharp", "poisson", "ponderado"):
        assert momio[f"ev_{metodo}"] == pytest.approx(s[f"p_{metodo}"] * momio["decimal"] - 1)
        for a in mundo.web.get(f"/api/valor?metodo={metodo}").json()["apuestas"]:
            assert a["ev"] == pytest.approx(a["p_real"] * a["decimal"] - 1)
    assert len({momio["ev_sharp"], momio["ev_poisson"], momio["ev_ponderado"]}) == 3


# --- Regla 7 ---

def test_regla7_las_claves_no_salen(mundo, caplog):
    with caplog.at_level(logging.DEBUG):
        mundo.falla_momios = True
        fallo = mundo.web.post("/api/actualizar", headers=JSON)
        mundo.falla_momios, mundo.falla_futbol = False, True
        mundo.actualizar()
    assert fallo.status_code == 502
    textos = [fallo.text, mundo.web.get("/api/estado").text, caplog.text, repr(mundo.config)]
    for texto in textos:
        assert CLAVE not in texto and CLAVE_FUTBOL not in texto


def test_fallo_de_red_no_pierde_nada(mundo):
    antes = mundo.web.get("/api/eventos/1").json()
    estado = mundo.web.get("/api/estado").json()
    mundo.falla_momios = True
    mundo.reloj.t += timedelta(minutes=5)
    assert mundo.web.post("/api/actualizar", headers=JSON).status_code == 502
    assert mundo.web.get("/api/eventos/1").json() == antes
    assert mundo.web.get("/api/estado").json() == estado


def test_fallo_de_api_football_guarda_momios_y_avisa(mundo):
    mundo.falla_futbol = True
    mundo.eventos = [partido([SHARP, casa("betx", (2.5, 3.4, 3.5))])]
    mundo.actualizar()
    assert por_casa(mundo.detalle())["betx"]["momios"]["local"]["decimal"] == 2.5
    assert mundo.detalle()["selecciones"][0]["p_poisson"] is not None  # conserva resultados
    assert any("resultados" in a for a in mundo.web.get("/api/estado").json()["avisos"])


def test_actualizacion_en_curso_da_409(mundo):
    with mundo.app.state.servicio._actualizando:
        assert mundo.web.post("/api/actualizar", headers=JSON).status_code == 409


# --- Regla 8 ---

def test_regla8_demo_y_real_no_se_mezclan(tmp_path, mundo):
    demo = Config(db_path=mundo.config.ruta_db)
    assert demo.ruta_db.name == "demo.db" and demo.ruta_db != mundo.config.ruta_db
    crear_app(demo)
    with pytest.raises(RuntimeError):
        crear_app(Config(odds_api_key=CLAVE, db_path=demo.ruta_db))
    with sqlite3.connect(mundo.config.ruta_db) as con:
        assert con.execute("SELECT COUNT(*) FROM eventos WHERE demo=1").fetchone()[0] == 0


# --- Arbitraje ---

def test_arbitraje_exige_todas_las_selecciones(tmp_path):
    casas = [casa("a", (3.5, None, None)), casa("b", (None, None, 3.5))]
    m = Mundo(tmp_path, [partido(casas)])
    m.actualizar()
    assert m.detalle()["arbitraje"] is None
    assert m.web.get("/api/arbitrajes").json() == {"arbitrajes": []}
    m.eventos = [partido(casas + [casa("c", (None, 3.5, None))])]
    m.actualizar()
    (hallado,) = m.web.get("/api/arbitrajes").json()["arbitrajes"]
    assert hallado["ganancia"] == pytest.approx(3.5 / 3 - 1)
    assert sum(p["reparto"] for p in hallado["piernas"]) == pytest.approx(1)


def test_no_hay_arbitraje_entre_lineas_distintas(tmp_path):
    m = Mundo(tmp_path, [partido([
        casa("a", totales=(2.0, 2.5, 1.4)), casa("b", totales=(3.0, 1.4, 2.5))])])
    m.actualizar()
    assert m.web.get("/api/arbitrajes").json() == {"arbitrajes": []}


# --- Captura manual y seguridad ---

def captura(**cambios):
    cuerpo = {"evento_id": 1, "casa": "Caliente", "mercado": "h2h", "linea": None,
              "momios": {"local": 2.6, "empate": 3.2, "visita": 3.0}}
    return {**cuerpo, **cambios}


def test_captura_manual(mundo):
    respuesta = mundo.web.post("/api/momios", json=captura())
    assert respuesta.json() == {"guardados": 3}
    caliente = por_casa(mundo.detalle())["caliente"]
    assert caliente["manual"] and caliente["momios"]["local"]["ev_sharp"] > 0
    mundo.actualizar()  # una consulta al proveedor no retira lo manual
    assert "caliente" in por_casa(mundo.detalle())
    mundo.web.post("/api/momios", json=captura(casa="CALIENTE", momios={"local": 2.7}))
    assert set(por_casa(mundo.detalle())["caliente"]["momios"]) == {"local"}


@pytest.mark.parametrize("cambios", [
    {"casa": ""}, {"casa": "x" * 41}, {"casa": "Pinnacle"}, {"casa": "Bet X"},
    {"mercado": "otro"}, {"linea": 2.5}, {"mercado": "totales", "momios": {"mas": 2}},
    {"momios": {}}, {"momios": {"mas": 2}}, {"momios": {"local": 1}},
    {"momios": {"local": 1001}}, {"momios": {"local": "2"}}, {"momios": {"local": True}},
    {"evento_id": "1"}, {"mercado": "totales", "linea": 2.3, "momios": {"mas": 2}},
])
def test_captura_invalida(mundo, cambios):
    respuesta = mundo.web.post("/api/momios", json=captura(**cambios))
    assert respuesta.status_code == 422
    assert isinstance(respuesta.json()["detail"], str)


def test_captura_evento_inexistente_o_iniciado(mundo):
    assert mundo.web.post("/api/momios", json=captura(evento_id=99)).status_code == 404
    mundo.reloj.t = INICIO + timedelta(hours=49)
    assert mundo.web.post("/api/momios", json=captura()).status_code == 422


def test_protecciones_http(mundo):
    web = mundo.web
    assert web.get("/api/estado", headers={"host": "malo.com"}).status_code == 400
    assert web.get("/api/estado", headers={"host": "localhost:8000"}).status_code == 200
    assert web.post("/api/actualizar").status_code == 415
    ajeno = {**JSON, "origin": "http://malo.com"}
    assert web.post("/api/actualizar", headers=ajeno).status_code == 403
    propio = {**JSON, "origin": "http://127.0.0.1:8000"}
    assert web.post("/api/actualizar", headers=propio).status_code == 200
    assert web.post("/api/momios", content="{", headers=JSON).status_code == 422
    for ruta, codigo in [("/api/nada", 404), ("/api/eventos/abc", 422), ("/api/eventos/99", 404),
                         ("/api/valor?metodo=x", 422), ("/api/valor?ev_min=nan", 422),
                         ("/api/eventos/1/historial?mercado=totales&seleccion=mas", 422)]:
        respuesta = web.get(ruta)
        assert respuesta.status_code == codigo, ruta
        assert isinstance(respuesta.json()["detail"], str)


# --- Configuración ---

def test_config_lee_env_y_el_entorno_manda(tmp_path):
    archivo = tmp_path / ".env"
    archivo.write_text(
        'ODDS_API_KEY="abc"\nEV_MINIMO=0.05 # comentario\nPUERTO=9000\n'
        'AFILIADOS={"caliente": "https://x.mx", "codere": "http://y.mx"}\n', encoding="utf-8")
    config = cargar_config({"PUERTO": "9100"}, archivo)
    assert (config.odds_api_key, config.ev_minimo, config.puerto) == ("abc", 0.05, 9100)
    assert config.afiliados == {"caliente": "https://x.mx"} and config.avisos
    assert not config.demo
    assert cargar_config({}, tmp_path / "no-existe").demo


# --- Demo ---

def test_demo(tmp_path):
    reloj = Reloj()
    web = TestClient(crear_app(Config(db_path=tmp_path / "x.db"), reloj=reloj),
                     base_url="http://localhost:8000")
    estado = web.get("/api/estado").json()
    assert estado["demo"] and len(estado["casas"]) >= 6
    eventos = web.get("/api/eventos").json()["eventos"]
    proximos = [e for e in eventos if e["estado"] == "proximo"]
    assert len(proximos) >= 24 and len(eventos) - len(proximos) == 3
    assert len({e["inicio"][:10] for e in proximos}) >= 6
    assert {d["grupo"] for d in estado["deportes"]} == {
        "futbol", "baloncesto", "americano", "beisbol"}
    assert sum(d["grupo"] == "futbol" for d in estado["deportes"]) == 2
    assert sum(e["mejor_ev"] <= 0 for e in proximos) >= 15
    assert 4 <= len(web.get("/api/valor").json()["apuestas"]) <= 7
    assert 1 <= len(web.get("/api/arbitrajes").json()["arbitrajes"]) <= 2
    assert all(c["url"] is None for c in estado["casas"])
    serie = web.get("/api/eventos/1/historial").json()["series"][0]["puntos"]
    assert len(serie) > 5 and serie[0]["t"] == a_iso(INICIO - timedelta(hours=48))
    reloj.t += timedelta(hours=5)
    assert web.get("/api/valor").json()["apuestas"] == []
    assert web.post("/api/actualizar", headers=JSON).status_code == 200
    assert len(web.get("/api/valor").json()["apuestas"]) >= 2
    # Al volver a arrancar se regenera con fechas relativas a ahora.
    reloj.t += timedelta(days=30)
    nueva = TestClient(crear_app(Config(db_path=tmp_path / "x.db"), reloj=reloj),
                       base_url="http://localhost:8000")
    regenerados = nueva.get("/api/eventos").json()["eventos"]
    assert len(regenerados) == len(eventos)
    assert all(e["inicio"] > a_iso(reloj.t) for e in regenerados if e["estado"] == "proximo")
