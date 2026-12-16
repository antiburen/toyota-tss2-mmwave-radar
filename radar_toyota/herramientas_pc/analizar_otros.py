"""Análisis de 0x1A0-0x1A3, 0x3D0-0x3D3 y 0x450 contra lo que hace el coche.
Uso: python -I analizar_otros.py <series.pkl>
"""
import collections
import math
import pickle
import statistics as st
import sys

sys.stdout.reconfigure(encoding="utf-8")
ciclos = [c for c in pickle.load(open(sys.argv[1], "rb")) if "vel" in c["coche"]]


def pearson(xs, ys):
    p = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(p)
    if n < 30:
        return 0
    mx, my = sum(x for x, _ in p) / n, sum(y for _, y in p) / n
    sxx, syy = sum((x - mx) ** 2 for x, _ in p), sum((y - my) ** 2 for _, y in p)
    return sum((x - mx) * (y - my) for x, y in p) / math.sqrt(sxx * syy) if sxx and syy else 0


def s8(b):
    return b - 256 if b > 127 else b


def s7(b):
    return b - 128 if b > 63 else b


# señales del coche por ciclo
vel = [c["coche"]["vel"] for c in ciclos]
yaw = [c["coche"].get("guinada") for c in ciclos]
curv = [math.radians(c["coche"]["guinada"]) / (c["coche"]["vel"] / 3.6) if c["coche"].get("guinada") is not None
        and c["coche"]["vel"] > 10 else None for c in ciclos]
volante = [c["coche"].get("volante") for c in ciclos]
ax = [c["coche"].get("ax") for c in ciclos]
ay = [c["coche"].get("ay") for c in ciclos]
REF = {"vel": vel, "guinada": yaw, "curvatura": curv, "volante": volante, "ax": ax, "ay": ay}


def probar(nombre, valores):
    linea = "  ".join(f"{k}={pearson(valores, v):+.2f}" for k, v in REF.items())
    print(f"   {nombre:26s} {linea}")


# ---- 0x1A0
print("== 0x1A0")
d = [c["radar"].get(0x1A0) for c in ciclos]
print("   bytes 1-2:", collections.Counter(x[1:3].hex() for x in d if x).most_common(4))
cont = [((x[3] & 0x1F) << 8 | x[4]) for x in d if x]
saltos = collections.Counter((b - a) % 8192 for a, b in zip(cont, cont[1:]))
print("   saltos del contador de 13 bits entre ciclos:", saltos.most_common(5))
print("   byte 5:", collections.Counter(x[5] for x in d if x and len(x) > 6).most_common(5))

# ---- 0x1A1
print("== 0x1A1")
d = [c["radar"].get(0x1A1) for c in ciclos]
porseg = collections.defaultdict(collections.Counter)
for c, x in zip(ciclos, d):
    if x:
        porseg[c["seg"][:16]][x[1:7].hex().upper()] += 1
for s, cnt in list(porseg.items())[:14]:
    print(f"   {s}: {cnt.most_common(3)}")
for nombre, f in (("byte1 s8", lambda x: s8(x[1])), ("byte2 s8", lambda x: s8(x[2])),
                  ("bytes1-2 s16", lambda x: int.from_bytes(x[1:3], "big", signed=True)),
                  ("byte3", lambda x: x[3]), ("byte6", lambda x: x[6])):
    probar("0x1A1 " + nombre, [f(x) if x else None for x in d])

# ---- 0x1A2
print("== 0x1A2")
d = [c["radar"].get(0x1A2) for c in ciclos]
print("   más frecuentes:", collections.Counter(x[1:7].hex().upper() for x in d if x).most_common(8))
for i in range(3):
    for nombre, f in ((f"par{i} byteA s7", lambda x, i=i: s7(x[1 + 2 * i] & 0x7F)),
                      (f"par{i} byteA s8", lambda x, i=i: s8(x[1 + 2 * i])),
                      (f"par{i} byteB", lambda x, i=i: x[2 + 2 * i]),
                      (f"par{i} 16b s", lambda x, i=i: int.from_bytes(x[1 + 2 * i:3 + 2 * i], "big", signed=True))):
        probar("0x1A2 " + nombre, [f(x) if x else None for x in d])
# ¿iguales los tres pares?
iguales = sum(1 for x in d if x and x[1:3] == x[3:5] == x[5:7])
print(f"   los tres pares iguales en {iguales / sum(1 for x in d if x):.0%} de los ciclos")
# por velocidad
for lo, hi in ((0, 1), (1, 20), (20, 60), (60, 200)):
    sub = [x for c, x in zip(ciclos, d) if x and lo <= c["coche"]["vel"] < hi]
    print(f"   coche a {lo}-{hi} km/h: n={len(sub)}  más frecuentes {collections.Counter(x[1:7].hex().upper() for x in sub).most_common(3)}")

# ---- 0x1A3
print("== 0x1A3")
d = [c["radar"].get(0x1A3) for c in ciclos]
DEF = bytes.fromhex("01FC0001FC00")
ev = [(c, x) for c, x in zip(ciclos, d) if x and x[1:7] != DEF]
print(f"   ciclos con valor distinto del normal: {len(ev)} de {sum(1 for x in d if x)}")
for c, x in ev[:: max(1, len(ev) // 25)][:25]:
    co = c["coche"]
    print(f"     {x[1:7].hex().upper()}  vel {co['vel']:6.1f}  guiñada {co.get('guinada', 0):+6.1f}  volante {co.get('volante', 0):+7.1f}"
          f"  freno {co.get('freno')}  marcha {co.get('marcha')}  acc_cmd {co.get('acc_cmd')}")
print("   velocidad en eventos: ", collections.Counter(int(c["coche"]["vel"] // 10) * 10 for c, _ in ev).most_common(6))
mitad1 = sum(1 for _, x in ev if x[1:4] != DEF[:3]); mitad2 = sum(1 for _, x in ev if x[4:7] != DEF[3:])
print(f"   cambia la 1.ª mitad (bytes 1-3) en {mitad1}, la 2.ª (bytes 4-6) en {mitad2}")

# ---- 0x3D0-0x3D3
print("== 0x3D0-0x3D3")
for ident in (0x3D0, 0x3D1, 0x3D2, 0x3D3):
    d = [c["radar"].get(ident) for c in ciclos]
    no80 = [sum(1 for b in x[1:7] if b != 0x80) if x else None for x in d]
    activos = [(c, x) for c, x in zip(ciclos, d) if x and any(b != 0x80 for b in x[1:7])]
    vel_act = [c["coche"]["vel"] for c, _ in activos]
    vel_no = [c["coche"]["vel"] for c, x in zip(ciclos, d) if x and not any(b != 0x80 for b in x[1:7])]
    print(f"   {ident:03X}: activo en {len(activos) / max(1, sum(1 for x in d if x)):.1%} de los ciclos · vel. media activo"
          f" {st.mean(vel_act) if vel_act else float('nan'):.1f} vs inactivo {st.mean(vel_no):.1f} km/h")
    probar(f"{ident:03X} n.º bytes != 80", no80)
    valores = collections.Counter(b for _, x in activos for b in x[1:7] if b != 0x80)
    print(f"        valores != 80 más frecuentes: {[(f'{v:02X}', n) for v, n in valores.most_common(8)]}")
# por marcha
marchas = collections.defaultdict(lambda: [0, 0])
for c in ciclos:
    x = c["radar"].get(0x3D0)
    if x:
        m = c["coche"].get("marcha")
        marchas[m][0] += 1
        marchas[m][1] += any(b != 0x80 for b in x[1:7])
print("   0x3D0 activo por marcha:", {m: f"{a / t:.0%} de {t}" for m, (t, a) in marchas.items()})

# ---- 0x450
print("== 0x450:", collections.Counter(c["radar"][0x450].hex().upper() for c in ciclos if 0x450 in c["radar"]).most_common(3))
