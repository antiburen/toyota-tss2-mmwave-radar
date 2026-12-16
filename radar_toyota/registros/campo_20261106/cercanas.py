"""Todas las detecciones a menos de DIST m en una ventana. Uso: cercanas.py fichero.sse HH:MM:SS HH:MM:SS [DIST]"""
import json, sys, time
ruta, a, b = sys.argv[1:4]
dist = float(sys.argv[4]) if len(sys.argv) > 4 else 40
fotos = (json.loads(l[5:]) for l in open(ruta, encoding="utf-8") if l.startswith("data:"))
ini = fin = None
ult = None
n = 0
for f in fotos:
    if ini is None:
        dia = time.strftime("%Y-%m-%d", time.localtime(f["t"]))
        ini, fin = (time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S")) for h in (a, b))
    if not ini <= f["t"] <= fin:
        continue
    for p in f["pistas"]:
        if p["x"] >= dist:
            continue
        n += 1
        s = int(f["t"])
        if s == ult:
            continue
        ult = s
        print(time.strftime("%H:%M:%S", time.localtime(f["t"])),
              f"#{p['i']} x{p['x']:.1f} y{p['y']:+.1f} ang{p['ang']:+.0f} v{p['v']:+.1f} p{p['p']}")
print(n, f"detecciones a menos de {dist:.0f} m entre {a} y {b}")
