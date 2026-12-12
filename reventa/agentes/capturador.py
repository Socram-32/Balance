"""Agente 4: lee lo que mandes por Telegram (foto de etiqueta o texto) y lo convierte en oferta.
Respaldo cuando las tiendas bloquean el scraping: tú solo tomas la foto desde la tienda."""
import base64
import json
import os
import re
import requests

MODELO = "claude-haiku-5-5"
PROMPT = ('Extrae de esta liquidación de tienda un JSON con: titulo (producto, marca y modelo), '
          'tienda, precio (número MXN, el precio de liquidación). Responde SOLO el JSON. '
          'Si no hay precio claro responde {"error":"sin precio"}.')


def _tg(token, metodo, **kw):
    return requests.post(f"https://api.telegram.org/bot{token}/{metodo}", timeout=30, **kw)


def _claude(contenido):
    r = requests.post(
        "https://api.anthropic.com/v1/messages", timeout=60,
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
        json={"model": MODELO, "max_tokens": 300,
              "messages": [{"role": "user", "content": contenido + [{"type": "text", "text": PROMPT}]}]})
    r.raise_for_status()
    txt = r.json()["content"][0]["text"]
    return json.loads(re.search(r"\{.*\}", txt, re.S).group(0))


def interpretar(msg, token):
    if msg.get("photo"):
        fid = msg["photo"][-1]["file_id"]
        ruta = _tg(token, "getFile", data={"file_id": fid}).json()["result"]["file_path"]
        img = requests.get(f"https://api.telegram.org/file/bot{token}/{ruta}", timeout=30).content
        cont = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                              "data": base64.b64encode(img).decode()}}]
        if msg.get("caption"):
            cont.append({"type": "text", "text": f"Nota del usuario: {msg['caption']}"})
    elif msg.get("text"):
        cont = [{"type": "text", "text": msg["text"]}]
    else:
        return None
    d = _claude(cont)
    if d.get("error") or not d.get("precio"):
        return None
    return {"titulo": d["titulo"], "tienda": d.get("tienda") or "Tienda", "precio": float(d["precio"]),
            "url": "", "venta_manual": None}


def leer(fuente, cfg, db):
    token = cfg["telegram"].get("token") or os.getenv("TELEGRAM_TOKEN")
    chat = str(cfg["telegram"].get("chat_id") or os.getenv("TELEGRAM_CHAT_ID") or "")
    if not token or not os.getenv("ANTHROPIC_API_KEY"):
        return
    db.execute("create table if not exists meta (k text primary key, v text)")
    row = db.execute("select v from meta where k='offset'").fetchone()
    off = int(row[0]) if row else 0
    for u in _tg(token, "getUpdates", data={"offset": off + 1, "timeout": 0}).json().get("result", []):
        off = u["update_id"]
        db.execute("insert or replace into meta values ('offset', ?)", (str(off),))
        db.commit()
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) != chat:   # solo tú
            continue
        try:
            deal = interpretar(m, token)
        except Exception:
            deal = None
        if not deal:
            _tg(token, "sendMessage", data={"chat_id": chat, "text": "No pude leer precio. Manda foto clara o texto: 'producto, tienda, precio'."})
            continue
        _tg(token, "sendMessage", data={"chat_id": chat, "text": f"📥 Capturado: {deal['titulo']} ${deal['precio']:.0f} ({deal['tienda']}). Evaluando…"})
        yield deal
