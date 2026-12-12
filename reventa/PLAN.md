# Plan de ejecución autónoma — Proyecto Santiago (reventa Tijuana)

## Objetivo
Recibir por WhatsApp (Marcos y Daniela) alertas de liquidaciones de Walmart, Sam's, Costco y Bodega Aurrera en Tijuana
que se puedan revender en Mercado Libre/Amazon con **utilidad neta ≥ $150 y ROI ≥ 30%** (comisiones, IVA y envío incluidos),
y llegar a **~$15,000 invertidos en 1 mes** (3 tandas de $5,000, reinvirtiendo lo recuperado), sin capturar nada a mano.

## Criterios de éxito (cómo sabe el agente que terminó)
1. El flujo de GitHub Actions corre cada 5 min sin errores durante 24 h seguidas.
2. Una foto/texto enviado al bot llega como alerta o rechazo por WhatsApp/Telegram en < 10 min.
3. Al menos 1 alerta real de oferta con utilidad calculada llega a ambos teléfonos.
4. Primera tanda de $5,000 comprada, publicada y registrada en `reporte.html`.
5. Semana 4: reporte de ROI real vs. estimado y ajuste de comisiones.

## Fases
| # | Fase | Quién | Entregable / verificación |
|---|------|-------|---------------------------|
| 0 | Código base: agentes, calculadora, Actions, WhatsApp | Claude (hecho) | `pytest` en verde |
| 1 | Merge a `main` (pull request) | Marcos aprueba | Actions visible en la pestaña Actions |
| 2 | Secretos en GitHub (abajo) | Marcos | Corrida manual "Run workflow" exitosa |
| 3 | Registrar teléfonos en CallMeBot (cada persona, 1 vez) | Marcos y Daniela | Mensaje de prueba llega a ambos |
| 4 | Verificar fuentes: ¿GitHub puede leer el RSS y la API de ML? | Claude | Log de Actions; si bloquean → fuente se desactiva y queda foto/Telegram |
| 5 | Semana 1: comprar con la regla ROI/utilidad, publicar | Marcos | Piezas en `reporte.html` |
| 6 | Semanas 2–4: reinvertir; ajustar comisiones y umbrales | Claude + Marcos | Reporte semanal |
| 7 | Mover a servidor propio (habilita fotos por WhatsApp) | Marcos | Mismo código, `python main.py` en loop |

## Secretos (GitHub → Settings → Secrets → Actions)
- `WHATSAPP_DESTINOS`: `[{"telefono":"+52XXXXXXXXXX","apikey":"..."},{"telefono":"+52YYYYYYYYYY","apikey":"..."}]`
  (CallMeBot: cada persona manda "I allow callmebot to send me messages" al número de CallMeBot y recibe su apikey).
  Alternativa: `TWILIO_SID`, `TWILIO_TOKEN`, `TWILIO_WHATSAPP_FROM` y `proveedor: twilio` en `config.yaml`.
- `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`, `ANTHROPIC_API_KEY`: para enviar fotos/texto desde la tienda.
- `ML_TOKEN` (opcional).

## Reglas para el agente autónomo
- Nunca guardar teléfonos, claves ni tokens en el repositorio.
- No gastar dinero ni publicar en marketplaces: solo recomendar.
- Si una fuente falla 3 veces seguidas, avisar y desactivarla.
- Cambios en `main` solo por pull request.
- Límites: ≤ $800 por pieza y ≤ 25% del capital de la tanda en un producto.

## Limitaciones conocidas
- Recibir fotos por WhatsApp exige un servidor (webhook): hasta la fase 7 las fotos se mandan por Telegram y las alertas salen por WhatsApp.
- Las tiendas pueden bloquear a GitHub; las comisiones son estimadas.
