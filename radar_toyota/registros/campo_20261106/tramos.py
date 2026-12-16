"""Agrupa las detecciones cercanas (x < DIST) en tramos seguidos y resume cada uno.
Uso: tramos.py fichero.sse HH:MM:SS HH:MM:SS [DIST]"""
import json, sys, time
ruta, a, b = sys.argv[1:4]
dist = float(sys.argv[4]) if len(sys.argv) > 4 else 50
ini = fin = None
tramos, actual, ult_t = [], [], None
for l in open(ruta, encoding="utf-8"):
    if not l.startswith("data:"):
        continue
    f = json.loads(l[5:])
    if ini is None:
        dia = time.strftime("%Y-%m-%d", time.localtime(f["t"]))
        ini, fin = (time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S")) for h in (a, b))
    if not ini <= f["t"] <= fin:
        continue
    ps = [p for p in f["pistas"] if p["x"] < dist and (abs(p["v"]) > 0.3 or True)]
    if not ps:
        continue
    p = max(ps, key=lambda p: (p["p"] or 0, abs(p["v"])))
    if ult_t is not None and f["t"] - ult_t > 1.5 and actual:
        tramos.append(actual); actual = []
    actual.append((f["t"], p)); ult_t = f["t"]
if actual:
    tramos.append(actual)
hh = lambda t: time.strftime("%H:%M:%S", time.localtime(t))
for tr in tramos:
    if len(tr) < 4:
        continue
    xs = [p["x"] for _, p in tr]; ys = [p["y"] for _, p in tr]; an = [p["ang"] for _, p in tr]; vs = [p["v"] for _, p in tr]
    print(f"{hh(tr[0][0])}-{hh(tr[-1][0])} ({tr[-1][0]-tr[0][0]:4.0f} s)  x {min(xs):5.1f}-{max(xs):5.1f}  y {min(ys):+5.1f}..{max(ys):+5.1f}  "
          f"ang {min(an):+4.0f}..{max(an):+4.0f}°  v {min(vs):+.1f}..{max(vs):+.1f}  p {min(p['p'] or 0 for _, p in tr)}-{max(p['p'] or 0 for _, p in tr)}")
