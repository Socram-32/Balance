"""Fases 2 y 3: alertas, picks, cierre, liquidación y programador. Sin red."""

import json
import logging
import sqlite3
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, rendimiento
from app.config import Config, cargar_config
from app.core.momios import quitar_vig
from app.programador import Programador
from app.proveedores.base import a_iso
from app.web import crear_app

from .test_datos_api import (
    BLANDA, CLAVE, CLAVE_FUTBOL, INICIO, JSON, LIGA, SHARP, Mundo, Reloj, casa, fixtures, partido,
)

TOKEN = "123:token-muy-secreto"
TELEGRAM = {"telegram_token": TOKEN, "telegram_chat_id": "777"}
P_LOCAL = quitar_vig([2.0, 3.6, 3.9])[0]


class MundoFases(Mundo):
    def __init__(self, tmp_path, eventos, **config):
        self.mensajes, self.scores, self.pedidos_scores = [], [], []
        self.falla_telegram = None
        super().__init__(tmp_path, eventos, **config)

    def responder(self, peticion):
        if peticion.url.host == "api.telegram.org":
            if self.falla_telegram == "red":
                raise httpx.ConnectError(f"sin red {peticion.url}", request=peticion)
            if self.falla_telegram:
                return httpx.Response(401, json={"ok": False})
            self.mensajes.append(json.loads(peticion.content))
            return httpx.Response(200, json={"ok": True})
        if peticion.url.path.endswith("/scores"):
            self.pedidos_scores.append(dict(peticion.url.params))
            return httpx.Response(200, json=self.scores, headers={"x-requests-remaining": "9"})
        return super().responder(peticion)

    def rendimiento(self, metodo="sharp"):
        return self.web.get(f"/api/rendimiento?metodo={metodo}").json()

    def estado(self):
        return self.web.get("/api/estado").json()

    def filas(self, sql, *args):
        with db.conexion(self.config.ruta_db) as con:
            return [dict(f) for f in con.execute(sql, args)]


def valor(precio, **kw):
    return partido([SHARP, casa("betx", (precio, 3.4, 3.5))], **kw)


def final(goles=("2", "1"), completed=True, ident="e1", horas=48):
    return {
        "id": ident, "sport_key": LIGA, "sport_title": "Liga",
        "commence_time": a_iso(INICIO + timedelta(hours=horas)),
        "home_team": "América", "away_team": "Toluca", "completed": completed,
        "scores": None if goles is None else [
            {"name": "América", "score": goles[0]}, {"name": "Toluca", "score": goles[1]}],
    }


# --- Alertas ---

def test_alerta_una_vez_y_repite_solo_si_sube_dos_puntos(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)], **TELEGRAM)
    m.actualizar()
    texto = m.mensajes[0]["text"]
    assert "parse_mode" not in m.mensajes[0] and m.mensajes[0]["chat_id"] == "777"
    assert "América vs Toluca" in texto and "betx".title() in texto
    assert "+130 (2.30)" in texto and "America/Mexico_City" in texto
    assert texto.endswith("Confirma el momio antes de apostar. +18")
    assert f"({1 / P_LOCAL:.2f})" in texto
    m.actualizar()
    m.eventos = [valor(2.32)]  # sube 1 punto
    m.actualizar()
    assert len(m.mensajes) == 1
    m.eventos = [valor(2.35)]  # 2.4 puntos sobre lo último avisado
    m.actualizar()
    assert len(m.mensajes) == 2
    assert m.estado()["alertas"] == {"telegram": True, "ev_min": 0.03, "ultima": a_iso(INICIO)}


@pytest.mark.parametrize("falla", ["red", "http"])
def test_fallo_de_telegram_avisa_y_reintenta(tmp_path, caplog, falla):
    caplog.set_level(logging.DEBUG)
    m = MundoFases(tmp_path, [valor(2.3)], **TELEGRAM)
    m.falla_telegram = falla
    m.actualizar()
    estado = m.estado()
    assert any("Telegram" in a for a in estado["avisos"]) and estado["alertas"]["ultima"] is None
    assert not m.filas("SELECT * FROM alertas")
    prueba = m.web.post("/api/alertas/prueba", headers=JSON)
    assert prueba.status_code == 502
    assert TOKEN not in json.dumps(estado) + prueba.text + caplog.text
    m.falla_telegram = None
    m.actualizar()
    assert len(m.mensajes) == 1 and not any("Telegram" in a for a in m.estado()["avisos"])


def test_el_error_de_telegram_no_encadena_el_token():
    from app.proveedores.base import ErrorProveedor
    from app.proveedores.telegram import Telegram

    def falla(peticion):
        raise httpx.ConnectError(f"sin red {peticion.url}", request=peticion)

    with pytest.raises(ErrorProveedor) as error:
        Telegram(TOKEN, "1", httpx.MockTransport(falla)).enviar("x")
    assert error.value.__context__ is None and TOKEN not in str(error.value)
    assert TOKEN not in repr(Config(**TELEGRAM))


def test_maximo_diez_y_el_resto_queda_pendiente(tmp_path):
    eventos = [valor(2.3 + i / 100, ident=f"e{i}") for i in range(12)]
    m = MundoFases(tmp_path, eventos, **TELEGRAM)
    m.actualizar()
    assert m.mensajes[0]["text"].count("vs Toluca") == 10 and "y 2 más" in m.mensajes[0]["text"]
    assert len(m.filas("SELECT * FROM alertas")) == 10
    m.actualizar()
    assert m.mensajes[1]["text"].count("vs Toluca") == 2


def test_la_demo_no_alerta_pero_permite_la_prueba(tmp_path):
    enviados = []

    def responder(peticion):
        enviados.append(json.loads(peticion.content)["text"])
        return httpx.Response(200, json={"ok": True})

    reloj = Reloj()
    app = crear_app(Config(db_path=tmp_path / "x.db", **TELEGRAM),
                    httpx.MockTransport(responder), reloj)
    web = TestClient(app, base_url="http://127.0.0.1:8000")
    assert web.post("/api/actualizar", headers=JSON).status_code == 200
    assert not enviados
    assert web.post("/api/alertas/prueba", headers=JSON).json() == {"enviado": True}
    assert "prueba" in enviados[0] and "EV" not in enviados[0]
    assert web.post("/api/alertas/prueba", headers=JSON).status_code == 429
    reloj.t += timedelta(seconds=30)
    assert web.post("/api/alertas/prueba", headers=JSON).status_code == 200


def test_sin_configurar_la_prueba_es_404(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)], telegram_token=TOKEN)
    m.actualizar()
    assert m.web.post("/api/alertas/prueba", headers=JSON).status_code == 404
    assert not m.mensajes and m.estado()["alertas"]["telegram"] is False


def test_zona_invalida_usa_utc(tmp_path):
    config = cargar_config({"ZONA_HORARIA": "Marte/Base"}, tmp_path / "no.env")
    assert any("ZONA_HORARIA" in a for a in config.avisos)
    m = MundoFases(tmp_path, [valor(2.3)], zona_horaria="../mal", **TELEGRAM)
    m.actualizar()
    assert "(UTC)" in m.mensajes[0]["text"]


# --- Registro, cierre y CLV ---

def test_primera_aparicion_no_se_reescribe_ni_se_borra(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)])
    m.actualizar()
    antes = m.filas("SELECT metodo, seleccion, casa, decimal, p, ev, registrado FROM picks")
    assert {f["metodo"] for f in antes} >= {"sharp"}
    m.reloj.t += timedelta(hours=1)
    for precio in (2.6, 1.8):  # sube y luego desaparece el valor
        m.eventos = [valor(precio)]
        m.actualizar()
    despues = m.filas("SELECT metodo, seleccion, casa, decimal, p, ev, registrado FROM picks")
    assert all(fila in despues for fila in antes)


def test_la_captura_manual_registra(tmp_path):
    m = MundoFases(tmp_path, [partido([SHARP])])
    m.actualizar()
    cuerpo = {"evento_id": 1, "casa": "Caliente", "mercado": "h2h", "linea": None,
              "momios": {"local": 2.4}}
    assert m.web.post("/api/momios", json=cuerpo).status_code == 200
    pick = next(p for p in m.rendimiento()["picks"] if p["casa"] == "caliente")
    assert pick["decimal"] == 2.4 and pick["clv"] is None and pick["resultado"] is None


def jugar(m, *antelaciones, eventos=None):
    """Actualiza a esas horas antes del inicio (hora 48) y avanza hasta después."""
    for horas in antelaciones:
        m.reloj.t = INICIO + timedelta(hours=48 - horas)
        if eventos:
            m.eventos = eventos
        m.actualizar()
    m.reloj.t = INICIO + timedelta(hours=49)


def test_clv_a_mano_con_cierre_fiable(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)])
    m.actualizar()
    m.reloj.t = INICIO + timedelta(hours=47, minutes=30)
    m.eventos = [partido([casa("pinnacle", (1.8, 3.8, 4.5)), casa("betx", (2.3, 3.4, 3.5))])]
    m.actualizar()
    m.reloj.t = INICIO + timedelta(hours=49)
    r = m.rendimiento()
    esperado = 2.3 * quitar_vig([1.8, 3.8, 4.5])[0] - 1
    pick = next(p for p in r["picks"] if p["seleccion"] == "local")
    assert pick["clv"] == pytest.approx(esperado)
    assert r["resumen"]["con_cierre"] >= 1 and r["veredicto"]["nivel"] == "insuficiente"


def test_cierre_lejano_no_es_fiable(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)])
    jugar(m, 2)
    assert m.rendimiento()["resumen"]["con_cierre"] == 0
    assert m.filas("SELECT t_cierre FROM picks")[0]["t_cierre"]


def test_pick_detectado_en_el_cierre_no_cuenta_para_clv(tmp_path):
    """Contra su propio precio, el CLV sería el EV: siempre positivo."""
    m = MundoFases(tmp_path, [valor(2.3)])
    jugar(m, 0.5, 0.25)
    r = m.rendimiento()
    assert r["resumen"]["picks"] >= 1 and r["resumen"]["con_cierre"] == 0


def test_reprogramado_manda_el_inicio_nuevo(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)])
    m.reloj.t = INICIO + timedelta(hours=47, minutes=30)
    m.actualizar()
    m.eventos = [partido([casa("betx", (2.3, 3.4, 3.5))], horas=72)]  # sin sharp ya
    m.actualizar()
    m.reloj.t = INICIO + timedelta(hours=73)
    r = m.rendimiento()
    assert r["picks"][0]["inicio"] == a_iso(INICIO + timedelta(hours=72))
    assert r["resumen"]["con_cierre"] == 0


# --- Liquidación ---

def test_liquida_con_api_football_a_12_horas(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)])
    jugar(m, 0.5)
    assert m.rendimiento()["resumen"]["liquidados"] == 0
    m.resultados = fixtures()
    m.resultados["response"].append({
        "fixture": {"date": a_iso(INICIO + timedelta(hours=59)), "status": {"short": "FT"}},
        "teams": {"home": {"name": "Club América"}, "away": {"name": "Toluca FC"}},
        "goals": {"home": 2, "away": 1},
    })
    m.actualizar()
    r = m.rendimiento()
    pick = next(p for p in r["picks"] if p["seleccion"] == "local")
    assert pick["resultado"] == "ganado" and pick["ganancia"] == pytest.approx(1.3)
    assert r["resumen"]["roi"] == r["resumen"]["unidades"] / r["resumen"]["liquidados"]
    assert not m.pedidos_scores  # RESULTADOS_AUTO apagado


def test_resultados_auto_reglas(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)], resultados_auto=True)
    m.actualizar()
    m.eventos = []
    m.reloj.t = INICIO + timedelta(hours=50)  # iniciado hace 2 h
    m.actualizar()
    assert not m.pedidos_scores
    m.reloj.t = INICIO + timedelta(hours=52)
    m.scores = [final(goles=None)]  # terminado sin marcador: no se supone
    m.actualizar()
    assert m.pedidos_scores[0]["daysFrom"] == "3" and len(m.pedidos_scores) == 1
    assert m.rendimiento()["resumen"]["liquidados"] == 0
    m.scores = [final()]
    m.reloj.t += timedelta(hours=5)
    m.actualizar()
    assert len(m.pedidos_scores) == 1  # aún no pasan 6 h
    m.reloj.t += timedelta(hours=2)
    m.actualizar()
    assert len(m.pedidos_scores) == 2
    assert m.rendimiento()["resumen"]["pendientes"] == 0
    m.reloj.t += timedelta(hours=7)
    m.actualizar()
    assert len(m.pedidos_scores) == 2  # nada pendiente


def test_marcador_parcial_no_liquida(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)], en_vivo=True)
    m.actualizar()
    m.reloj.t = INICIO + timedelta(hours=49)
    m.scores = [final(completed=False)]
    m.web.post("/api/vivo", headers=JSON)
    m.scores = [final(goles=None)]
    m.web.post("/api/vivo", headers=JSON)
    assert m.rendimiento()["resumen"]["liquidados"] == 0
    m.scores = [final()]
    m.web.post("/api/vivo", headers=JSON)
    assert m.rendimiento()["resumen"]["pendientes"] == 0


# --- Programador ---

def test_cierre_auto_con_reloj_falso(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)], cierre_auto=True)
    servicio = m.app.state.servicio
    m.actualizar()
    programador = Programador(servicio, m.reloj)
    inicio = INICIO + timedelta(hours=48)
    m.reloj.t = inicio - timedelta(minutes=11)
    assert not programador.revisar()
    m.reloj.t = inicio - timedelta(minutes=10)
    m.falla_momios = True
    assert not programador.revisar() and servicio.aviso_automatico
    m.falla_momios = False
    m.reloj.t += timedelta(minutes=4)
    assert not programador.revisar()  # espera 5 min tras un fallo
    m.reloj.t += timedelta(minutes=1)
    with servicio._actualizando:  # hay una manual en curso
        assert not programador.revisar()
    assert programador.revisar() and servicio.aviso_automatico is None
    m.reloj.t += timedelta(minutes=1)
    assert not programador.revisar()  # actualizada hace menos de 10 min


def test_periodica_y_apagado(tmp_path):
    m = MundoFases(tmp_path, [valor(2.3)], minutos_actualizar=30)
    programador = Programador(m.app.state.servicio, m.reloj)
    m.reloj.t += timedelta(minutes=29)
    assert not programador.revisar()
    m.reloj.t += timedelta(minutes=1)
    assert programador.revisar() and not programador.revisar()


# --- Rendimiento ---

@pytest.mark.parametrize("clvs,nivel", [
    ([0.05] * 49, "insuficiente"), ([0.02, 0.04] * 25, "favorable"),
    ([-0.02, -0.04] * 25, "desfavorable"), ([-0.05, 0.05] * 25, "neutral"),
])
def test_veredicto(clvs, nivel):
    assert rendimiento.veredicto(clvs)["nivel"] == nivel


def test_calibracion_sin_medios_ni_devoluciones():
    base = {"evento_id": 1, "p_cierre": None, "inicio": "2026-01-01T00:00:00Z", "decimal": 2.0,
            "ev": 0.05, "deporte": LIGA, "liga": "L", "local": "a", "visita": "b",
            "mercado": "h2h", "linea": None, "seleccion": "local", "casa": "x", "registrado": "t"}
    filas = [{**base, "p": p, "fraccion": f}
             for p, f in ((0.5, 1), (0.55, -1), (0.9, 1), (0.5, 0), (0.5, 0.5), (0.3, None))]

    class Sin:
        def de_partido(self, *a):
            return {"local": None, "visita": None}

    r = rendimiento.calcular(filas, "2026-02-01T00:00:00Z", Sin())
    assert r["calibracion"] == [
        {"desde": 0.4, "hasta": 0.6, "n": 2, "p_media": pytest.approx(0.525), "acierto": 0.5},
        {"desde": 0.8, "hasta": 1.0, "n": 1, "p_media": 0.9, "acierto": 1.0},
    ]
    assert r["resumen"]["ganados"] == 3 and r["resumen"]["devueltos"] == 1
    assert r["resumen"]["unidades"] == pytest.approx(1 - 1 + 1 + 0.5)


def test_demo_tiene_historial_determinista_fuera_de_partidos(tmp_path):
    app = crear_app(Config(db_path=tmp_path / "x.db"), reloj=Reloj())
    web = TestClient(app, base_url="http://127.0.0.1:8000")
    niveles = {}
    for metodo in ("sharp", "poisson", "ponderado"):
        r = web.get(f"/api/rendimiento?metodo={metodo}").json()
        assert r["demo"] and r["resumen"]["con_cierre"] >= 50 and r["calibracion"]
        niveles[metodo] = r["veredicto"]["nivel"]
        if metodo == "ponderado":
            assert r["resumen"]["clv_promedio"] < 0
    assert niveles == {"sharp": "favorable", "poisson": "neutral", "ponderado": "desfavorable"}
    eventos = web.get("/api/eventos").json()["eventos"]
    assert all(e["inicio"] > a_iso(INICIO) or e["estado"] == "vivo" for e in eventos)
    assert len(eventos) == 32
    assert web.get("/api/rendimiento?metodo=otro").status_code == 422


# --- Base existente ---

def test_migra_una_base_anterior(tmp_path):
    ruta = tmp_path / "momios.db"
    con = sqlite3.connect(ruta)
    con.executescript(db.ESQUEMA.split("-- Fases 2 y 3")[0])
    con.execute("INSERT INTO meta VALUES('modo','real')")
    con.execute("INSERT INTO eventos VALUES(1,'viejo',?,'L','2020-01-01T00:00:00Z','a','b',0)",
                (LIGA,))
    con.commit()
    con.close()
    m = MundoFases(tmp_path, [valor(2.3)])
    m.actualizar()
    assert m.filas("SELECT externo FROM eventos WHERE id=1") == [{"externo": "viejo"}]
    assert m.filas("SELECT * FROM picks")


def test_interruptores_desde_el_entorno(tmp_path):
    c = cargar_config({"CIERRE_AUTO": "1", "RESULTADOS_AUTO": "1", "ALERTA_EV_MIN": "0.05",
                       "TELEGRAM_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": "1"}, tmp_path / "no.env")
    assert c.cierre_auto and c.resultados_auto and c.alerta_ev_min == 0.05
    assert TOKEN not in repr(c)
