"""Actividad de los mensajes sin descifrar (0x1A2, 0x1A3, 0x3D0–0x3D3, FLAGS_C) por tramos de 10 s.
Uso: python -I actividad.py campo_..._log.gz"""
import gzip, sys, time
from collections import defaultdict
REPOSO = {0x1A3: bytes.fromhex("01FC0001FC00"), 0x1A2: bytes.fromhex("00FE00FE00FE")}
tramos = defaultdict(lambda: defaultdict(lambda: [0, 0]))   # tramo -> clave -> [activos, total]
t0 = None
for l in gzip.open(sys.argv[1], "rt"):
    try:
        ts, canal, trama = l.split()
        ide, d = trama.split("#")
        ide, d, t = int(ide, 16), bytes.fromhex(d), float(ts[1:-1])
    except ValueError:
        continue
    if canal != "can1":
        continue
    t0 = t0 or t
    k = int(t // 10) * 10
    if ide in REPOSO:
        c = tramos[k][f"{ide:03X}"]; c[1] += 1; c[0] += d[1:7] != REPOSO[ide]   # byte 0 = contador
    elif 0x3D0 <= ide <= 0x3D3:
        c = tramos[k][f"{ide:03X}"]; c[1] += 1; c[0] += any(b != 0x80 for b in d[1:7])
    elif 0x1B4 <= ide <= 0x1BB and len(d) > 4 and d[1] != 127:      # pista C ocupada
        c = tramos[k]["FLAGS_C"]; c[1] += 1; c[0] += d[4] != 0
claves = ["1A2", "1A3", "3D0", "3D1", "3D2", "3D3", "FLAGS_C"]
print("hora      " + "  ".join(f"{c:>7}" for c in claves) + "   (% de tramas activas; FLAGS_C sobre pistas C ocupadas)")
for k in sorted(tramos):
    fila = []
    for c in claves:
        a, n = tramos[k].get(c, [0, 0])
        fila.append(f"{100 * a / n:6.0f}%" if n else "      -")
    print(time.strftime("%H:%M:%S", time.localtime(k)) + "  " + "  ".join(fila))
