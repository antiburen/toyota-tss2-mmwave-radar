"""Resume, segundo a segundo, las pistas válidas de un registro de escuchar.py."""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

dec = comun.DecodificadorRadar()
ultimos, por_seg = {}, {}
t0 = None
for linea in open(sys.argv[1]):
    p = linea.split()
    if len(p) < 3 or p[1] != "can1" or "#" not in p[2]:
        continue
    t = float(p[0].strip("()"))
    t0 = t0 or t
    ident, datos = p[2].split("#")
    ident = int(ident, 16)
    ultimos[ident] = (t, bytes.fromhex(datos))
    if ident == 0x19F:  # fin de un ciclo de pistas: una foto por segundo
        por_seg.setdefault(int(t - t0), dec.pistas(ultimos, t))

print("seg  pistas: distancia m / lateral m / vel. rel. m/s")
for s in sorted(por_seg):
    ps = sorted(por_seg[s], key=lambda q: q["distancia"])
    moviles = [q for q in ps if abs(q["velocidad"]) > 0.3]
    if s % 5 == 0 or moviles:
        txt = "  ".join(f"{q['distancia']:.1f}/{q['lateral']:+.1f}/{q['velocidad']:+.1f}" for q in ps[:7])
        print(f"{s:3d}  {txt}{'   <- en movimiento' if moviles else ''}")
