# Momios: comparador y detector de valor (EV+)

Python 3.11+, FastAPI, SQLite (sqlite3 estándar), frontend HTML/CSS/JS sin compilación.
Se ejecuta con `python -m app` desde `momios/`, en `127.0.0.1:8000`. Sin claves arranca en **modo demo**.
Código, nombres y textos en español. Todo momio se guarda en **decimal**; el formato americano es solo presentación.

## Fases
1. **MVP (esta entrega):** comparador, conversor, EV+ por línea sharp y por Poisson/ponderado, arbitraje, movimiento de líneas, captura manual de casas locales.
2. **Alertas:** Telegram/correo cuando aparezca un EV+ sobre el umbral; tarea programada en servidor.
3. **Validación:** guardar cada pick y medir CLV (valor contra la línea de cierre) y calibración. Requisito antes de cobrar.
4. **Negocio:** cuentas, plan VIP, enlaces de afiliado. Revisar permisos y publicidad de juego en México.

## Equipo y propiedad de archivos (nadie toca los de otro)
| Agente | Archivos |
|---|---|
| Matemáticas | `app/core/*`, `tests/test_core_*.py` |
| Datos y API | `app/{__main__,config,db,servicio,web}.py`, `app/proveedores/*`, `tests/test_datos_*.py`, `.env.example` |
| Interfaz | `app/static/*` |
| Opus (coordina) | `PLAN.md`, `README.md`, CI, integración y revisión |

## Contrato A: `app/core` (funciones puras, sin E/S)
Entradas inválidas (NaN, infinito, fuera de rango) lanzan `ValueError`. Sin redondeos internos.

`app/core/momios.py`
- `americano_a_decimal(a: float) -> float` (|a| >= 100)
- `decimal_a_americano(d: float) -> int` (d > 1; d >= 2 da positivo; 2.0 -> 100)
- `prob_implicita(d: float) -> float`
- `quitar_vig(decimales: list[float]) -> list[float]` proporcional, mínimo 2 resultados, suma 1
- `vig(decimales: list[float]) -> float` suma de implícitas menos 1 (puede ser negativo)

`app/core/valor.py`
- `valor_esperado(p: float, d: float) -> float` = p*d-1, con 0 <= p <= 1
- `kelly(p: float, d: float, fraccion: float = 0.25) -> float` fracción del bankroll, nunca < 0
- `arbitraje(mejores: list[float]) -> dict | None` si suma de 1/d < 1: `{"ganancia": 1/suma - 1, "repartos": [fracciones que suman 1]}`

`app/core/modelos.py`
- `Resultado` dataclass congelada: `fecha: str` (ISO UTC), `local: str`, `visita: str`, `goles_local: int`, `goles_visita: int`
- `fuerzas(resultados: list[Resultado], local: str, visita: str, min_partidos: int = 5) -> tuple[float, float] | None`
  goles esperados (lambda local, lambda visita): ataque del local en casa / media de la liga x defensa del visitante fuera / media x media de goles locales, y simétrico. Con contracción hacia la media de la liga (4 partidos ficticios) para muestras chicas. None si un equipo tiene menos de `min_partidos` totales.
- `poisson(lam_local: float, lam_visita: float, max_goles: int = 15) -> dict` `{"local","empate","visita"}` renormalizado a 1
- `poisson_totales(lam_local, lam_visita, linea: float) -> dict` `{"mas","menos"}`, solo líneas terminadas en .5; otra lanza ValueError
- `ponderado(resultados, local, visita) -> dict | None` `{"local","empate","visita"}`:
  50% forma (últimos 5 de cada uno: victorias del local promediadas con derrotas del visitante, etc.), 25% H2H (últimos 5), 25% localía (local en casa y visitante fuera). Suavizado de Laplace (+1 por resultado) en cada componente. Sin H2H su peso se reparte proporcionalmente. None si algún equipo tiene < 5 partidos.

## Contrato B: datos
Mercados: `h2h` (selecciones `local`,`empate`,`visita`; el empate solo si el deporte lo tiene) y `totales` (`mas`,`menos` con `linea`).

Tablas: `eventos(id, deporte, liga, inicio, local, visita, demo)`, `momios(id, evento_id, casa, mercado, linea, seleccion, decimal, capturado, manual)` como historial (se inserta solo cuando cambia el precio), `vistos(...)` o equivalente con la última vez que se vio cada precio, `resultados(liga, fecha, local, visita, goles_local, goles_visita)`.
Fechas siempre ISO-8601 UTC con `Z`.

Proveedores, tras una interfaz común:
- `the_odds_api.py`: `GET https://api.the-odds-api.com/v4/sports/{deporte}/odds` con `apiKey, regions, markets=h2h,totals, oddsFormat=decimal`. Leer `x-requests-remaining`. Mapear por nombre de equipo / `Draw` / `Over` / `Under`.
- `api_football.py`: `GET https://v3.football.api-sports.io/fixtures?league&season&status=FT`, cabecera `x-apisports-key`. Revisar `errors` del cuerpo aunque HTTP sea 200.
- `demo.py`: datos deterministas relativos a la hora actual: 8+ partidos ficticios con equipos inventados (Liga MX-like y un deporte sin empate), 6+ casas incluida `pinnacle`, historial de líneas de 48 h, resultados pasados; al menos 2 EV+, un arbitraje y varios partidos sin valor.

Config por entorno o `.env` (lector propio): `ODDS_API_KEY, API_FOOTBALL_KEY, DEPORTES=soccer_mexico_ligamx, REGIONES=us,eu, CASA_SHARP=pinnacle, EV_MINIMO=0.02, MINUTOS_VIGENCIA=180, MINUTOS_ACTUALIZAR=0, LIGAS_FOOTBALL=soccer_mexico_ligamx:262:2026, ALIAS_EQUIPOS` (ruta a JSON), `AFILIADOS` (JSON casa->url https), `DB_PATH, PUERTO`. `MINUTOS_ACTUALIZAR=0` = solo manual, porque cada consulta gasta cuota.

### Reglas que no se negocian
1. El vig se quita con **todas** las selecciones de **la misma casa, mercado y línea**, de precios vigentes. Conjunto incompleto = no hay P_real.
2. Se ignoran momios no vistos en `MINUTOS_VIGENCIA` y eventos ya iniciados. La gráfica sí conserva el historial.
3. Si la casa deja de publicar un mercado, su último precio no sigue figurando como vigente en la siguiente consulta.
4. La casa sharp no compite como value bet contra sí misma.
5. Equipos de API-Football se cruzan por nombre normalizado (sin acentos, FC, CF, Club) o alias explícito. Sin cruce exacto no hay modelo: nunca adivinar.
6. EV por sharp y por modelo se muestran por separado, nunca se promedian. El modelo es orientativo.
7. Las claves jamás salen en respuestas, logs ni mensajes de error (la de The Odds API va en la URL: limpiar excepciones de httpx).
8. Demo y datos reales no se mezclan: bases separadas (`demo.db`, `momios.db`).

## Contrato C: API HTTP (JSON)
Errores: `{"detail": "mensaje en español"}`. Probabilidades y EV como fracción (0.10 = 10%).

- `GET /` y `/static/*`
- `GET /api/estado` -> `{demo, casa_sharp, ev_minimo, ultima_actualizacion|null, cuota_restante|null, minutos_vigencia, casas:[{clave,nombre,url|null}], deportes:[{clave,nombre}], avisos:[str]}`
- `GET /api/eventos?deporte=` -> `{eventos:[{id,deporte,liga,inicio,local,visita,casas:int,mejores:{local,empate|null,visita}, mejor_ev|null}]}`; cada mejor = `{decimal,casa}` o null; orden por inicio; `mejor_ev` = máximo EV sharp
- `GET /api/eventos/{id}` -> `{evento:{id,deporte,liga,inicio,local,visita}, mercados:[{mercado,linea|null,selecciones:[{clave,nombre,p_sharp|null,p_poisson|null,p_ponderado|null}],casas:[{casa,manual,visto,vig|null,momios:{clave:{decimal,ev_sharp|null,ev_poisson|null,ev_ponderado|null}}}],arbitraje|null}]}`; arbitraje = `{ganancia,piernas:[{seleccion,casa,decimal,reparto}]}`
- `GET /api/eventos/{id}/historial?mercado=h2h&seleccion=local&linea=` -> `{series:[{casa,puntos:[{t,decimal}]}]}`
- `GET /api/valor?metodo=sharp|poisson|ponderado&ev_min=` -> `{apuestas:[{evento_id,deporte,liga,inicio,local,visita,mercado,linea,seleccion,seleccion_nombre,casa,manual,decimal,p_implicita,p_real,ev,kelly,visto}]}` por EV descendente; `ev_min` default la config; solo EV > 0
- `GET /api/arbitrajes` -> `{arbitrajes:[{evento_id,liga,inicio,local,visita,mercado,linea,ganancia,piernas}]}`
- `POST /api/actualizar` -> `{eventos,momios,cuota_restante|null}`; 409 si ya hay una en curso; 502 si falla el proveedor
- `POST /api/momios` cuerpo `{evento_id,casa,mercado,linea|null,momios:{clave:decimal}}` -> `{guardados:int}`; valida evento no iniciado, claves, 1 < decimal <= 1000, casa 1-40 caracteres y que no sea una casa del proveedor. Sirve para Caliente/Codere.

Solo escucha en 127.0.0.1. Los POST exigen `Content-Type: application/json` y rechazan un `Origin` ajeno; validar cabecera `Host` local.

## Casas locales (Caliente, Codere)
Captura manual en el MVP. El scraping queda fuera hasta revisar sus términos; lo preferible es un feed de afiliado.

## Listo cuando
Pruebas en verde sin red, app abierta en navegador en escritorio y móvil, y los ejemplos numéricos de la guía cubiertos por pruebas.
