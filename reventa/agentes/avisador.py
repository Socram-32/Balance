"""Agente 3: manda alertas por WhatsApp (CallMeBot o Twilio) y/o Telegram, o consola si no hay nada configurado.
Los números y claves van en variables de entorno / secretos, nunca en el repositorio."""
import json
import os
import requests


def _whatsapp(cfg, msg):
    w = cfg.get("whatsapp", {})
    destinos = json.loads(os.getenv("WHATSAPP_DESTINOS", "[]"))   # [{"telefono":"+52...","apikey":"..."}]
    ok = False
    for d in destinos:
        try:
            if w.get("proveedor", "callmebot") == "twilio":
                sid, tok = os.environ["TWILIO_SID"], os.environ["TWILIO_TOKEN"]
                r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                                  auth=(sid, tok), timeout=20,
                                  data={"From": f"whatsapp:{os.environ['TWILIO_WHATSAPP_FROM']}",
                                        "To": f"whatsapp:{d['telefono']}", "Body": msg})
            else:
                r = requests.get("https://api.callmebot.com/whatsapp.php", timeout=20,
                                 params={"phone": d["telefono"], "text": msg, "apikey": d["apikey"]})
            ok = ok or r.ok
        except Exception:
            pass
    return ok


def _telegram(cfg, msg):
    t = cfg.get("telegram", {})
    token = t.get("token") or os.getenv("TELEGRAM_TOKEN")
    chat = t.get("chat_id") or os.getenv("TELEGRAM_CHAT_ID")
    if token and chat:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": msg}, timeout=15)
        return True
    return False


def texto(cfg, msg):
    canales = cfg.get("canales_aviso", ["whatsapp"])
    enviado = False
    if "whatsapp" in canales:
        enviado = _whatsapp(cfg, msg) or enviado
    if "telegram" in canales:
        enviado = _telegram(cfg, msg) or enviado
    if not enviado:
        print(msg, "\n")


def avisar(cfg, deal, venta, res):
    texto(cfg, f"🔥 {deal['titulo']}\n🏬 {deal['tienda']}  💵 compra ${deal['precio']:.0f}\n"
               f"📈 venta est. ${venta:.0f}  ✅ utilidad ${res.utilidad:.0f} ({res.roi:.0%})\n{deal['url']}")
