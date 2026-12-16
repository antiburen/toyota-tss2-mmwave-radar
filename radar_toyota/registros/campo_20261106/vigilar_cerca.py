"""Imprime cada 2 s las pistas cercanas (menos de 25 m) leyendo /datos de pantalla.py. Uso: vigilar_cerca.py SEGUNDOS"""
import json, sys, time, urllib.request
r = urllib.request.urlopen("http://localhost:8080/datos", timeout=5)
fin, ult = time.time() + float(sys.argv[1]), 0
while time.time() < fin:
    l = r.readline().decode().strip()
    if not l.startswith("data:"):
        continue
    f = json.loads(l[5:])
    if f["t"] - ult < 2:
        continue
    ult = f["t"]
    cerca = sorted((p for p in f["pistas"] if p["x"] < 25), key=lambda p: p["x"])
    print(time.strftime("%H:%M:%S", time.localtime(f["t"])),
          "  ".join(f"{p['r']:.1f}m {p['ang']:+.0f}° (y{p['y']:+.1f}) v{p['v']:+.1f}" for p in cerca), flush=True)
