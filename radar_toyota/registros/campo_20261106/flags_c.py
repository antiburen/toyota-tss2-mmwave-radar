"""FLAGS_C (byte 4 de las pistas C, 0x1B4–0x1BB) por tipo de objeto en la sesión del trípode (2026-11-06).
Para los objetos que se mueven, la posición sale de las pistas A del mismo instante; para los quietos, es fija.
Uso: flags_c.py campo_20261106_115427.log"""
import math, sys, time
from collections import Counter, defaultdict
def hms(h): return time.mktime(time.strptime("2026-11-06 " + h, "%Y-%m-%d %H:%M:%S"))
# nombre, desde, hasta, vmin (moviles: |v| de la pista A) o (x, y_pantalla) fija
CASOS = [
    ("coche dando la vuelta", "12:24:22", "12:24:45", 3.0, None),
    ("persona andando (lados)", "12:17:23", "12:18:06", 1.0, None),
    ("persona andando (lados) 2", "12:20:28", "12:21:12", 1.0, None),
    ("persona andando (eje)", "12:03:41", "12:04:14", 1.0, None),
    ("persona quieta en el eje", "12:05:38", "12:05:59", None, (11.8, 0.3)),
    ("persona quieta a un lado", "12:30:51", "12:32:00", None, (12.2, -4.4)),
    ("eco quieto (16,4; -12,3)", "12:30:51", "12:32:00", None, (16.4, -12.3)),
    ("eco quieto (12,5; -7,2)", "12:30:51", "12:32:00", None, (12.5, -7.2)),
    ("verja 73 m", "12:06:10", "12:07:30", None, (73.3, 0.0)),
]
def s11(v, bits): return v - (1 << bits) if v >= 1 << (bits - 1) else v
res = defaultdict(lambda: {"f": Counter(), "n": 0})
ultA = {}     # id -> (t, x, y_pantalla, v)
for l in open(sys.argv[1]):
    try:
        ts, canal, trama = l.split(); ide, d = trama.split("#"); ide = int(ide, 16)
    except ValueError:
        continue
    if canal != "can1":
        continue
    t = float(ts[1:-1]); d = bytes.fromhex(d)
    if 0x180 <= ide <= 0x18F:
        lon = ((d[1] << 7) | (d[2] >> 1)) * 0.01
        lat = s11((d[3] << 3) | (d[4] >> 5), 11) * 0.04
        vel = s11((d[5] << 4) | (d[6] >> 4), 12) * 0.025
        ultA[ide] = (t, lon, -lat, vel)
        continue
    if not 0x1B4 <= ide <= 0x1BB or d[1] == 127:
        continue
    lon = (((d[1] & 0x7F) << 8) | d[2]) * 0.01
    ang = s11(d[3], 8) * 0.6                      # + = derecha
    for nombre, a, b, vmin, fija in CASOS:
        if not hms(a) <= t <= hms(b):
            continue
        if fija:
            objetivos = [fija]
        else:
            objetivos = [(x, y) for (ta, x, y, v) in ultA.values() if t - ta < 0.1 and abs(v) >= vmin]
        for x, y in objetivos:
            ang_obj = math.degrees(math.atan2(-y, x))
            if abs(lon - x) < 2.0 and abs(ang - ang_obj) < 6:
                r = res[nombre]; r["n"] += 1
                r["f"][f"{d[4] & 7}/{(d[4] >> 3) & 7}/{d[4] >> 6}"] += 1
                break
for nombre, *_ in CASOS:
    r = res[nombre]
    if not r["n"]:
        print(f"{nombre}: sin pistas C"); continue
    bits67 = Counter()
    for k, n in r["f"].items():
        bits67[k.split("/")[2]] += n
    print(f"{nombre}: {r['n']} tramas C · bits 6-7: " + ", ".join(f"{k}: {100*n/r['n']:.0f}%" for k, n in sorted(bits67.items())))
    print("    más frecuentes (bits 0-2 / 3-5 / 6-7):", ", ".join(f"{k} ({n})" for k, n in r["f"].most_common(6)))
