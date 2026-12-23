# Fases 2 y 3: alertas y validación

Amplía PLAN.md y PLAN_DISENO.md; todas sus reglas siguen vigentes.

## Alertas por Telegram
- `.env`: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`, `ALERTA_EV_MIN=0.03`. Sin ambos datos, apagadas.
- Se evalúan tras cada actualización de momios exitosa (manual o automática), fuera de la transacción. Solo método sharp y solo con datos reales: la demo nunca envía alertas de apuestas.
- No se repite una alerta (evento, mercado, línea, selección, casa) salvo que el EV suba 2 puntos o más sobre lo último avisado. Se marca como enviada solo si Telegram confirmó. Un mensaje por actualización, máximo 10 apuestas de mayor EV y "y N más"; lo no listado no se marca.
- Texto plano (sin parse_mode): partido, hora en `ZONA_HORARIA` (por defecto `America/Mexico_City`), selección, casa @ momio americano y decimal, EV, precio justo. Cierra con "Confirma el momio antes de apostar. +18".
- El token va en la URL: jamás en logs ni errores. Un fallo de Telegram deja aviso en `/api/estado`, no rompe la actualización y se reintenta en la siguiente.
- `POST /api/alertas/prueba` -> `{enviado:true}`; 404 si no está configurado, 502 si falla, 429 si se repite antes de 30 s. También sirve en demo (el texto solo dice que es una prueba).
- `/api/estado` agrega `alertas: {telegram: bool, ev_min, ultima: iso|null}`.

## Actualización cerca del inicio
- `CIERRE_AUTO=0`. Con 1, el hilo automático revisa cada minuto y actualiza una vez cuando haya partidos que empiezan en 10 min o menos y la última actualización tenga más de 10 min. Convive con `MINUTOS_ACTUALIZAR`; nunca hay dos a la vez. Un fallo espera al menos 5 min antes de reintentar. Gasta cuota: documentarlo.

## Registro y validación
- Tabla `picks`: única por (método, evento, mercado, línea, selección, casa). Se registra la PRIMERA vez que aparece con EV >= `EV_MINIMO`, para los tres métodos por separado, tras cada actualización y tras captura manual: momio, p estimada, EV, momento. Nunca se reescribe ni se borra lo registrado, aunque el valor desaparezca (evita sesgo).
- **Cierre:** en cada actualización previa al inicio, si la casa sharp tiene el mercado y línea completos y vigentes, se guarda `p_cierre` (sin vig) y `t_cierre` en los picks abiertos. Es fiable solo si `t_cierre` está a 60 min o menos del inicio (si el partido se reprograma, manda el inicio nuevo).
- **CLV** = momio tomado x p_cierre - 1. Solo con cierre fiable y si el pick se registró al menos 30 min antes de `t_cierre`; si no, CLV = EV por definición y sesgaría el veredicto.
- **Liquidación** (función pura `app/core/liquidar.py`): `liquidar(mercado, linea, seleccion, goles_local, goles_visita) -> float` = fracción ganada: 1 gana, 0.5 media ganada, 0 devolución, -0.5 media perdida, -1 pierde. Soporta .25/.75. Ganancia por unidad: f*(d-1) si f>0, f si f<=0. h2h con empate en deporte sin empate = 0.
- Marcador final: en fútbol, API-Football (FT, cruce de equipos de los modelos y fecha de inicio a 12 h o menos); si no hay, y para los demás deportes, `/scores` de The Odds API con `completed`. `RESULTADOS_AUTO=0`; con 1, la consulta de marcadores usa `daysFrom=3` (cuesta 2 créditos por deporte) y corre como máximo una vez cada 6 h dentro de una actualización y solo si hay picks sin liquidar de partidos iniciados hace más de 3 h. Sin marcador, el pick queda pendiente; nunca se supone.
- Los picks de un partido no son independientes: todos los conteos se dan también por partidos distintos.

`GET /api/rendimiento?metodo=sharp|poisson|ponderado` ->
```
{metodo, demo, resumen:{picks, partidos, con_cierre, clv_promedio|null, clv_positivos|null (fracción),
  liquidados, partidos_liquidados, pendientes, ganados, perdidos, devueltos, unidades|null, roi|null, ev_promedio|null},
 veredicto:{nivel:"insuficiente"|"favorable"|"neutral"|"desfavorable", texto},
 calibracion:[{desde,hasta,n,p_media,acierto}],
 picks:[{evento_id,liga,inicio,local,visita,escudos,mercado,linea,seleccion,seleccion_nombre,casa,decimal,p,ev,registrado,clv|null,resultado:"ganado"|"medio_ganado"|"devuelto"|"medio_perdido"|"perdido"|null,ganancia|null}]}
```
- `picks`: 200 más recientes. `ganados` y `perdidos` incluyen los medios. `roi` = unidades / liquidados. `ev_promedio` sobre los liquidados, para compararlo con `roi`.
- Calibración: cinco tramos de 20 puntos, sin devoluciones ni medios; solo tramos con n > 0.
- Veredicto: basado en CLV por partido (promedio por partido, luego intervalo de 95% entre partidos). Menos de 50 partidos con cierre = "insuficiente". Todo el intervalo > 0 favorable; todo < 0 desfavorable; si no, neutral. El texto nunca promete ganancias.
- Demo: historial ficticio determinista (unos 70 partidos pasados, resultados mixtos realistas, los tres métodos; Ponderado con CLV negativo) que pasa por el mismo cálculo; no aparece en Partidos.

## Interfaz
- Pantalla `#/rendimiento`, enlazada desde Value Bets y Mi Perfil (sin sexta pestaña). Selector de método; veredicto en palabras simples; cifras: CLV promedio, ROI, unidades, EV esperado, muestra; explicación de una línea de CLV ("si tu momio fue mejor que el precio justo al cierre"); calibración (estimado contra real, con n); lista de apuestas con resultado y CLV; estados vacíos que digan qué activar (`CIERRE_AUTO`, `RESULTADOS_AUTO`).
- Mi Perfil: bloque Telegram con estado, umbral, botón "Enviar prueba" y pasos cortos para activarlo en `.env`. No pide el token en la pantalla. Corregir el texto que hoy dice que solo hay alertas dentro de la app.
- Aviso en Value Bets con Poisson/Ponderado: enlace a su rendimiento.

## Archivos
Datos: `app/**/*.py`, `tests/**`, `.env.example`. Interfaz: `app/static/**`. README y planes: Opus.
