"""Compara byte a byte los mensajes del radar en can1 antes / durante / después de taparlo.
Uso: tapado.py log_candump HH:MM:SS(ini tapado) HH:MM:SS(fin tapado)"""
import sys, time
from collections import Counter, defaultdict
ruta, a, b = sys.argv[1:4]
CAMARA = {0x128, 0x130, 0x160, 0x161, 0x440, 0x441} | set(range(0x240, 0x249))
filas = []
for l in open(ruta):
    try:
        ts, canal, trama = l.split()
        ide, datos = trama.split("#")
        filas.append((float(ts[1:-1]), canal, int(ide, 16), bytes.fromhex(datos)))
    except ValueError:
        pass
dia = time.strftime("%Y-%m-%d", time.localtime(filas[0][0]))
ta, tb = (time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S")) for h in (a, b))
D = 15
ventanas = {"antes": (ta - D - 3, ta - 3), "tapado": (ta + 1, tb - 1), "despues": (tb + 3, tb + 3 + D)}
datos = {v: defaultdict(list) for v in ventanas}
for t, canal, ide, d in filas:
    if canal != "can1" or ide in CAMARA:
        continue
    for v, (x, y) in ventanas.items():
        if x <= t <= y:
            datos[v][ide].append(d)
ids = sorted(set().union(*[set(datos[v]) for v in ventanas]))
print("tramas/s por id (antes / tapado / después), solo los que cambian de ritmo:")
for ide in ids:
    r = [len(datos[v][ide]) / (ventanas[v][1] - ventanas[v][0]) for v in ventanas]
    if max(r) > 0 and (min(r) < 0.7 * max(r)):
        print(f"  0x{ide:03X}: " + " / ".join(f"{x:.1f}" for x in r))
print("bytes cuyo valor típico cambia al tapar y vuelve al destapar:")
for ide in ids:
    if ide in range(0x180, 0x1A0):       # pistas: ya sabemos que desaparecen
        continue
    n = max((len(d) for v in ventanas for d in datos[v][ide]), default=0)
    for k in range(n):
        cs = {v: Counter(d[k] for d in datos[v][ide] if len(d) > k) for v in ventanas}
        if not all(cs.values()):
            continue
        distintos = len(cs["antes"])
        if distintos > 6:                 # contador, checksum o medida ruidosa
            continue
        moda = {v: cs[v].most_common(1)[0][0] for v in ventanas}
        cobertura = {v: cs[v].most_common(1)[0][1] / sum(cs[v].values()) for v in ventanas}
        if moda["tapado"] != moda["antes"] or set(cs["tapado"]) - set(cs["antes"]):
            print(f"  0x{ide:03X} byte {k}: antes {dict(cs['antes'].most_common(3))}  tapado {dict(cs['tapado'].most_common(3))}  después {dict(cs['despues'].most_common(3))}")
