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
from .core.modelos import (
    Resultado, fuerzas, marcador_probable, poisson, poisson_ambos, poisson_handicap,
    poisson_totales, ponderado,
)
from .core.momios import prob_implicita, quitar_vig, vig
from .core.valor import arbitraje, kelly, valor_esperado
from .proveedores.api_football import ApiFootball
from .proveedores.base import ErrorProveedor, a_iso, ahora
from .proveedores.demo import NOMBRES_DEPORTES, Demo
from .proveedores.the_odds_api import TheOddsApi

registro = logging.getLogger("momios")

METODOS = ("sharp", "poisson", "ponderado")
MERCADOS = ("h2h", "totales", "handicap", "ambos")  # en el orden en que se muestran
GRUPOS = {"soccer": "futbol", "americanfootball": "americano", "basketball": "baloncesto",
          "baseball": "beisbol", "tennis": "tenis"}
MINUTOS_MARCADOR = 15
HORAS_LESIONES = 48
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


def _claves(mercado: str, empate: bool) -> tuple[str, ...]:
    if mercado == "totales":
        return ("mas", "menos")
    if mercado == "ambos":
        return ("si", "no")
    if mercado == "h2h" and empate:
        return ("local", "empate", "visita")
    return ("local", "visita")


def _con_signo(linea: float) -> str:
    return f"{linea:+g}" if linea else "0"


def _nombres(evento, mercado: str, linea: float | None) -> dict[str, str]:
    if mercado == "totales":
        return {"mas": f"Más de {linea:g}", "menos": f"Menos de {linea:g}"}
    if mercado == "ambos":
        return {"si": "Sí", "no": "No"}
    if mercado == "handicap":
        return {"local": f"{evento['local']} {_con_signo(linea)}",
                "visita": f"{evento['visita']} {_con_signo(-linea)}"}
    return {"local": evento["local"], "empate": "Empate", "visita": evento["visita"]}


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

    def cruce(self, deporte: str, local: str, visita: str) -> tuple[str, str] | None:
        """Nombres canónicos de ambos equipos, o None si no hay cruce exacto."""
        a, b = self.canon(local), self.canon(visita)
        formas = [self._formas.get((deporte, x), ()) for x in (a, b)]
        # Dos equipos distintos con el mismo nombre normalizado serían adivinar.
        if not a or not b or a == b or any(len(f) != 1 for f in formas):
            return None
        return a, b

    def resultados(self, deporte: str) -> list[Resultado]:
        return self._ligas.get(deporte, [])

    def originales(self, deporte: str, canonico: str) -> set[str]:
        return self._formas.get((deporte, canonico), set())

    def calcular(self, deporte: str, local: str, visita: str):
        """(lambdas | None, ponderado | None) usando solo resultados de esa liga."""
        equipos = self.cruce(deporte, local, visita)
        if equipos is None:
            return None, None
        a, b = equipos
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


class Escudos:
    """Escudo por equipo: primero ESCUDOS; si no, API-Football de esa liga."""

    def __init__(self, filas, alias: dict, propios: dict):
        self._canon = Modelos([], alias).canon
        self._propios: dict[str, set[str]] = {}
        for nombre, url in propios.items():
            self._propios.setdefault(self._canon(nombre), set()).add(url)
        self._equipos: dict[tuple[str, str], dict[str, str | None]] = {}
        for f in filas:
            clave = (f["liga"], self._canon(f["nombre"]))
            self._equipos.setdefault(clave, {})[f["nombre"]] = f["escudo"]

    def de_partido(self, deporte: str, local: str, visita: str) -> dict:
        a, b = self._canon(local), self._canon(visita)
        if a == b:
            return {"local": None, "visita": None}
        return {"local": self._de(deporte, a), "visita": self._de(deporte, b)}

    def _de(self, deporte: str, equipo: str) -> str | None:
        if not equipo:
            return None
        if equipo in self._propios:
            urls = self._propios[equipo]
        else:  # dos nombres distintos que coinciden serían adivinar
            urls = self._equipos.get((deporte, equipo), {}).values()
        return next(iter(urls)) if len(urls) == 1 else None


class Servicio:
    def __init__(self, config: Config, transporte: httpx.BaseTransport | None = None, reloj=ahora):
        self.config = config
        self.reloj = reloj
        self.ruta = config.ruta_db
        self.aviso_automatico: str | None = None
        self._actualizando = threading.Lock()
        self._actualizando_vivo = threading.Lock()
        self.funciones = config.funciones
        db.inicializar(self.ruta, config.demo)
        if config.demo:
            self.demo = Demo(reloj())
            self._sembrar_demo()
        else:
            self.momios = TheOddsApi(
                config.odds_api_key, config.regiones, transporte,
                handicap=config.handicap, ambos=config.ambos, reloj=reloj,
            )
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
            for deporte, lista in self._resultados_demo().items():
                db.guardar_resultados(con, deporte, lista)
            self._guardar_lesiones_demo(con, a_iso(self.demo.momento))
            db.guardar_meta(con, "ultima_actualizacion", a_iso(self.demo.momento))

    def _resultados_demo(self) -> dict[str, list]:
        porliga: dict[str, list] = {}
        for r in self.demo.resultados:
            porliga.setdefault(r.liga, []).append(r)
        return porliga

    def _guardar_lesiones_demo(self, con, momento: str) -> None:
        for externo, datos in self.demo.lesiones().items():
            con.execute(
                "INSERT OR REPLACE INTO lesiones SELECT id,?,? FROM eventos WHERE externo=?",
                (json.dumps(datos, ensure_ascii=False), momento, externo),
            )

    def actualizar(self) -> dict:
        if not self._actualizando.acquire(blocking=False):
            raise ErrorApp(409, "Ya hay una actualización en curso.")
        try:
            return self._actualizar()
        finally:
            self._actualizando.release()

    def _actualizar(self) -> dict:
        # Primero se descarga todo; la base solo se toca si los momios llegaron completos.
        resultados, avisos, lesiones = {}, [], []
        if self.config.demo:
            descarga = self.demo.instantanea()
            resultados = self._resultados_demo()
        else:
            try:
                descarga = self.momios.obtener(self.deportes)
            except ErrorProveedor as exc:
                raise ErrorApp(502, str(exc)) from None
            resultados, avisos = self._resultados()
            avisos = descarga.avisos + avisos
            if self.funciones["lesiones"]:
                lesiones, fallos = self._lesiones(descarga)
                avisos += fallos
        momento = a_iso(self.reloj())
        with db.conexion(self.ruta, escritura=True) as con:
            eventos, momios = db.guardar_descarga(
                con, descarga, self.deportes, momento, self.config.demo
            )
            for deporte, lista in resultados.items():
                db.guardar_resultados(con, deporte, lista)
            if self.config.demo:
                self._guardar_lesiones_demo(con, momento)
            else:
                self._guardar_lesiones(con, lesiones, momento)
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

    def _lesiones(self, descarga) -> tuple[list, list[str]]:
        """Una consulta por liga y fecha con partido en las próximas 48 h.

        Devuelve [(eventos, bajas)] de las consultas que respondieron y los avisos.
        """
        momento = self.reloj()
        desde, hasta = a_iso(momento), a_iso(momento + timedelta(hours=HORAS_LESIONES))
        consultas: dict[tuple, list] = {}
        for deporte, liga, temporada in self.config.ligas_football:
            for e in descarga.eventos:
                if e.deporte == deporte and desde < e.inicio <= hasta:
                    consultas.setdefault((deporte, liga, temporada, e.inicio[:10]), []).append(e)
        hechas, avisos = [], []
        for (deporte, liga, temporada, fecha), eventos in consultas.items():
            try:
                hechas.append((eventos, self.futbol.lesiones(liga, temporada, fecha)))
            except ErrorProveedor as exc:
                avisos.append(f"No se consultaron las lesiones de {deporte} del {fecha}: {exc}")
        return hechas, avisos

    def _guardar_lesiones(self, con, consultas: list, momento: str) -> None:
        for eventos, bajas in consultas:
            # Una respuesta vacía para toda la fecha suele ser falta de cobertura:
            # se trata como "sin datos", no como "sin bajas".
            modelos = self._modelos(con, eventos[0].deporte)
            formas: dict[str, set[str]] = {}
            resultados = modelos.resultados(eventos[0].deporte)
            for canonico in {n for r in resultados for n in (r.local, r.visita)}:
                formas[canonico] = set(modelos.originales(eventos[0].deporte, canonico))
            db.guardar_equipos(con, eventos[0].deporte, [(x.equipo, x.escudo) for x in bajas])
            for x in bajas:
                formas.setdefault(modelos.canon(x.equipo), set()).add(x.equipo)
            for e in eventos:
                a, b = modelos.canon(e.local), modelos.canon(e.visita)
                datos = None
                if bajas and a != b and all(len(formas.get(x, ())) == 1 for x in (a, b)):
                    datos = {
                        lado: [
                            {"jugador": x.jugador, "motivo": x.motivo, "foto": x.foto}
                            for x in bajas if modelos.canon(x.equipo) == equipo
                        ]
                        for lado, equipo in (("local", a), ("visita", b))
                    }
                evento_id = con.execute(
                    "SELECT id FROM eventos WHERE externo=?", (e.externo,)
                ).fetchone()[0]
                if datos is None:
                    con.execute("DELETE FROM lesiones WHERE evento_id=?", (evento_id,))
                else:
                    con.execute(
                        "INSERT OR REPLACE INTO lesiones VALUES(?,?,?)",
                        (evento_id, json.dumps(datos, ensure_ascii=False), momento),
                    )

    def actualizar_vivo(self) -> dict:
        if not self.funciones["vivo"]:
            raise ErrorApp(404, "Los marcadores en vivo están apagados.")
        if not self._actualizando_vivo.acquire(blocking=False):
            raise ErrorApp(409, "Ya hay una actualización en curso.")
        try:
            momento = self.reloj()
            if self.config.demo:
                return {"vivos": len(self.demo.marcadores(momento))}
            try:
                marcadores, cuota = self.momios.marcadores(self.deportes)
            except ErrorProveedor as exc:
                raise ErrorApp(502, str(exc)) from None
            with db.conexion(self.ruta, escritura=True) as con:
                db.guardar_marcadores(con, marcadores, self.deportes, a_iso(momento), False)
                if cuota is not None:
                    db.guardar_meta(con, "cuota_restante", cuota)
                return {"vivos": len(self._vivos(con, momento))}
        finally:
            self._actualizando_vivo.release()

    def _vivos(self, con, momento) -> dict[int, dict]:
        """{evento_id: marcador} de los partidos en juego con marcador reciente."""
        if not self.funciones["vivo"]:
            return {}
        ahora_iso = a_iso(momento)
        if self.config.demo:
            actuales = {m.externo: m for m in self.demo.marcadores(momento)}
            marcas = ",".join("?" * len(actuales))
            return {
                f["id"]: self._marcador(actuales[f["externo"]].__dict__)
                for f in con.execute(
                    f"SELECT id, externo FROM eventos WHERE externo IN ({marcas}) AND inicio<=?",
                    (*actuales, ahora_iso),
                )
            }
        limite = a_iso(momento - timedelta(minutes=MINUTOS_MARCADOR))
        return {
            f["evento_id"]: self._marcador(f)
            for f in con.execute(
                "SELECT m.* FROM marcadores m JOIN eventos e ON e.id=m.evento_id "
                "WHERE m.finalizado=0 AND m.visto>=? AND e.inicio<=?", (limite, ahora_iso)
            )
        }

    @staticmethod
    def _marcador(f) -> dict:
        return {"local": f["goles_local"], "visita": f["goles_visita"],
                "minuto": f["minuto"], "visto": f["visto"]}

    def _modelos(self, con, deporte: str | None = None) -> Modelos:
        sql, args = "SELECT * FROM resultados", ()
        if deporte:
            sql, args = sql + " WHERE liga=?", (deporte,)
        return Modelos(con.execute(sql + " ORDER BY fecha", args), self.config.alias_equipos)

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
        if mercado in ("h2h", "ambos"):
            if linea is not None:
                invalido(f"El mercado {mercado} no lleva línea.")
        elif mercado == "handicap":
            if type(linea) not in (int, float) or not -1000 <= linea <= 1000:
                invalido("El mercado handicap requiere la línea del local.")
            linea = float(linea) + 0.0
        elif mercado == "totales":
            if type(linea) not in (int, float) or not 0 < linea <= 1000:
                invalido("El mercado totales requiere una línea positiva.")
            linea = float(linea)
        else:
            invalido("Mercado no válido: usa h2h, totales, handicap o ambos.")
        if linea is not None and linea * 4 % 1:
            invalido("La línea debe ir en pasos de 0.25.")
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
            if mercado == "ambos" and not evento["deporte"].startswith("soccer"):
                invalido("«Ambos anotan» solo existe en fútbol.")
            claves = _claves(mercado, self._tiene_empate(con, evento))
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

    def analisis(self, deporte: str | None = None, evento_id: int | None = None,
                 metodos: tuple[str, ...] = METODOS) -> list[tuple]:
        """[(evento, mercados)] con solo precios vigentes, ordenados por inicio.

        Cada evento es la fila más `estado`, `marcador` y `empate`. Los iniciados
        no llevan mercados. Los modelos solo se calculan si `metodos` los pide.
        """
        momento = self.reloj()
        ahora_iso = a_iso(momento)
        limite = a_iso(momento - timedelta(minutes=self.config.minutos_vigencia))
        with db.conexion(self.ruta) as con:
            vivos = self._vivos(con, momento)
            if evento_id is not None:
                sql, args = "SELECT * FROM eventos WHERE id=?", [evento_id]
            else:
                marcas = ",".join("?" * len(vivos))
                sql = f"SELECT * FROM eventos WHERE (inicio>? OR id IN ({marcas}))"
                args = [ahora_iso, *vivos]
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
            modelos = None
            if "poisson" in metodos or "ponderado" in metodos:
                modelos = self._modelos(con)
            con_empate = self._con_empate(con)
            # En demo los equipos son ficticios: nunca llevan imagen.
            escudos = Escudos(
                [] if self.config.demo else con.execute("SELECT * FROM equipos"),
                self.config.alias_equipos, {} if self.config.demo else self.config.escudos,
            )
        salida = []
        for fila in eventos:
            proximo = fila["inicio"] > ahora_iso
            e = {
                **dict(fila),
                "estado": "proximo" if proximo else "vivo",
                "marcador": None if proximo else vivos.get(fila["id"]),
                "empate": fila["deporte"].startswith("soccer") or fila["id"] in con_empate,
                "escudos": escudos.de_partido(fila["deporte"], fila["local"], fila["visita"]),
            }
            vigentes = filas.get(e["id"], []) if proximo else []
            salida.append((e, self._mercados(e, vigentes, e["empate"], modelos)))
        return salida

    @staticmethod
    def _con_empate(con) -> set[int]:
        return {f[0] for f in con.execute(
            "SELECT DISTINCT evento_id FROM vistos WHERE seleccion='empate'"
        )}

    def _mercados(self, evento, filas, empate: bool, modelos: Modelos | None) -> list[dict]:
        grupos: dict[tuple, dict] = {}
        for f in filas:
            grupos.setdefault((f["mercado"], f["linea"]), {}).setdefault(f["casa"], {})[
                f["seleccion"]
            ] = f
        if not grupos:
            return []
        lambdas, pesos = None, None
        # Los modelos siempre dan empate: solo valen en fútbol.
        if modelos and evento["deporte"].startswith("soccer"):
            lambdas, pesos = modelos.calcular(evento["deporte"], evento["local"], evento["visita"])

        mercados = []
        orden = lambda g: (MERCADOS.index(g[0][0]), g[0][1] or 0)
        for (mercado, linea), casas in sorted(grupos.items(), key=orden):
            claves = _claves(mercado, empate)
            nombres = _nombres(evento, mercado, linea)

            p = {metodo: {} for metodo in METODOS}
            sharp = casas.get(self.config.casa_sharp, {})
            if all(c in sharp for c in claves):
                p["sharp"] = dict(zip(claves, quitar_vig([sharp[c]["decimal"] for c in claves])))
            if mercado == "h2h":
                if lambdas:
                    p["poisson"] = poisson(*lambdas)
                if pesos:
                    p["ponderado"] = pesos
            elif lambdas and mercado == "ambos":
                p["poisson"] = poisson_ambos(*lambdas)
            elif lambdas and mercado == "totales" and linea % 1 == 0.5:
                p["poisson"] = poisson_totales(*lambdas, linea)
            elif lambdas and mercado == "handicap" and linea % 1 == 0.5:
                p["poisson"] = poisson_handicap(*lambdas, linea)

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
            con_empate = {f[0] for f in con.execute(
                "SELECT DISTINCT deporte FROM eventos WHERE id IN "
                "(SELECT evento_id FROM vistos WHERE seleccion='empate')"
            )}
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
                {"clave": d, "nombre": NOMBRES.get(d, d.replace("_", " ").title()),
                 "grupo": GRUPOS.get(d.split("_")[0], "otro"),
                 "empate": d.startswith("soccer") or d in con_empate}
                for d in self.deportes
            ],
            "avisos": fijos + avisos,
            "funciones": self.funciones,
        }

    def eventos(self, deporte: str | None = None) -> dict:
        salida = []
        for e, mercados in self.analisis(deporte, metodos=("sharp",)):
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
                **{k: e[k] for k in ("id", "deporte", "liga", "inicio", "local", "visita",
                                     "estado", "marcador", "empate", "escudos")},
                "mercados": len(mercados),
                "casas": len(casas),
                "mejores": mejores,
                "mejor_ev": max(evs, default=None),
            })
        return {"eventos": salida}

    def _buscar(self, evento_id: int, metodos=METODOS) -> tuple:
        analisis = []
        if 0 < evento_id < 2**63:
            analisis = self.analisis(evento_id=evento_id, metodos=metodos)
        if not analisis:
            raise ErrorApp(404, "No existe ese evento.")
        return analisis[0]

    def evento(self, evento_id: int) -> dict:
        e, mercados = self._buscar(evento_id)
        cambios = self._cambios(evento_id)
        for m in mercados:
            for c in m["casas"]:
                for clave, momio in c["momios"].items():
                    momio["cambio"] = cambios.get((c["casa"], m["mercado"], m["linea"], clave))
        return {
            "evento": {k: e[k] for k in ("id", "deporte", "liga", "inicio", "local", "visita",
                                         "estado", "marcador", "empate", "escudos")},
            "mercados": mercados,
        }

    def _cambios(self, evento_id: int) -> dict[tuple, str]:
        """Dirección del último cambio de cada precio, con una sola consulta."""
        ultimo, cambios = {}, {}
        with db.conexion(self.ruta) as con:
            for f in con.execute(
                "SELECT casa, mercado, linea, seleccion, decimal FROM momios "
                "WHERE evento_id=? ORDER BY id", (evento_id,)
            ):
                clave = (f["casa"], f["mercado"], f["linea"], f["seleccion"])
                previo = ultimo.get(clave)
                if previo is not None and f["decimal"] != previo:
                    cambios[clave] = "sube" if f["decimal"] > previo else "baja"
                ultimo[clave] = f["decimal"]
        return cambios

    def estadisticas(self, evento_id: int) -> dict:
        e, mercados = self._buscar(evento_id)
        with db.conexion(self.ruta) as con:
            modelos = self._modelos(con, e["deporte"])
            fila = con.execute(
                "SELECT datos FROM lesiones WHERE evento_id=?", (evento_id,)
            ).fetchone()
        futbol = e["deporte"].startswith("soccer")
        lambdas, pesos = modelos.calcular(e["deporte"], e["local"], e["visita"])
        if not futbol:
            lambdas, pesos = None, None

        h2h_mercado = next((m for m in mercados if m["mercado"] == "h2h"), None)
        opciones = []
        if h2h_mercado:
            sharp = {s["clave"]: s["p_sharp"] for s in h2h_mercado["selecciones"]}
            if all(p is not None for p in sharp.values()):
                opciones.append(("sharp", sharp))
        if lambdas:
            opciones.append(("poisson", poisson(*lambdas)))
        if pesos:
            opciones.append(("ponderado", pesos))
        probabilidades = None
        if opciones:
            fuente, p = opciones[0]
            probabilidades = {"fuente": fuente, "local": p["local"],
                              "empate": p.get("empate"), "visita": p["visita"]}

        lesiones = None
        if fila and self.funciones["lesiones"]:
            lesiones = json.loads(fila["datos"])
            for bajas in lesiones.values():
                for baja in bajas:
                    baja.setdefault("foto", None)  # guardadas antes de tener fotos
        salida = {
            "probabilidades": probabilidades,
            "forma": None,
            "goles": None,
            "h2h": None,
            "marcador_probable": marcador_probable(*lambdas) if lambdas else None,
            "lesiones": lesiones,
        }
        equipos = modelos.cruce(e["deporte"], e["local"], e["visita"])
        if equipos:
            salida.update(self._historia(modelos, e["deporte"], *equipos))
        return salida

    @staticmethod
    def _historia(modelos: Modelos, deporte: str, local: str, visita: str) -> dict:
        """Forma, promedios y enfrentamientos a partir de los resultados guardados."""
        recientes = modelos.resultados(deporte)[::-1]  # vienen del más antiguo al más nuevo
        forma, goles = {}, {}
        for lado, equipo in (("local", local), ("visita", visita)):
            propios = [
                (r.goles_local, r.goles_visita) if r.local == equipo
                else (r.goles_visita, r.goles_local)
                for r in recientes if equipo in (r.local, r.visita)
            ]
            forma[lado] = ["V" if a > b else "D" if a < b else "E" for a, b in propios[:5]]
            goles[lado] = {
                "a_favor": sum(a for a, _ in propios) / len(propios),
                "en_contra": sum(b for _, b in propios) / len(propios),
                "partidos": len(propios),
            }
        directos = [r for r in recientes if {r.local, r.visita} == {local, visita}]
        cuenta = {"local": 0, "empate": 0, "visita": 0}
        for r in directos:
            if r.goles_local == r.goles_visita:
                cuenta["empate"] += 1
            else:
                ganador = r.local if r.goles_local > r.goles_visita else r.visita
                cuenta["local" if ganador == local else "visita"] += 1
        ultimos = [
            {"fecha": r.fecha, "local": min(modelos.originales(deporte, r.local)),
             "visita": min(modelos.originales(deporte, r.visita)),
             "goles_local": r.goles_local, "goles_visita": r.goles_visita}
            for r in directos[:5]
        ]
        return {"forma": forma, "goles": goles,
                "h2h": {"partidos": len(directos), **cuenta, "ultimos": ultimos}}

    def historial(self, evento_id: int, mercado: str, seleccion: str, linea: str | None) -> dict:
        if mercado not in MERCADOS or seleccion not in _claves(mercado, True):
            raise ErrorApp(422, "Mercado o selección no válidos.")
        numero = None
        if mercado in ("totales", "handicap"):
            try:
                numero = float(linea or "") + 0.0
            except ValueError:
                numero = math.nan
            if not math.isfinite(numero):
                raise ErrorApp(422, f"El mercado {mercado} requiere el parámetro linea.")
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
        for e, mercados in self.analisis(metodos=(metodo,)):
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
                            **{k: e[k] for k in ("deporte", "liga", "inicio", "local", "visita",
                                                 "escudos")},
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
                **{k: e[k] for k in ("liga", "inicio", "local", "visita", "escudos")},
                "mercado": m["mercado"],
                "linea": m["linea"],
                **m["arbitraje"],
            }
            for e, mercados in self.analisis(metodos=())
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
