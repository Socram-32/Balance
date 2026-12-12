"""Agente 3: manda alertas a Telegram (o consola si no hay token)."""
import os
import requests


def texto(cfg, msg):
    t = cfg["telegram"]
    token = t.get("token") or os.getenv("TELEGRAM_TOKEN")
    chat = t.get("chat_id") or os.getenv("TELEGRAM_CHAT_ID")
    if token and chat:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": msg}, timeout=15)
    else:
        print(msg)


def avisar(cfg, deal, venta, res):
    msg = (f"🔥 {deal['titulo']}\n🏬 {deal['tienda']}  💵 compra ${deal['precio']:.0f}\n"
           f"📈 venta est. ${venta:.0f}  ✅ utilidad ${res.utilidad:.0f} ({res.roi:.0%})\n{deal['url']}")
    t = cfg["telegram"]
    token = t.get("token") or os.getenv("TELEGRAM_TOKEN")
    chat = t.get("chat_id") or os.getenv("TELEGRAM_CHAT_ID")
    if token and chat:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": msg}, timeout=15)
    else:
        print(msg, "\n")
