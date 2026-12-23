# OddsPulse (nombre provisional)

Comparador de momios y detector de apuestas de valor (EV+). Plan y reglas en [PLAN.md](PLAN.md); diseño en [PLAN_DISENO.md](PLAN_DISENO.md).

## Usar

```bash
cd momios
pip install -r requirements.txt
python -m app
```

Abre http://127.0.0.1:8000. Sin configurar nada verás **datos de demostración**.

## Datos reales

1. Saca una clave en [The Odds API](https://the-odds-api.com) y, opcional, en [API-Football](https://www.api-football.com) (para los modelos).
2. `cp .env.example .env` y pon las claves.
3. Reinicia y pulsa **Actualizar** en Mi Perfil. Cada consulta gasta cuota: con la configuración inicial, 4 créditos (2 regiones x 2 mercados) de los 500 mensuales del plan gratis.

Caliente y Codere se capturan a mano en la pantalla de cada partido.

### Extras (gastan cuota adicional)

En `.env`, pon `1` para activar. En la demo están todos encendidos.

| Variable | Qué agrega | Costo |
|---|---|---|
| `HANDICAP` | Mercado de hándicap | Un crédito más por región |
| `AMBOS` | Ambos anotan | Una consulta por partido de fútbol en 48 h |
| `EN_VIVO` | Marcadores en vivo, sin minuto | Una consulta por deporte cada vez que se actualiza |
| `LESIONES` | Bajas (API-Football) | Una consulta por liga y fecha en 48 h |

Los escudos originales de Liga MX ya vienen incluidos (se cargan de API-Football, sin clave); los de otras ligas de fútbol llegan con `API_FOOTBALL_KEY`; las fotos de jugadores, con `LESIONES=1`. Para otros deportes, pon en `ESCUDOS` la ruta a un JSON `{"equipo": "https://..."}`. Los derechos de esas imágenes son de sus titulares: consigue permisos antes de lanzar al público.

El botón **Apostar** aparece solo en las casas con enlace en `AFILIADOS`.

## Alertas por Telegram

1. En Telegram habla con **@BotFather**, envía `/newbot` y copia el token.
2. Escribe cualquier mensaje a tu bot nuevo. Después habla con **@userinfobot** para ver tu número de chat.
3. Pon `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID` en `.env`, reinicia y pulsa **Enviar prueba** en Mi Perfil.

Las alertas salen después de cada actualización de momios, mientras la app esté encendida.

## Saber si funciona (Rendimiento)

La app guarda cada apuesta de valor la primera vez que aparece, y no la borra aunque salga mal.

| Variable | Para qué | Costo |
|---|---|---|
| `MINUTOS_ACTUALIZAR=360` | Buscar valor cada 6 horas | Una consulta completa cada vez |
| `CIERRE_AUTO=1` | Guardar el precio justo antes del partido | Una consulta completa por horario de inicio |
| `RESULTADOS_AUTO=1` | Traer marcadores finales | 2 créditos por deporte, máximo cada 6 h |

**CLV** compara tu momio con el precio justo al cierre: es la señal más rápida de que un método sirve. No cuentan las apuestas detectadas a menos de 30 minutos del cierre. Con menos de 50 partidos no saques conclusiones.

## Cómo leer el EV

- **Línea sharp:** compara contra Pinnacle sin comisión. Es la referencia principal.
- **Poisson y Ponderado:** orientativos y sin validar; suelen exagerar el valor. No apuestes solo por ellos.

## Pruebas

`python -m pytest tests -q`

Solo mayores de 18. El EV positivo no garantiza ganancias.
