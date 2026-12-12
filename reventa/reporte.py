"""Genera reporte.html desde hallazgos.csv (abre el HTML en tu navegador)."""
import csv
import json

rows = []
for r in csv.DictReader(open("hallazgos.csv", encoding="utf-8")):
    v = float(r["precio_venta_manual"] or 0)
    rows.append({"titulo": r["titulo"], "tienda": r["tienda"], "costo": float(r["precio"]),
                 "ml": v, "am": v, "envio": True})
html = open("plantilla.html", encoding="utf-8").read().replace("__DATA__", json.dumps(rows, ensure_ascii=False))
open("reporte.html", "w", encoding="utf-8").write(html)
print("reporte.html listo")
