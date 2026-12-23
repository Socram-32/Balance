"""Ampliaciones de la API (PLAN_DISENO). Proveedores simulados, sin red."""

import sqlite3
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config, cargar_config
from app.db import ESQUEMA
from app.proveedores.api_football import ApiFootball
from app.proveedores.base import a_iso
from app.proveedores.the_odds_api import TheOddsApi
from app.web import crear_app

from .test_datos_api import CLAVE, INICIO, JSON, LIGA, Mundo, Reloj, casa, fixtures, partido

TODO = {"handicap": True, "ambos": True, "en_vivo": True, "lesiones": True}


def con_handicap(clave, punto, local, visita, h2h=(2.0, 3.6, 3.9), punto_visita=None):
    c = casa(clave, h2h)
    c["markets"].append({"key": "spreads", "outcomes": [
        {"name": "América", "price": local, "point": punto},
        {"name": "Toluca", "price": visita,
         "point": -punto if punto_visita is None else punto_visita},
    ]})
    return c


def btts(clave, si, no):
    return {"key": clave, "title": clave, "markets": [{"key": "btts", "outcomes": [
        {"name": "Yes", "price": si}, {"name": "No", "price": no}]}]}


class MundoTodo(Mundo):
    def __init__(self, tmp_path, eventos, **config):
        self.pedidos = []
        self.ambos = [btts("pinnacle", 1.9, 1.9), btts("betx", 2.2, 1.7)]
        self.falla_ambos = self.falla_lesiones = self.falla_scores = False
        self.scores = []
        self.lesiones = [
            {"player": {"name": "Inventado Uno", "reason": "Rodilla", "type": "Missing Fixture"},
             "team": {"name": "Club América"}},
        ]
        super().__init__(tmp_path, eventos, **{**TODO, **config})

    def responder(self, peticion):
        self.pedidos.append(peticion)
        ruta = peticion.url.path
        if ruta == "/injuries":
            if self.falla_lesiones:
                return httpx.Response(500)
            return httpx.Response(200, json={"errors": [], "response": self.lesiones})
        if "/events/" in ruta:
            if self.falla_ambos:
                return httpx.Response(500)
            base = next(e for e in self.eventos if f"/events/{e['id']}/" in ruta)
            return httpx.Response(200, json={**base, "bookmakers": self.ambos},
                                  headers={"x-requests-remaining": "30"})
        if ruta.endswith("/scores"):
            if self.falla_scores:
                raise httpx.ConnectError(f"sin red {peticion.url}", request=peticion)
            return httpx.Response(200, json=self.scores, headers={"x-requests-remaining": "20"})
        return super().responder(peticion)


def marcador(reloj, horas=1, goles=("1", "0"), completed=False, ident="e1"):
    return {
        "id": ident, "sport_key": LIGA, "sport_title": "Liga",
        "commence_time": a_iso(INICIO + timedelta(hours=horas)),
        "home_team": "América", "away_team": "Toluca", "completed": completed,
        "last_update": a_iso(reloj.t),
        "scores": None if goles is None else [
            {"name": "América", "score": goles[0]}, {"name": "Toluca", "score": goles[1]}],
    }


# --- Hándicap ---

def test_handicap_agrupa_por_la_linea_del_local(tmp_path):
    m = MundoTodo(tmp_path, [partido([
        con_handicap("pinnacle", -1.5, 1.9, 1.9), con_handicap("betx", -1.5, 2.2, 1.7),
        con_handicap("cero", 0, 2.0, 1.8), con_handicap("otra", 1.5, 1.2, 4.0),
        con_handicap("rara", -1.5, 1.9, 1.9, punto_visita=-1.5),
    ])])
    m.actualizar()
    grupos = {x["linea"]: x for x in m.web.get("/api/eventos/1").json()["mercados"]
              if x["mercado"] == "handicap"}
    assert set(grupos) == {-1.5, 0.0, 1.5}
    g = grupos[-1.5]
    assert [s["nombre"] for s in g["selecciones"]] == ["América -1.5", "Toluca +1.5"]
    casas = {c["casa"]: c for c in g["casas"]}
    assert set(casas["pinnacle"]["momios"]) == {"local", "visita"}
    assert casas["betx"]["momios"]["local"]["ev_sharp"] == pytest.approx(0.1)
    assert casas["pinnacle"]["vig"] == pytest.approx(2 / 1.9 - 1)
    assert g["selecciones"][0]["p_poisson"] is not None
    assert g["selecciones"][0]["p_ponderado"] is None
    assert casas["rara"]["vig"] is None  # líneas incoherentes: conjunto incompleto
    assert [s["nombre"] for s in grupos[0.0]["selecciones"]] == ["América 0", "Toluca 0"]
    assert grupos[0.0]["selecciones"][0]["p_poisson"] is None
    for linea, puntos in (("-1.5", 1), ("0", 1), ("-0.0", 1)):
        serie = m.web.get(f"/api/eventos/1/historial?mercado=handicap&seleccion=local&linea={linea}")
        assert serie.status_code == 200 and len(serie.json()["series"]) >= puntos, linea
    assert m.web.get("/api/eventos/1/historial?mercado=handicap&seleccion=local").status_code == 422


def test_handicap_captura_manual_y_valor(tmp_path):
    m = MundoTodo(tmp_path, [partido([con_handicap("pinnacle", 0, 1.9, 1.9)])])
    m.actualizar()
    cuerpo = {"evento_id": 1, "casa": "Caliente", "mercado": "handicap", "linea": -0.0,
              "momios": {"local": 2.4, "visita": 1.5}}
    assert m.web.post("/api/momios", json=cuerpo).json() == {"guardados": 2}
    apuestas = m.web.get("/api/valor").json()["apuestas"]
    (apuesta,) = [a for a in apuestas if a["mercado"] == "handicap"]
    assert (apuesta["mercado"], apuesta["linea"], apuesta["casa"]) == ("handicap", 0, "caliente")
    for linea in (None, "1", 1001):
        assert m.web.post("/api/momios", json={**cuerpo, "linea": linea}).status_code == 422


def test_handicap_apagado_o_rechazado_no_tira_los_momios(tmp_path):
    pedidos = []

    def responder(peticion):
        pedidos.append(peticion.url.params["markets"])
        if "spreads" in peticion.url.params["markets"]:
            return httpx.Response(422)
        return httpx.Response(200, json=[partido([casa("pinnacle", (2.0, 3.6, 3.9))])])

    descarga = TheOddsApi(CLAVE, "us", httpx.MockTransport(responder), handicap=True).obtener((LIGA,))
    assert pedidos == ["h2h,totals,spreads", "h2h,totals"]
    assert descarga.eventos[0].precios and "hándicap" in descarga.avisos[0]


# --- Ambos anotan ---

def test_ambos_solo_futbol_en_48_horas(tmp_path):
    m = MundoTodo(tmp_path, [
        partido([casa("pinnacle", (2.0, 3.6, 3.9))], horas=24),
        partido([casa("pinnacle", (2.0, 3.6, 3.9))], ident="e2", horas=72),
    ])
    assert m.actualizar()["cuota_restante"] == 30
    urls = [p.url for p in m.pedidos if "/events/" in p.url.path]
    assert [u.path for u in urls] == [f"/v4/sports/{LIGA}/events/e1/odds"]
    assert urls[0].params["markets"] == "btts"
    ambos = m.detalle("ambos")
    assert ambos["linea"] is None
    assert [s["nombre"] for s in ambos["selecciones"]] == ["Sí", "No"]
    assert ambos["selecciones"][0]["p_sharp"] == pytest.approx(0.5)
    assert ambos["selecciones"][0]["p_poisson"] is not None
    assert m.detalle("ambos", 2) is None
    assert m.web.get("/api/eventos").json()["eventos"][0]["mercados"] == 2
    serie = m.web.get("/api/eventos/1/historial?mercado=ambos&seleccion=si").json()
    assert len(serie["series"]) == 2
    cuerpo = {"evento_id": 1, "casa": "Codere", "mercado": "ambos", "linea": None,
              "momios": {"si": 2.0, "no": 1.7}}
    assert m.web.post("/api/momios", json=cuerpo).status_code == 200


def test_ambos_que_falla_avisa_y_sigue(tmp_path):
    m = MundoTodo(tmp_path, [partido([SHARP], horas=24)])
    m.falla_ambos = True
    m.actualizar()
    assert m.detalle() is not None and m.detalle("ambos") is None
    avisos = m.web.get("/api/estado").json()["avisos"]
    assert any("ambos anotan" in a for a in avisos) and CLAVE not in " ".join(avisos)


SHARP = casa("pinnacle", (2.0, 3.6, 3.9))


# --- cambio ---

def test_cambio_contra_el_precio_anterior(tmp_path):
    m = Mundo(tmp_path, [partido([SHARP])])
    m.actualizar()

    def cambios():
        momios = m.detalle()["casas"][0]["momios"]
        return [momios[k]["cambio"] for k in ("local", "empate", "visita")]

    assert cambios() == [None, None, None]
    m.eventos = [partido([casa("pinnacle", (2.1, 3.5, 3.9))])]
    m.reloj.t += timedelta(minutes=1)
    m.actualizar()
    assert cambios() == ["sube", "baja", None]
    m.reloj.t += timedelta(minutes=1)
    m.actualizar()  # sin cambios: se conserva la última dirección
    assert cambios() == ["sube", "baja", None]


# --- En vivo ---

def test_vivo(tmp_path):
    m = MundoTodo(tmp_path, [partido([SHARP], horas=1)])
    m.actualizar()
    m.reloj.t = INICIO + timedelta(hours=2)
    assert m.web.get("/api/eventos").json()["eventos"] == []  # iniciado sin marcador
    m.scores = [marcador(m.reloj)]
    assert m.web.post("/api/vivo", headers=JSON).json() == {"vivos": 1}
    (e,) = m.web.get("/api/eventos").json()["eventos"]
    assert e["estado"] == "vivo" and e["casas"] == 0 and e["mejor_ev"] is None
    assert e["mercados"] == 0 and set(e["mejores"].values()) == {None}
    assert e["marcador"] == {"local": 1, "visita": 0, "minuto": None, "visto": a_iso(m.reloj.t)}
    detalle = m.web.get("/api/eventos/1").json()
    assert detalle["mercados"] == [] and detalle["evento"]["marcador"]["local"] == 1
    assert m.web.get("/api/estado").json()["cuota_restante"] == 20

    m.reloj.t += timedelta(minutes=16)  # marcador viejo
    assert m.web.get("/api/eventos").json()["eventos"] == []
    m.scores = [marcador(m.reloj, completed=True)]
    assert m.web.post("/api/vivo", headers=JSON).json() == {"vivos": 0}
    assert m.web.get("/api/eventos").json()["eventos"] == []


def test_vivo_sin_marcador_desaparecido_y_errores(tmp_path):
    m = MundoTodo(tmp_path, [])
    m.reloj.t = INICIO + timedelta(hours=2)
    m.scores = [marcador(m.reloj, goles=None)]
    assert m.web.post("/api/vivo", headers=JSON).json() == {"vivos": 0}
    m.scores = [marcador(m.reloj, goles=("2", "2"))]  # evento que solo llega por marcadores
    assert m.web.post("/api/vivo", headers=JSON).json() == {"vivos": 1}
    m.falla_scores = True
    respuesta = m.web.post("/api/vivo", headers=JSON)
    assert respuesta.status_code == 502 and CLAVE not in respuesta.text
    assert len(m.web.get("/api/eventos").json()["eventos"]) == 1
    with m.app.state.servicio._actualizando_vivo:
        assert m.web.post("/api/vivo", headers=JSON).status_code == 409
    m.falla_scores, m.scores = False, []
    assert m.web.post("/api/vivo", headers=JSON).json() == {"vivos": 0}
    assert m.web.post("/api/vivo").status_code == 415


def test_extras_apagados_por_defecto(tmp_path):
    m = MundoTodo(tmp_path, [partido([SHARP], horas=24)], **{k: False for k in TODO})
    m.actualizar()
    assert m.web.get("/api/estado").json()["funciones"] == {
        "vivo": False, "lesiones": False, "ambos": False, "handicap": False}
    assert m.web.post("/api/vivo", headers=JSON).status_code == 404
    assert [p.url.path for p in m.pedidos if "odds" in p.url.path] == [f"/v4/sports/{LIGA}/odds"]
    assert not any(p.url.path == "/injuries" for p in m.pedidos)
    config = cargar_config({"HANDICAP": "1", "LESIONES": "1", "AMBOS": "x"}, tmp_path / "no")
    assert config.handicap and config.lesiones and not config.ambos and len(config.avisos) == 2


# --- Estadísticas y lesiones ---

def test_estadisticas_y_lesiones(tmp_path):
    m = MundoTodo(tmp_path, [partido([SHARP], horas=24)])
    m.actualizar()
    (pedido,) = [p for p in m.pedidos if p.url.path == "/injuries"]
    assert dict(pedido.url.params) == {"league": "262", "season": "2026", "date": "2026-05-02"}
    s = m.web.get("/api/eventos/1/estadisticas").json()
    assert s["probabilidades"]["fuente"] == "sharp" and s["probabilidades"]["empate"] > 0
    assert len(s["forma"]["local"]) == 5 and set(s["forma"]["local"]) <= {"V", "E", "D"}
    assert s["goles"]["local"]["partidos"] == 8
    assert s["goles"]["local"]["a_favor"] == pytest.approx(1.5)
    h = s["h2h"]
    assert h["partidos"] == 4 == h["local"] + h["empate"] + h["visita"]
    assert h["ultimos"][0]["fecha"] > h["ultimos"][-1]["fecha"]
    assert h["ultimos"][0]["local"] in ("Club América", "Toluca FC")
    assert s["marcador_probable"]["p"] > 0
    assert s["lesiones"] == {
        "local": [{"jugador": "Inventado Uno", "motivo": "Rodilla", "foto": None}], "visita": []}

    m.falla_lesiones = True
    m.actualizar()  # falla: aviso, momios intactos y se conserva lo último
    assert m.web.get("/api/eventos/1/estadisticas").json()["lesiones"] is not None
    assert any("lesiones" in a for a in m.web.get("/api/estado").json()["avisos"])
    m.falla_lesiones, m.lesiones = False, []
    m.actualizar()  # respuesta vacía para toda la fecha: sin datos, no "sin bajas"
    assert m.web.get("/api/eventos/1/estadisticas").json()["lesiones"] is None

    m.reloj.t += timedelta(minutes=181)  # sin precios vigentes: cae a Poisson
    assert m.web.get("/api/eventos/1/estadisticas").json()["probabilidades"]["fuente"] == "poisson"
    assert m.web.get("/api/eventos/9/estadisticas").status_code == 404


def test_estadisticas_sin_cruce_no_inventa(tmp_path):
    m = MundoTodo(tmp_path, [partido([SHARP], horas=24)])
    m.resultados = fixtures(local="Otro Nombre")
    m.lesiones = [{"player": {"name": "X", "reason": None}, "team": {"name": "Tercero"}}]
    m.actualizar()
    s = m.web.get("/api/eventos/1/estadisticas").json()
    assert [s[k] for k in ("forma", "goles", "h2h", "marcador_probable", "lesiones")] == [None] * 5


def test_api_football_lesiones():
    def responder(peticion):
        return httpx.Response(200, json={"errors": [], "response": [
            {"player": {"name": "N", "reason": "Gripe", "type": "Questionable"},
             "team": {"name": "A"}}]})

    (baja,) = ApiFootball(CLAVE, httpx.MockTransport(responder)).lesiones(1, 2026, "2026-05-01")
    assert (baja.equipo, baja.jugador, baja.motivo) == ("A", "N", "Gripe (duda)")


# --- Demo y bases existentes ---

def test_demo_vivo_mercados_y_estadisticas(tmp_path):
    reloj = Reloj()
    web = TestClient(crear_app(Config(db_path=tmp_path / "x.db"), reloj=reloj),
                     base_url="http://localhost:8000")
    assert all(web.get("/api/estado").json()["funciones"].values())

    def vivos():
        return [e for e in web.get("/api/eventos").json()["eventos"] if e["estado"] == "vivo"]

    antes = vivos()
    assert len(antes) == 3 and all(e["marcador"] for e in antes)
    reloj.t += timedelta(hours=4)
    despues = vivos()
    assert {e["id"] for e in antes} <= {e["id"] for e in despues}
    assert all(e["marcador"]["visto"] == a_iso(reloj.t) for e in despues if e["id"] in
               {a["id"] for a in antes})
    assert web.post("/api/vivo", headers=JSON).json() == {"vivos": 3}
    reloj.t -= timedelta(hours=4)

    mercados, lesiones = set(), []
    for e in web.get("/api/eventos").json()["eventos"]:
        detalle = web.get(f"/api/eventos/{e['id']}").json()
        mercados |= {m["mercado"] for m in detalle["mercados"]}
        stats = web.get(f"/api/eventos/{e['id']}/estadisticas").json()
        assert stats["forma"] and stats["h2h"] is not None
        lesiones.append(stats["lesiones"])
    assert mercados == {"h2h", "totales", "handicap", "ambos"}
    assert any(x is None for x in lesiones)
    assert any(x and x["local"] + x["visita"] for x in lesiones)


def test_base_anterior_sigue_abriendo(tmp_path):
    ruta = tmp_path / "momios.db"
    viejo = ESQUEMA[:ESQUEMA.index("CREATE INDEX IF NOT EXISTS eventos_inicio")]
    with sqlite3.connect(ruta) as con:
        con.executescript(viejo)
        con.execute("INSERT INTO meta VALUES('modo','real')")
    web = TestClient(crear_app(Config(odds_api_key=CLAVE, db_path=ruta, en_vivo=True)),
                     base_url="http://localhost:8000")
    assert web.get("/api/eventos").json() == {"eventos": []}
