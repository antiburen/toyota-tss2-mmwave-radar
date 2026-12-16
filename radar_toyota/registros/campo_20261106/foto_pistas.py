"""Lee /datos (SSE) de pantalla.py durante N s y resume las pistas: cuántas, estables o no, posición y puntuación."""
import json, sys, time, statistics as st, urllib.request
from collections import defaultdict
N = float(sys.argv[1]) if len(sys.argv) > 1 else 10
r = urllib.request.urlopen("http://localhost:8080/datos", timeout=5)
fin = time.time() + N
fotos = []
while time.time() < fin:
    linea = r.readline().decode().strip()
    if linea.startswith("data:"):
        fotos.append(json.loads(linea[5:]))
r.close()
print(f"{len(fotos)} fotos en {N:.0f} s · estado {fotos[-1]['estado']} · vivo {fotos[-1]['vivo']} · velocidad emulada {fotos[-1]['velocidad']}")
cuantas = [len(f["pistas"]) for f in fotos]
print(f"pistas por foto: media {st.mean(cuantas):.1f}, min {min(cuantas)}, max {max(cuantas)}")
por = defaultdict(list)
for f in fotos:
    for p in f["pistas"]:
        por[p["i"]].append(p)
filas = []
for i, ps in por.items():
    xs, ys = [p["x"] for p in ps], [p["y"] for p in ps]
    filas.append((len(ps) / len(fotos), i, st.mean(xs), st.mean(ys), st.pstdev(xs), st.pstdev(ys),
                  st.mean(p["v"] for p in ps), st.mean(p["p"] for p in ps if p["p"] is not None) if any(p["p"] is not None for p in ps) else -1,
                  st.mean(p["r"] for p in ps), st.mean(p["ang"] for p in ps)))
filas.sort(reverse=True)
print("presencia  idx   dist(m)  ang(°)   x(m)   y(m)  σx    σy    v(m/s) punt")
for pres, i, x, y, sx, sy, v, pt, rr, ang in filas[:40]:
    print(f"  {pres*100:5.0f}%  {i:3}  {rr:7.1f} {ang:6.1f} {x:6.1f} {y:6.1f} {sx:5.2f} {sy:5.2f} {v:6.2f} {pt:5.1f}")
print(f"... {len(filas)} índices distintos vistos")
