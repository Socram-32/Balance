"""Lógica de la aplicación: actualizar datos y calcular valor sobre lo vigente."""

import json
import logging
import math
import re
import threading
import unicodedata
from datetime import timedelta

import httpx

from . import db
from .config import Config
from .core.modelos import Resultado, fuerzas, poisson, poisson_totales, ponderado
from .core.momios import prob_implicita, quitar_vig, vig
from .core.valor import arbitraje, kelly, valor_esperado
from .proveedores.api_football import ApiFootball
from .proveedores.base import ErrorProveedor, a_iso, ahora
from .proveedores.demo import NOMBRES_DEPORTES, Demo
from .proveedores.the_odds_api import TheOddsApi

registro = logging.getLogger("momios")

METODOS = ("sharp", "poisson", "ponderado")
NOMBRES = {"soccer_mexico_ligamx": "Liga MX", "basketball_nba": "NBA", **NOMBRES_DEPORTES}


class ErrorApp(Exception):
    def __init__(self, codigo: int, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


def _plano(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin_acentos if not unicodedata.combining(c)).casefold()


def normalizar_equipo(nombre: str) -> str:
    """Sin acentos, mayúsculas, puntuación ni las palabras FC, CF y Club."""
    plano = _plano(nombre).replace(".", "")
    return " ".join(p for p in re.findall(r"[^\W_]+", plano) if p not in ("fc", "cf", "club"))


def _solo_alfanumerico(texto: str) -> str:
    return "".join(c for c in _plano(texto) if c.isalnum())


class Modelos:
    """Cruce de equipos con resultados. Sin cruce exacto no hay modelo."""

    def __init__(self, filas, alias: dict):
        self._alias = {normalizar_equipo(k): normalizar_equipo(v) for k, v in alias.items()}
        self._ligas: dict[str, list[Resultado]] = {}
        self._formas: dict[tuple[str, str], set[str]] = {}
        for f in filas:
            local, visita = self.canon(f["local"]), self.canon(f["visita"])
            self._formas.setdefault((f["liga"], local), set()).add(f["local"])
            self._formas.setdefault((f["liga"], visita), set()).add(f["visita"])
            self._ligas.setdefault(f["liga"], []).append(
                Resultado(f["fecha"], local, visita, f["goles_local"], f["goles_visita"])
            )

    def canon(self, nombre: str) -> str:
        normal = normalizar_equipo(nombre)
        return self._alias.get(normal, normal)

    def calcular(self, deporte: str, local: str, visita: str):
        """(lambdas | None, ponderado | None) usando solo resultados de esa liga."""
        a, b = self.canon(local), self.canon(visita)
        formas = [self._formas.get((deporte, x), ()) for x in (a, b)]
        # Dos equipos distintos con el mismo nombre normalizado serían adivinar.
        if not a or not b or a == b or any(len(f) != 1 for f in formas):
            return None, None
        resultados = self._ligas[deporte]
        try:
            lambdas = fuerzas(resultados, a, b)
        except ValueError:
            lambdas = None
        try:
            pesos = ponderado(resultados, a, b)
        except ValueError:
            pesos = None
        return lambdas, pesos


class Servicio:
    def __init__(self, config: Config, transporte: httpx.BaseTransport | None = None, reloj=ahora):
        self.config = config
        self.reloj = reloj
        self.ruta = config.ruta_db
        self.aviso_automatico: str | None = None
        self._actualizando = threading.Lock()
        db.inicializar(self.ruta, config.demo)
        if config.demo:
            self.demo = Demo(reloj())
            self._sembrar_demo()
        else:
            self.momios = TheOddsApi(config.odds_api_key, config.regiones, transporte)
            self.futbol = (
                ApiFootball(config.api_football_key, transporte) if config.api_football_key else None
            )

    @property
    def deportes(self) -> tuple[str, ...]:
        return tuple(NOMBRES_DEPORTES) if self.config.demo else self.config.deportes

    # --- Escritura ---

    def _sembrar_demo(self) -> None:
        with db.conexion(self.ruta, escritura=True) as con:
            db.vaciar_demo(con)
            for momento, descarga in self.demo.historial():
                db.guardar_descarga(con, descarga, self.deportes, a_iso(momento), True)
            db.guardar_resultados(con, self.demo.resultados[0].liga, self.demo.resultados)
            db.guardar_meta(con, "ultima_actualizacion", a_iso(self.demo.momento))

    def actualizar(self) -> dict:
        if not self._actualizando.acquire(blocking=False):
            raise ErrorApp(409, "Ya hay una actualización en curso.")
        try:
            return self._actualizar()
        finally:
            self._actualizando.release()

    def _actualizar(self) -> dict:
        # Primero se descarga todo; la base solo se toca si los momios llegaron completos.
        resultados, avisos = {}, []
        if self.config.demo:
            descarga = self.demo.instantanea()
            resultados[self.demo.resultados[0].liga] = self.demo.resultados
        else:
            try:
                descarga = self.momios.obtener(self.deportes)
            except ErrorProveedor as exc:
                raise ErrorApp(502, str(exc)) from None
            resultados, avisos = self._resultados()
        momento = a_iso(self.reloj())
        with db.conexion(self.ruta, escritura=True) as con:
            eventos, momios = db.guardar_descarga(
                con, descarga, self.deportes, momento, self.config.demo
            )
            for deporte, lista in resultados.items():
                db.guardar_resultados(con, deporte, lista)
            db.guardar_meta(con, "ultima_actualizacion", momento)
            db.guardar_meta(con, "cuota_restante", descarga.cuota_restante)
            db.guardar_meta(con, "avisos", json.dumps(avisos, ensure_ascii=False))
        self.aviso_automatico = None
        return {"eventos": eventos, "momios": momios, "cuota_restante": descarga.cuota_restante}

    def _resultados(self) -> tuple[dict, list[str]]:
        ligas = [x for x in self.config.ligas_football if x[0] in self.deportes]
        if not ligas:
            return {}, []
        if self.futbol is None:
            return {}, ["Sin API_FOOTBALL_KEY: no se actualizan los resultados de los modelos."]
        resultados, avisos, fallidos = {}, [], set()
        for deporte, liga, temporada in ligas:
            try:
                resultados.setdefault(deporte, []).extend(
                    self.futbol.obtener(deporte, liga, temporada)
                )
            except ErrorProveedor as exc:
                avisos.append(f"No se actualizaron los resultados de {deporte}: {exc}")
                fallidos.add(deporte)
        # Un fallo o una respuesta vacía no borran el historial que ya se tenía.
        for deporte, lista in list(resultados.items()):
            if deporte in fallidos or not lista:
                del resultados[deporte]
                if deporte not in fallidos:
                    avisos.append(
                        f"API-Football no devolvió partidos para {deporte}; revisa la temporada."
                    )
        return resultados, avisos

    def capturar(self, cuerpo) -> dict:
        def invalido(mensaje):
            raise ErrorApp(422, mensaje)

        if not isinstance(cuerpo, dict):
            invalido("El cuerpo debe ser un objeto JSON.")
        evento_id, casa = cuerpo.get("evento_id"), cuerpo.get("casa")
        mercado, linea, momios = cuerpo.get("mercado"), cuerpo.get("linea"), cuerpo.get("momios")
        if type(evento_id) is not int or not 0 < evento_id < 2**63:
            invalido("evento_id debe ser un entero positivo.")
        if not isinstance(casa, str) or not 1 <= len(casa.strip()) <= 40 or not casa.strip().isprintable():
            invalido("La casa debe tener entre 1 y 40 caracteres.")
        casa = casa.strip()
        compacta = _solo_alfanumerico(casa)
        if not compacta:
            invalido("La casa debe incluir letras o números.")
        if mercado == "h2h":
            if linea is not None:
                invalido("El mercado h2h no lleva línea.")
        elif mercado == "totales":
            if type(linea) not in (int, float) or not 0 < linea <= 1000:
                invalido("El mercado totales requiere una línea positiva.")
            linea = float(linea)
        else:
            invalido("Mercado no válido: usa h2h o totales.")
        if not isinstance(momios, dict) or not momios:
            invalido("Faltan los momios.")
        for valor in momios.values():
            if type(valor) not in (int, float) or not 1 < valor <= 1000:
                invalido("Cada momio decimal debe ser mayor que 1 y de 1000 como máximo.")

        momento = a_iso(self.reloj())
        with db.conexion(self.ruta, escritura=True) as con:
            evento = con.execute("SELECT * FROM eventos WHERE id=?", (evento_id,)).fetchone()
            if evento is None:
                raise ErrorApp(404, "No existe ese evento.")
            if evento["inicio"] <= momento:
                invalido("El evento ya inició.")
            claves = ("mas", "menos") if mercado == "totales" else (
                ("local", "empate", "visita") if self._tiene_empate(con, evento)
                else ("local", "visita")
            )
            if not set(momios) <= set(claves):
                invalido(f"Selecciones no válidas; usa: {', '.join(claves)}.")

            clave = None
            reservadas = {_solo_alfanumerico(self.config.casa_sharp)}
            for fila in con.execute("SELECT * FROM casas").fetchall():
                nombres = {_solo_alfanumerico(fila["clave"]), _solo_alfanumerico(fila["nombre"])}
                if not fila["manual"]:
                    reservadas |= nombres
                elif compacta in nombres:
                    clave = fila["clave"]
            if compacta in reservadas:
                invalido("Esa casa la publica el proveedor; no se captura a mano.")
            if clave is None:
                clave = "_".join(re.findall(r"[^\W_]+", _plano(casa)))
                con.execute("INSERT OR REPLACE INTO casas VALUES(?,?,1)", (clave, casa))
            # La captura sustituye todo lo anterior de esa casa, mercado y línea.
            con.execute(
                "UPDATE vistos SET vigente=0 WHERE evento_id=? AND casa=? AND mercado=? "
                "AND linea IS ?",
                (evento_id, clave, mercado, linea),
            )
            for seleccion, valor in momios.items():
                db.guardar_precio(
                    con, evento_id, clave, mercado, linea, seleccion, float(valor), momento, True
                )
        return {"guardados": len(momios)}

    # --- Lectura ---

    @staticmethod
    def _tiene_empate(con, evento) -> bool:
        if evento["deporte"].startswith("soccer"):
            return True
        return con.execute(
            "SELECT 1 FROM vistos WHERE evento_id=? AND seleccion='empate' LIMIT 1", (evento["id"],)
        ).fetchone() is not None

    def analisis(self, deporte: str | None = None, evento_id: int | None = None) -> list[tuple]:
        """[(fila del evento, mercados)] con solo precios vigentes, ordenados por inicio."""
        momento = self.reloj()
        ahora_iso = a_iso(momento)
        limite = a_iso(momento - timedelta(minutes=self.config.minutos_vigencia))
        with db.conexion(self.ruta) as con:
            if evento_id is not None:
                sql, args = "SELECT * FROM eventos WHERE id=?", [evento_id]
            else:
                sql, args = "SELECT * FROM eventos WHERE inicio>?", [ahora_iso]
            if deporte:
                sql += " AND deporte=?"
                args.append(deporte)
            eventos = con.execute(sql + " ORDER BY inicio, id", args).fetchall()
            filtro, args = "", [limite]
            if evento_id is not None:
                filtro, args = " AND evento_id=?", [limite, evento_id]
            filas: dict[int, list] = {}
            for f in con.execute(
                f"SELECT * FROM vistos WHERE vigente=1 AND visto>=?{filtro} ORDER BY casa", args
            ):
                filas.setdefault(f["evento_id"], []).append(f)
            modelos = Modelos(
                con.execute("SELECT * FROM resultados ORDER BY fecha"), self.config.alias_equipos
            )
            empates = {e["id"]: self._tiene_empate(con, e) for e in eventos}
        return [
            (
                e,
                self._mercados(e, filas.get(e["id"], []) if e["inicio"] > ahora_iso else [],
                               empates[e["id"]], modelos),
            )
            for e in eventos
        ]

    def _mercados(self, evento, filas, empate: bool, modelos: Modelos) -> list[dict]:
        grupos: dict[tuple, dict] = {}
        for f in filas:
            grupos.setdefault((f["mercado"], f["linea"]), {}).setdefault(f["casa"], {})[
                f["seleccion"]
            ] = f
        if not grupos:
            return []
        lambdas, pesos = None, None
        # Los modelos siempre dan empate: solo valen en fútbol.
        if evento["deporte"].startswith("soccer"):
            lambdas, pesos = modelos.calcular(evento["deporte"], evento["local"], evento["visita"])

        mercados = []
        for (mercado, linea), casas in sorted(grupos.items(), key=lambda g: (g[0][0], g[0][1] or 0)):
            if mercado == "h2h":
                claves = ["local", "empate", "visita"] if empate else ["local", "visita"]
                nombres = {"local": evento["local"], "empate": "Empate", "visita": evento["visita"]}
            else:
                claves = ["mas", "menos"]
                nombres = {"mas": f"Más de {linea:g}", "menos": f"Menos de {linea:g}"}

            p = {metodo: {} for metodo in METODOS}
            sharp = casas.get(self.config.casa_sharp, {})
            if all(c in sharp for c in claves):
                p["sharp"] = dict(zip(claves, quitar_vig([sharp[c]["decimal"] for c in claves])))
            if mercado == "h2h":
                if lambdas:
                    p["poisson"] = poisson(*lambdas)
                if pesos:
                    p["ponderado"] = pesos
            elif lambdas and linea % 1 == 0.5:
                p["poisson"] = poisson_totales(*lambdas, linea)

            lista, mejores = [], {}
            for casa, precios in casas.items():
                momios = {}
                for clave in claves:
                    if clave not in precios:
                        continue
                    decimal = precios[clave]["decimal"]
                    momios[clave] = {"decimal": decimal}
                    for metodo in METODOS:
                        prob = p[metodo].get(clave)
                        propia = metodo == "sharp" and casa == self.config.casa_sharp
                        momios[clave][f"ev_{metodo}"] = (
                            None if prob is None or propia else valor_esperado(prob, decimal)
                        )
                    if clave not in mejores or decimal > mejores[clave][0]:
                        mejores[clave] = (decimal, casa)
                if not momios:
                    continue
                completo = len(momios) == len(claves)
                lista.append({
                    "casa": casa,
                    "manual": any(x["manual"] for x in precios.values()),
                    "visto": min(x["visto"] for x in precios.values()),
                    "vig": vig([momios[c]["decimal"] for c in claves]) if completo else None,
                    "momios": momios,
                })

            oportunidad = None
            if all(c in mejores for c in claves):
                hallado = arbitraje([mejores[c][0] for c in claves])
                if hallado:
                    oportunidad = {
                        "ganancia": hallado["ganancia"],
                        "piernas": [
                            {"seleccion": c, "casa": mejores[c][1], "decimal": mejores[c][0],
                             "reparto": reparto}
                            for c, reparto in zip(claves, hallado["repartos"])
                        ],
                    }
            mercados.append({
                "mercado": mercado,
                "linea": linea,
                "selecciones": [
                    {"clave": c, "nombre": nombres[c],
                     **{f"p_{m}": p[m].get(c) for m in METODOS}}
                    for c in claves
                ],
                "casas": lista,
                "arbitraje": oportunidad,
            })
        return mercados

    def estado(self) -> dict:
        with db.conexion(self.ruta) as con:
            ultima = db.leer_meta(con, "ultima_actualizacion")
            cuota = db.leer_meta(con, "cuota_restante")
            avisos = json.loads(db.leer_meta(con, "avisos") or "[]")
            casas = con.execute("SELECT * FROM casas ORDER BY clave").fetchall()
        fijos = list(self.config.avisos)
        if self.aviso_automatico:
            fijos.append(self.aviso_automatico)
        return {
            "demo": self.config.demo,
            "casa_sharp": self.config.casa_sharp,
            "ev_minimo": self.config.ev_minimo,
            "ultima_actualizacion": ultima,
            "cuota_restante": None if cuota is None else int(cuota),
            "minutos_vigencia": self.config.minutos_vigencia,
            "casas": [
                {"clave": c["clave"], "nombre": c["nombre"],
                 "url": self.config.afiliados.get(c["clave"])}
                for c in casas
            ],
            "deportes": [
                {"clave": d, "nombre": NOMBRES.get(d, d.replace("_", " ").title())}
                for d in self.deportes
            ],
            "avisos": fijos + avisos,
        }

    def eventos(self, deporte: str | None = None) -> dict:
        salida = []
        for e, mercados in self.analisis(deporte):
            casas, evs = set(), []
            mejores = {"local": None, "empate": None, "visita": None}
            for m in mercados:
                for c in m["casas"]:
                    casas.add(c["casa"])
                    for clave, momio in c["momios"].items():
                        if momio["ev_sharp"] is not None:
                            evs.append(momio["ev_sharp"])
                        if m["mercado"] == "h2h" and (
                            mejores[clave] is None or momio["decimal"] > mejores[clave]["decimal"]
                        ):
                            mejores[clave] = {"decimal": momio["decimal"], "casa": c["casa"]}
            salida.append({
                **{k: e[k] for k in ("id", "deporte", "liga", "inicio", "local", "visita")},
                "casas": len(casas),
                "mejores": mejores,
                "mejor_ev": max(evs, default=None),
            })
        return {"eventos": salida}

    def evento(self, evento_id: int) -> dict:
        analisis = self.analisis(evento_id=evento_id) if 0 < evento_id < 2**63 else []
        if not analisis:
            raise ErrorApp(404, "No existe ese evento.")
        e, mercados = analisis[0]
        return {
            "evento": {k: e[k] for k in ("id", "deporte", "liga", "inicio", "local", "visita")},
            "mercados": mercados,
        }

    def historial(self, evento_id: int, mercado: str, seleccion: str, linea: str | None) -> dict:
        claves = {"h2h": ("local", "empate", "visita"), "totales": ("mas", "menos")}
        if mercado not in claves or seleccion not in claves[mercado]:
            raise ErrorApp(422, "Mercado o selección no válidos.")
        numero = None
        if mercado == "totales":
            try:
                numero = float(linea or "")
            except ValueError:
                numero = math.nan
            if not math.isfinite(numero):
                raise ErrorApp(422, "El mercado totales requiere el parámetro linea.")
        if not 0 < evento_id < 2**63:
            raise ErrorApp(404, "No existe ese evento.")
        filtro = (evento_id, mercado, seleccion, numero)
        with db.conexion(self.ruta) as con:
            if not con.execute("SELECT 1 FROM eventos WHERE id=?", (evento_id,)).fetchone():
                raise ErrorApp(404, "No existe ese evento.")
            series: dict[str, list] = {}
            for f in con.execute(
                "SELECT casa, capturado, decimal FROM momios WHERE evento_id=? AND mercado=? "
                "AND seleccion=? AND linea IS ? ORDER BY capturado, id", filtro
            ):
                series.setdefault(f["casa"], []).append(
                    {"t": f["capturado"], "decimal": f["decimal"]}
                )
            # El último precio se prolonga hasta la última vez que se vio.
            for f in con.execute(
                "SELECT casa, visto, decimal FROM vistos WHERE evento_id=? AND mercado=? "
                "AND seleccion=? AND linea IS ?", filtro
            ):
                puntos = series.get(f["casa"])
                if puntos and f["visto"] > puntos[-1]["t"]:
                    puntos.append({"t": f["visto"], "decimal": f["decimal"]})
        return {"series": [{"casa": c, "puntos": p} for c, p in sorted(series.items())]}

    def valor(self, metodo: str = "sharp", ev_min: float | None = None) -> dict:
        if metodo not in METODOS:
            raise ErrorApp(422, "Método no válido: usa sharp, poisson o ponderado.")
        ev_min = self.config.ev_minimo if ev_min is None else ev_min
        if not math.isfinite(ev_min):
            raise ErrorApp(422, "ev_min debe ser un número.")
        apuestas = []
        for e, mercados in self.analisis():
            for m in mercados:
                selecciones = {s["clave"]: s for s in m["selecciones"]}
                for c in m["casas"]:
                    for clave, momio in c["momios"].items():
                        ev = momio[f"ev_{metodo}"]
                        if ev is None or ev <= 0 or ev < ev_min:
                            continue
                        p_real = selecciones[clave][f"p_{metodo}"]
                        apuestas.append({
                            "evento_id": e["id"],
                            **{k: e[k] for k in ("deporte", "liga", "inicio", "local", "visita")},
                            "mercado": m["mercado"],
                            "linea": m["linea"],
                            "seleccion": clave,
                            "seleccion_nombre": selecciones[clave]["nombre"],
                            "casa": c["casa"],
                            "manual": c["manual"],
                            "decimal": momio["decimal"],
                            "p_implicita": prob_implicita(momio["decimal"]),
                            "p_real": p_real,
                            "ev": ev,
                            "kelly": kelly(p_real, momio["decimal"]),
                            "visto": c["visto"],
                        })
        return {"apuestas": sorted(apuestas, key=lambda a: -a["ev"])}

    def arbitrajes(self) -> dict:
        lista = [
            {
                "evento_id": e["id"],
                **{k: e[k] for k in ("liga", "inicio", "local", "visita")},
                "mercado": m["mercado"],
                "linea": m["linea"],
                **m["arbitraje"],
            }
            for e, mercados in self.analisis()
            for m in mercados
            if m["arbitraje"]
        ]
        return {"arbitrajes": sorted(lista, key=lambda a: -a["ganancia"])}

    def actualizar_periodicamente(self, detener: threading.Event) -> None:
        while not detener.wait(self.config.minutos_actualizar * 60):
            try:
                self.actualizar()
            except ErrorApp as exc:
                if exc.codigo != 409:
                    self.aviso_automatico = f"Falló la actualización automática: {exc.mensaje}"
            except Exception as exc:  # el hilo no debe morir
                registro.error("Fallo en la actualización automática: %s", type(exc).__name__)
                self.aviso_automatico = "Falló la actualización automática."
