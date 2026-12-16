"""Busca qué llevan los mensajes de la cámara (bus 1) comparándolos con el bus del coche (bus 0).

Uso: python -I correlar_camara.py <carpeta_cereal> <dbc_toyota_2017> rlog1.zst [rlog2.zst ...]
Para 0x128, 0x160, 0x161 y 0x248 prueba todos los campos big-endian de 4 a 16 bits, con y sin signo,
contra velocidad, guiñada, aceleraciones y volante. También muestra el perfil de bits de cada mensaje.
"""
import collections
import io
import math
import os
import sys

import cantools
import capnp
import zstandard

capnp.remove_import_hook()
cereal = os.path.abspath(sys.argv[1])
log = capnp.load(os.path.join(cereal, "log.capnp"), imports=[cereal])
db = cantools.database.load_file(sys.argv[2], strict=False)
m_speed, m_kin, m_steer = (db.get_message_by_frame_id(i) for i in (0xB4, 0x24, 0x25))
CAM = [0x128, 0x160, 0x161, 0x248]

filas = collections.defaultdict(list)   # id -> [(datos, señales)]
for ruta in sys.argv[3:]:
    raw = open(ruta, "rb").read()
    datos = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)).read()
    sen = {}
    for ev in log.Event.read_multiple_bytes(datos):
        if ev.which() != "can":
            continue
        for m in ev.can:
            d = bytes(m.dat)
            if m.src == 0:
                try:
                    if m.address == 0xB4:
                        sen["vel"] = m_speed.decode(d, decode_choices=False)["SPEED"]
                    elif m.address == 0x24:
                        k = m_kin.decode(d, decode_choices=False)
                        sen.update(guinada=k["YAW_RATE"], acc_x=k["ACCEL_X"], acc_y=k["ACCEL_Y"])
                    elif m.address == 0x25:
                        s = m_steer.decode(d, decode_choices=False)
                        sen["volante"] = s["STEER_ANGLE"] + s["STEER_FRACTION"]
                except Exception:
                    pass
            elif m.src == 1 and m.address in CAM and len(sen) == 5:
                filas[m.address].append((d, dict(sen)))


def pearson(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((a - mx) ** 2 for a in xs)
    syy = sum((b - my) ** 2 for b in ys)
    if not sxx or not syy:
        return 0, 0, 0
    sxy = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    esc = sxy / sxx
    return sxy / math.sqrt(sxx * syy), esc, my - esc * mx


for ident in CAM:
    lista = filas[ident]
    if not lista:
        continue
    largo_b = len(lista[0][0])
    nbits = largo_b * 8
    # perfil de bits
    cambios = [0] * nbits
    for (a, _), (b, _) in zip(lista, lista[1:]):
        x = int.from_bytes(a, "big") ^ int.from_bytes(b, "big")
        for bit in range(nbits):
            cambios[bit] += x >> (nbits - 1 - bit) & 1
    perfil = ""
    for bit in range(nbits):
        f = cambios[bit] / (len(lista) - 1)
        perfil += "." if f == 0 else ("C" if f > 0.95 else str(min(9, int(f * 10))))
        perfil += " " if bit % 8 == 7 else ""
    print(f"\n===== {ident:03X} ({len(lista)} tramas) perfil: {perfil}")
    vel = [s["vel"] for _, s in lista]
    print(f"      velocidad del coche en estas tramas: {min(vel):.1f}–{max(vel):.1f} km/h")
    enteros = [int.from_bytes(d, "big") for d, _ in lista]
    for obj in ("vel", "guinada", "acc_x", "acc_y", "volante"):
        ys = [s[obj] for _, s in lista]
        mejores = []
        for pos in range(0, nbits - 8):
            for largo in range(4, 17):
                if pos + largo > nbits - 8:
                    break
                for signo in (False, True):
                    xs = []
                    for v in enteros:
                        c = (v >> (nbits - pos - largo)) & ((1 << largo) - 1)
                        if signo and c >> (largo - 1):
                            c -= 1 << largo
                        xs.append(c)
                    if len(set(xs)) < 5:
                        continue
                    r, esc, off = pearson(xs, ys)
                    if abs(r) > 0.8:
                        mejores.append((abs(r), r, pos, largo, signo, esc, off))
        mejores.sort(reverse=True)
        for _, r, pos, largo, signo, esc, off in mejores[:2]:
            print(f"   {obj:8s} r={r:+.4f}  bits {pos}-{pos + largo - 1}, {largo} bits {'con' if signo else 'sin'} signo"
                  f" | fisico ~ {esc:.6g}*crudo {off:+.5g}")
        if not mejores:
            print(f"   {obj:8s} (nada con |r| > 0.8)")
