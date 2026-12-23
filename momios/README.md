# Momios

Comparador de momios y detector de apuestas de valor (EV+). Plan y reglas en [PLAN.md](PLAN.md).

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
3. Reinicia y pulsa **Actualizar**. Cada consulta gasta cuota de tu plan.

Caliente y Codere se capturan a mano en la pantalla de cada partido.

## Cómo leer el EV

- **Línea sharp:** compara contra Pinnacle sin comisión. Es la referencia principal.
- **Poisson y Ponderado:** orientativos y sin validar; suelen exagerar el valor. No apuestes solo por ellos.

## Pruebas

`python -m pytest tests -q`

Solo mayores de 18. El EV positivo no garantiza ganancias.
