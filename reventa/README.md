# Reventa Tijuana

App que busca liquidaciones en Walmart, Bodega Aurrera, Sam's y Costco, las compara con Mercado Libre y Amazon,
calcula la utilidad (comisión + IVA, cargo fijo, envío) y avisa por WhatsApp. Panel en http://localhost:8000

```
pip install -r requirements.txt && playwright install chromium
python -m app.diagnostico     # 1) verifica que cada tienda se lee (ajusta URLs en config.yaml)
python -m app                 # 2) arranca panel + búsqueda continua cada 20 min
```
Alertas: ver PLAN.md (secreto WHATSAPP_DESTINOS). Fotos desde la tienda: bot de Telegram (`python main.py`).
