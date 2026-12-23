# Rediseño OddsPulse

Referencia: maqueta de 4 pantallas del usuario (oscura, azul marino y verde, tarjetas, píldoras, barra inferior).
"OddsPulse" es nombre provisional: revisar la marca antes de lanzar. PLAN.md sigue vigente; esto lo amplía.

## Reglas
1. **Escudos y fotos originales** (decisión del usuario): se muestra la imagen oficial tal como la entrega API-Football, sin recortarla, recolorearla ni recrearla. Todo jugador mencionado lleva su foto. Si no hay imagen o falla la carga: escudo propio con iniciales, o silueta neutra; nunca la imagen de otro equipo o jugador, ni una generada. Equipos y jugadores ficticios de la demo usan siempre el respaldo. Iconos SVG propios, sin emojis. Los derechos de marca e imagen son de sus titulares: conseguir permisos antes de lanzar comercialmente.
2. Nada de "confianza 95%". El marcador más probable va con su probabilidad real y la etiqueta "orientativo".
3. "Apostar" solo aparece si la casa tiene `url` https configurada; abre pestaña nueva con `rel="noopener noreferrer sponsored"`. Si no, solo "Comparar".
4. En vivo: marcador y minuto, nunca EV ni "mejor momio" (los precios son previos al partido).
5. Nunca inventar: dato ausente = se dice que falta, no se rellena.
6. El formato de momio activo se aplica en TODAS las cifras (la maqueta mezcla formatos; es un error suyo). Textos en español correcto.
7. Accesibilidad: contraste AA, objetivos de 44 px, foco visible, aria-current/aria-pressed, `prefers-reduced-motion`. EV y V/E/D no dependen solo del color.
8. Todo dato externo por textContent. Salvo las imágenes de la regla 1, sin CDN, sin fuentes externas, sin compilación.

## Sistema visual
Solo tema oscuro. Fondo `#0f1826`, tarjeta `#1a2536`, tarjeta alta `#223047`, línea `#2d3b50`, texto `#f1f5f9`, tenue `#9fb0c5`, verde `#2ee67c` (texto encima `#04240f`), verde fondo `#12352a`, rojo en vivo `#f0444b`, ámbar `#f5b83d`, azul de serie `#4c93f5`. Ajustar si falla contraste.
Fuente del sistema, cifras tabulares, títulos de sección en 16-17 px seminegrita. Radio 10 en tarjetas, 8 en celdas, píldora en filtros. Bordes de 1 px, sin sombras ni brillos. El verde se reserva para activo, valor y acción.
Móvil: barra inferior fija de 5 pestañas con `safe-area-inset`. Desde 900 px: navegación lateral izquierda y contenido en 2 columnas donde ayude. Sin marcos de teléfono.

## Pantallas (hash)
- `#/partidos`: marca, campana (contador de EV+ nuevos sobre el umbral; lleva a Value Bets), buscador por equipo o liga; píldoras de deporte; **En vivo** (carrusel, solo si hay); **Destacados** (hasta 6 próximos con mayor EV sharp, luego los más cercanos); **Ligas** (píldoras que filtran); **Próximos**.
- **Próximos**, como en las casas de apuestas: píldoras Todos / Hoy / Mañana / fechas siguientes con partidos (día local del navegador); agrupado por día y dentro por liga (encabezado plegable con cantidad); cada fila: hora, los dos equipos apilados con escudo, botones 1 / X / 2 con el mejor momio y su casa (sin X si el deporte no empata), marca EV+, y "+N mercados". Cuenta regresiva "En 45 min" si falta menos de 1 h. Tocar la fila o un momio abre el comparador. Muestra 20 y "Ver más".
- `#/comparador` lista para elegir partido; `#/comparador/{id}`: encabezado con escudos, liga, fecha; aviso EV+ ("DraftKings paga +221; precio justo +195"); píldoras de mercado; tabla de casas con mejor precio marcado, flecha de último cambio y EV; prob. justa; arbitraje; formulario Caliente/Codere; enlace a estadísticas.
- `#/valor`: filtros liga, deporte, EV mínimo y método; tarjetas con EV, mercado, casa @ momio, prob. estimada vs implícita, monto Kelly, Comparar y Apostar.
- `#/estadisticas` elegir partido; `#/estadisticas/{id}`: medidor semicircular de probabilidad (fuente rotulada), forma V/E/D, goles promedio, H2H, lesiones, movimiento de línea, marcador más probable.
- `#/perfil`: formato, bankroll, umbral y método de alertas, y acceso a `#/arbitraje` y `#/conversor`; estado de datos, cuota y botón Actualizar; +18 y juego responsable. Todo en localStorage; sin cuenta.
- Se conserva toda la función actual (conversor, arbitraje con reparto, tabla de cambios, captura manual, avisos, banda demo compacta, estados de carga/vacío/error). `#/partido/{id}` redirige a `#/comparador/{id}`.

## API: ampliaciones (compatibles con el Contrato C)
- `/api/estado`: cada deporte agrega `grupo` (`futbol|americano|baloncesto|beisbol|tenis|otro`, por prefijo de clave) y `empate: bool`; agrega `funciones: {vivo, lesiones, ambos, handicap}` booleanos.
- `/api/eventos`: además de los próximos, incluye los en vivo; cada evento agrega `estado: "proximo"|"vivo"`, `marcador: {local,visita,minuto|null,visto}|null`, `mercados: int` (mercado+línea vigentes), `empate: bool`. En vivo: `mejores` nulos, `mejor_ev` null, `casas` 0. Un partido iniciado sin marcador o con marcador de más de 15 min no aparece.
- `/api/eventos/{id}`: `evento` agrega `estado, marcador, empate`; mercados nuevos `ambos` (`si`,`no`, sin línea) y `handicap` (`local`,`visita`; `linea` = la del local; la visita juega con la línea contraria y su `nombre` lo dice: "Toluca +1.5"). Cada momio agrega `cambio: "sube"|"baja"|null` contra el precio anterior.
- `/api/eventos/{id}/estadisticas` -> `{probabilidades:{fuente:"sharp"|"poisson"|"ponderado",local,empate|null,visita}|null, forma:{local:["V"|"E"|"D"...5, más reciente primero],visita:[...]}|null, goles:{local:{a_favor,en_contra,partidos},visita:{...}}|null, h2h:{partidos:int,local:int,empate:int,visita:int,ultimos:[{fecha,local,visita,goles_local,goles_visita}]}|null, marcador_probable:{local,visita,p}|null, lesiones:{local:[{jugador,motivo}],visita:[...]}|null}`. `lesiones` null = sin datos; listas vacías = consultado y sin bajas. Fuente por orden sharp, poisson, ponderado. Cruce de equipos con las mismas reglas que los modelos.
- `/api/valor`, `/api/arbitrajes`, historial y captura manual admiten los mercados nuevos.

Imágenes: `/api/eventos` (cada evento) y `evento` en `/api/eventos/{id}` agregan `escudos: {local: url|null, visita: url|null}`; `/api/valor` y `/api/arbitrajes` también, por fila. Cada lesión agrega `foto: url|null`. Origen: `teams.*.logo` de `/fixtures`, `team.logo` y `player.photo` de `/injuries`. Solo https y host `media.api-sports.io` o `media-N.api-sports.io`; lo demás es null. El cruce de equipo es el mismo de los modelos: si es ambiguo, null. `ESCUDOS` (ruta a JSON nombre de equipo -> url https) cubre otros deportes y tiene prioridad.

Fuentes reales:
- Hándicap: mercado `spreads` en `/odds`. Se activa con `HANDICAP=1` (+1 crédito por región).
- Ambos anotan: `btts` solo existe en `/v4/sports/{deporte}/events/{id}/odds`, una consulta por partido. `AMBOS=1`, solo fútbol y partidos de las próximas 48 h. Si falla uno, aviso y sigue.
- En vivo: `/v4/sports/{deporte}/scores` de The Odds API (mismos ids; `scores` puede ser null, `completed`; no da minuto). `EN_VIVO=1`; endpoint propio `POST /api/vivo` -> `{vivos:int}`, separado de `/api/actualizar`, para refrescar sin gastar toda la cuota. 409/502 igual; 404 si está apagado.
- Lesiones: `GET /injuries?league&season&date` de API-Football. `LESIONES=1`, una consulta por fecha con partido en las próximas 48 h.
- Todo apagado por defecto en datos reales; en demo todo activo.
- Los extras que fallan dejan aviso y no tiran los momios.

Demo: ampliar a 4 deportes con equipos inventados (fútbol con 2 ligas demo, baloncesto, americano, béisbol), 24+ próximos repartidos en 6 días incluidos hoy y mañana, 3 en vivo con marcador, y pocos EV+ (4-7), 1-2 arbitrajes. Pocas lesiones, todas con jugadores inventados.

## Archivos y equipo
| Agente (Sonnet) | Archivos |
|---|---|
| Datos | `app/**/*.py`, `tests/**`, `.env.example` |
| Base + Partidos + Comparador | `static/index.html`, `static/app.js` (rutas), `static/js/{base,componentes,grafica}.js`, `static/estilos.css`, `static/js/pantallas/{partidos,comparador}.js`, `static/css/{partidos,comparador}.css` |
| Valor + Estadísticas + Perfil | `static/js/pantallas/{valor,estadisticas,perfil,arbitraje,conversor}.js`, `static/css/{valor,estadisticas,perfil}.css` |
| Calidad | solo informa; no edita |

Módulos ES nativos. Cada pantalla exporta `async function pantalla(ctx)` con `ctx = {raiz, id, vigente(): bool, alRedibujar(fn)}`; `alRedibujar` registra el repintado al cambiar de formato, sin pedir datos.
