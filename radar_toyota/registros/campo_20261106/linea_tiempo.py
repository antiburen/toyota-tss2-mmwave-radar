"""Línea de tiempo de la sesión de campo a partir del .sse de pantalla.py.
Fondo = pistas casi siempre presentes y quietas en los primeros 30 s; el resto se considera «nuevo» (persona)."""
import json, sys, time, math
from collections import defaultdict
ruta, t0 = sys.argv[1], sys.argv[2]           # t0 = HH:MM:SS de inicio de la prueba 0
fotos = []
for linea in open(ruta, encoding="utf-8"):
    if linea.startswith("data:"):
        try: fotos.append(json.loads(linea[5:]))
        except ValueError: pass
dia = time.strftime("%Y-%m-%d", time.localtime(fotos[0]["t"]))
inicio = time.mktime(time.strptime(f"{dia} {t0}", "%Y-%m-%d %H:%M:%S"))
fotos = [f for f in fotos if f["t"] >= inicio]
print(f"{len(fotos)} fotos desde {t0} hasta {time.strftime('%H:%M:%S', time.localtime(fotos[-1]['t']))}")
# fondo: posiciones presentes >50 % en los primeros 30 s
base = [f for f in fotos if f["t"] < inicio + 30]
celdas = defaultdict(int)
for f in base:
    for p in f["pistas"]:
        celdas[(round(p["x"]), round(p["y"]))] += 1
fondo = [c for c, n in celdas.items() if n > 0.3 * len(base)]
print("fondo (x, y):", sorted(fondo))
def es_fondo(p):
    return any(abs(p["x"] - x) <= 1.5 and abs(p["y"] - y) <= 1.5 for x, y in fondo)
# por segundo: pistas nuevas (no fondo)
porseg = defaultdict(list)
estados = defaultdict(set)
for f in fotos:
    s = int(f["t"] - inicio)
    estados[s].add((f["estado"], f["vivo"]))
    porseg[s].append([p for p in f["pistas"] if not es_fondo(p)])
for s in sorted(porseg):
    listas = porseg[s]
    n_total = max(len(l) for l in listas)
    # pista nueva más estable del segundo: la de mayor puntuación en la última foto con alguna
    ult = next((l for l in reversed(listas) if l), [])
    txt = "  ".join(f"#{p['i']} {p['r']:.1f}m {p['ang']:+.0f}° (x{p['x']:.1f} y{p['y']:+.1f}) v{p['v']:+.1f} p{p['p']}" for p in sorted(ult, key=lambda p: -(p['p'] or 0))[:3])
    est = ",".join(sorted(f"{e}{'' if v else '-MUDO'}" for e, v in estados[s]))
    hh = time.strftime("%H:%M:%S", time.localtime(inicio + s))
    print(f"{hh} +{s:4d}s  nuevas {n_total:2d}  {est:10s} {txt}")
