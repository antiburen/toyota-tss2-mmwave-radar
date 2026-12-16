"""Análisis de los mensajes C (0x1B4+k) con las series por ciclo.
Uso: python -I analizar_c.py <series.pkl> <dbc_radar>
"""
import collections
import math
import pickle
import sys

import cantools

ciclos = pickle.load(open(sys.argv[1], "rb"))
db = cantools.database.load_file(sys.argv[2], strict=False)
mA, mB = db.get_message_by_name("TRACK_A_0"), db.get_message_by_name("TRACK_B_0")


def campo(d, pos, largo, signo=False):
    v = (int.from_bytes(d, "big") >> (len(d) * 8 - pos - largo)) & ((1 << largo) - 1)
    return v - (1 << largo) if signo and v >> (largo - 1) else v


filas = []
previo = {}
for c in ciclos:
    r, coche = c["radar"], c["coche"]
    if "vel" not in coche:
        continue
    v_ego = coche["vel"] / 3.6
    for k in range(8):
        a, b, cc = r.get(0x180 + k), r.get(0x190 + k), r.get(0x1B4 + k)
        if not (a and b and cc):
            continue
        A = mA.decode(a, decode_choices=False)
        B = mB.decode(b, decode_choices=False)
        clave = (c["seg"], k)
        if not A["VALID"]:
            previo.pop(clave, None)
            continue
        lon, lat, vrel = A["LONG_DIST"], A["LAT_DIST"], A["REL_SPEED"]
        p = previo.get(clave)
        vlat = (lat - p[1]) / (c["t"] - p[0]) if p and not A["NEW_TRACK"] and 0.03 < c["t"] - p[0] < 0.1 else None
        previo[clave] = (c["t"], lat)
        v_suelo = vrel + v_ego
        clase = ("parado_coche" if v_ego < 0.5 else
                 "quieto" if abs(v_suelo) < 1.0 else "mismo_sentido" if v_suelo > 2 else
                 "de_frente" if v_suelo < -2 else "lento")
        filas.append({"c": cc, "lon": lon, "lat": lat, "vrel": vrel, "v_ego": v_ego, "clase": clase,
                      "ang": math.degrees(math.atan2(lat, lon)), "nueva": A["NEW_TRACK"], "score": B["SCORE"],
                      "arel": B["REL_ACCEL"], "vlat": vlat, "guinada": coche.get("guinada", 0)})
print(f"{len(filas)} muestras de pistas 0-7 válidas con C")

# 1) distancia: ¿bits 9-23 * 0.01 == LONG_DIST exacto?
for pos, largo in ((9, 15), (8, 16), (9, 14), (10, 14)):
    err = [abs(campo(f["c"], pos, largo) * 0.01 - f["lon"]) for f in filas]
    print(f"distancia bits {pos}-{pos + largo - 1} x0.01: igual en {sum(e < 0.006 for e in err) / len(err):.1%},"
          f" error medio {sum(err) / len(err):.3f} m")

# 2) lateral fino: varias escalas/longitudes contra LAT_DIST
for pos, largo in ((43, 13), (42, 14), (44, 12), (41, 15)):
    xs = [campo(f["c"], pos, largo, True) for f in filas]
    for esc in (0.01, 0.02, 0.04):
        err = [abs(x * esc - f["lat"]) for x, f in zip(xs, filas)]
        print(f"lateral bits {pos}-{pos + largo - 1} x{esc}: error medio {sum(err) / len(err):.3f} m,"
              f" <0,05 m en {sum(e < 0.05 for e in err) / len(err):.1%}")


def pearson(xs, ys):
    p = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(p)
    mx, my = sum(x for x, _ in p) / n, sum(y for _, y in p) / n
    sxx = sum((x - mx) ** 2 for x, _ in p)
    syy = sum((y - my) ** 2 for _, y in p)
    sxy = sum((x - mx) * (y - my) for x, y in p)
    return (sxy / math.sqrt(sxx * syy) if sxx and syy else 0), (sxy / sxx if sxx else 0), n


# 3) byte 3 y bits vecinos: contra ángulo, velocidad lateral, aceleración relativa, guiñada, vrel
print("\nbyte 3 y alrededores (con signo):")
for pos, largo in ((24, 8), (21, 11), (23, 9), (24, 6), (26, 6), (24, 10), (24, 12)):
    xs = [campo(f["c"], pos, largo, True) for f in filas]
    linea = []
    for obj in ("ang", "vlat", "arel", "vrel", "guinada", "lat"):
        r, esc, n = pearson(xs, [f[obj] for f in filas])
        linea.append(f"{obj}={r:+.2f}")
    print(f"   bits {pos}-{pos + largo - 1}: " + "  ".join(linea))

# 4) indicadores: byte 4 y bits 7-6 del byte 5 por clase de objeto
print("\nindicadores por clase (porcentaje de muestras):")
tabla = collections.defaultdict(collections.Counter)
for f in filas:
    tabla[f["clase"]][("b4", f["c"][4])] += 1
    tabla[f["clase"]][("b5", f["c"][5] >> 6)] += 1
for clase, cnt in sorted(tabla.items()):
    n = sum(v for (k, _), v in cnt.items() if k == "b4")
    b4 = ", ".join(f"{v:02X}:{100 * c / n:.0f}%" for (k, v), c in cnt.most_common() if k == "b4")[:90]
    b5 = ", ".join(f"{v}:{100 * c / n:.0f}%" for (k, v), c in sorted(cnt.items()) if k == "b5")
    print(f"   {clase:14s} n={n:6d}  byte4: {b4}\n{'':22s} bits7-6 byte5: {b5}")

# 5) bits individuales del byte 4 frente a magnitudes
print("\nbits del byte 4 (media de cada magnitud con el bit a 1 / a 0):")
for bit in range(8):
    con = [f for f in filas if f["c"][4] >> bit & 1]
    sin = [f for f in filas if not f["c"][4] >> bit & 1]
    if len(con) < 50:
        continue
    def media(lst, k):
        vals = [f[k] for f in lst if f[k] is not None]
        return sum(vals) / len(vals) if vals else float("nan")
    print(f"   bit {bit} (0x{1 << bit:02X}) n={len(con):5d}: " + "  ".join(
        f"{k}={media(con, k):.2f}/{media(sin, k):.2f}" for k in ("lon", "lat", "vrel", "score", "v_ego")))
