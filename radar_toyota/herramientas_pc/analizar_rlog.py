"""Extrae las tramas CAN de rlogs de openpilot y resume el bus 1 (privado radar-cámara).

Uso: python -I analizar_rlog.py <carpeta_cereal> <salida.csv> rlog1.bz2 [rlog2.bz2 ...]
Escribe un CSV (t, fichero, bus, id, datos) con TODAS las tramas del bus 1 y un resumen por pantalla.
"""
import bz2
import zstandard
import collections
import os
import sys

import capnp

capnp.remove_import_hook()
cereal = os.path.abspath(sys.argv[1])
log = capnp.load(os.path.join(cereal, "log.capnp"), imports=[cereal])
salida = sys.argv[2]
ficheros = sys.argv[3:]

# Lo que emite nuestro radar en el banco (bus privado), más su respuesta UDS.
DEL_RADAR = ({0x123} | set(range(0x180, 0x1A0)) | set(range(0x1A0, 0x1A4)) | set(range(0x1B4, 0x1BC))
             | set(range(0x3D0, 0x3D4)) | {0x450, 0x758})

with open(salida, "w") as csv:
    csv.write("t,fichero,bus,id,datos\n")
    for ruta in ficheros:
        nombre = os.path.basename(ruta).split(".")[0]
        with open(ruta, "rb") as f:
            raw = f.read()
            datos = zstandard.ZstdDecompressor().stream_reader(__import__("io").BytesIO(raw)).read() if ruta.endswith(".zst") else bz2.decompress(raw)
        stats = collections.defaultdict(lambda: {"n": 0, "t0": None, "t1": None, "valores": collections.Counter()})
        buses = collections.Counter()
        t_ini = None
        for ev in log.Event.read_multiple_bytes(datos):
            if ev.which() != "can":
                continue
            t = ev.logMonoTime / 1e9
            t_ini = t if t_ini is None else t_ini
            for m in ev.can:
                buses[m.src] += 1
                if m.src != 1:
                    continue
                d = bytes(m.dat)
                s = stats[m.address]
                s["n"] += 1
                s["t0"] = t if s["t0"] is None else s["t0"]
                s["t1"] = t
                s["valores"][d.hex().upper()] += 1
                csv.write(f"{t - t_ini:.6f},{nombre},{m.src},{m.address:03X},{d.hex().upper()}\n")
        print(f"\n===== {nombre} =====")
        print("Tramas por bus:", dict(sorted(buses.items())))
        print(f"Bus 1: {len(stats)} identificadores")
        print("   ID     n      Hz  distintos  de quién     ejemplo (más frecuente)")
        for ident in sorted(stats):
            s = stats[ident]
            dur = max(s["t1"] - s["t0"], 1e-6)
            hz = (s["n"] - 1) / dur if s["n"] > 1 else 0
            quien = "radar" if ident in DEL_RADAR else "OTRO"
            ej = s["valores"].most_common(1)[0][0]
            print(f"  {ident:03X} {s['n']:6d} {hz:7.1f} {len(s['valores']):9d}  {quien:10s}  {ej}")
