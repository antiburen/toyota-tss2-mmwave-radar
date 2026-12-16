"""Busca qué significan los campos de los mensajes C (0x1B4+k) comparándolos con las pistas A/B (0x180+k, 0x190+k).

Uso: python -I correlar_pista_c.py <dbc_radar> <csv1> [csv2 ...]
Prueba todos los campos big-endian (Motorola) de 4 a 16 bits entre los bytes 1 y 6, con y sin signo,
y los compara (correlación de Pearson) con magnitudes conocidas de la pista emparejada.
"""
import collections
import math
import sys

import cantools

db = cantools.database.load_file(sys.argv[1], strict=False)
mA, mB = db.get_message_by_name("TRACK_A_0"), db.get_message_by_name("TRACK_B_0")

muestras = []  # (k, t, A, B, C)
for csv in sys.argv[2:]:
    ciclo = collections.defaultdict(dict)  # (fichero, contador, bloque de tiempo) -> {id: datos}
    for l in open(csv).readlines()[1:]:
        t, fich, bus, ident, d = l.rstrip().split(",")
        i = int(ident, 16)
        if not (0x180 <= i < 0x188 or 0x190 <= i < 0x198 or 0x1B4 <= i < 0x1BC):
            continue
        datos = bytes.fromhex(d)
        clave = (fich, datos[0], round(float(t) / 0.05))
        ciclo[clave][i] = (float(t), datos)
    for (fich, cnt, _), m in ciclo.items():
        for k in range(8):
            if 0x180 + k in m and 0x190 + k in m and 0x1B4 + k in m:
                t, a = m[0x180 + k]
                muestras.append((fich, k, t, a, m[0x190 + k][1], m[0x1B4 + k][1]))

muestras.sort()
filas = []
previo = {}
for fich, k, t, a, b, c in muestras:
    A = mA.decode(a, decode_choices=False)
    B = mB.decode(b, decode_choices=False)
    if not A["VALID"]:
        previo.pop((fich, k), None)
        continue
    lon, lat = A["LONG_DIST"], A["LAT_DIST"]
    vlat = None
    p = previo.get((fich, k))
    if p and not A["NEW_TRACK"] and 0.02 < t - p[0] < 0.2:
        vlat = (lat - p[2]) / (t - p[0])
    previo[(fich, k)] = (t, lon, lat)
    filas.append({
        "c": int.from_bytes(c, "big"), "len": len(c),
        "long": lon, "lat": lat, "vrel": A["REL_SPEED"], "rango": math.hypot(lon, lat),
        "angulo": math.degrees(math.atan2(lat, lon)), "vlat": vlat,
        "arel": B.get("REL_ACCEL"), "score": B.get("SCORE"),
    })
print(f"{len(filas)} muestras de pistas válidas con mensaje C")


def pearson(x, y):
    n = len(x)
    if n < 30:
        return 0
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return 0
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / math.sqrt(sxx * syy)


objetivos = ["long", "lat", "vrel", "rango", "angulo", "vlat", "arel", "score"]
resultados = collections.defaultdict(list)
for pos in range(8, 56):
    for largo in range(4, 17):
        if pos + largo > 56:
            break
        for signo in (False, True):
            vals = []
            for f in filas:
                v = (f["c"] >> (f["len"] * 8 - pos - largo)) & ((1 << largo) - 1)
                if signo and v >> (largo - 1):
                    v -= 1 << largo
                vals.append(v)
            if len(set(vals)) < 5:
                continue
            for obj in objetivos:
                par = [(v, f[obj]) for v, f in zip(vals, filas) if f[obj] is not None]
                r = pearson([a for a, _ in par], [b for _, b in par])
                if abs(r) > 0.6:
                    # escala por mínimos cuadrados (valor físico ≈ escala * crudo + offset)
                    xs, ys = [a for a, _ in par], [b for _, b in par]
                    n = len(xs)
                    mx, my = sum(xs) / n, sum(ys) / n
                    esc = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / sum((a - mx) ** 2 for a in xs)
                    resultados[obj].append((abs(r), r, pos, largo, signo, esc, my - esc * mx))

for obj in objetivos:
    mejores = sorted(resultados[obj], reverse=True)[:4]
    print(f"\n== {obj}")
    for _, r, pos, largo, signo, esc, off in mejores:
        byte, bit = divmod(pos, 8)
        print(f"   r={r:+.3f}  bits {pos}-{pos + largo - 1} (byte {byte}, desde el bit {7 - bit} hacia abajo), "
              f"{largo} bits {'con' if signo else 'sin'} signo | fisico ~ {esc:.5g}·crudo {off:+.4g}")
