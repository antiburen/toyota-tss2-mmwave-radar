"""Todas las pistas de una ventana de tiempo, quitando fantasmas fijos conocidos. Uso: ventana.py fichero HH:MM:SS HH:MM:SS"""
import json, sys, time
ruta, a, b = sys.argv[1:4]
FANTASMAS = [(17.3, 1.5), (73.4, -2.5), (72.6, 1.2), (109, -2), (14.2, 1.2), (8.0, 1.3), (12.2, -0.9)]
fotos = [json.loads(l[5:]) for l in open(ruta, encoding="utf-8") if l.startswith("data:")]
dia = time.strftime("%Y-%m-%d", time.localtime(fotos[0]["t"]))
ta, tb = (time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S")) for h in (a, b))
ultimo = None
for f in fotos:
    if not ta <= f["t"] <= tb:
        continue
    ps = [p for p in f["pistas"] if not any(abs(p["x"] - x) < 1.2 and abs(p["y"] - y) < 1.2 for x, y in FANTASMAS)]
    seg = int(f["t"] * 2) / 2                       # una línea cada 0,5 s
    if seg == ultimo:
        continue
    ultimo = seg
    hh = time.strftime("%H:%M:%S", time.localtime(f["t"])) + f".{int(f['t'] % 1 * 10)}"
    print(hh, "  ".join(f"#{p['i']} x{p['x']:.1f} y{p['y']:+.1f} v{p['v']:+.1f} p{p['p']}{'*' if p['n'] else ''}" for p in ps) or "-")
