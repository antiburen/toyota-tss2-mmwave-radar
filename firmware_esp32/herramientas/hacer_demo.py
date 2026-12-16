#!/usr/bin/env python3
"""Saca de un candump el tramo que reproduce el modo demostración del firmware (main/demo_radar.bin).

Solo guarda lo que el radar manda por el bus privado y usa la pantalla: el estado (0x123) y las pistas
(0x180-0x19F). Por defecto, 40 s de la sesión del trípode (2026-11-06, 12:17:27, personas andando por los lados).

  python -I hacer_demo.py
  python -I hacer_demo.py CANDUMP.log.gz HH:MM:SS HH:MM:SS [salida.bin]   (horas del día de la grabación)

Formato (little endian): "RDM1", número de tramas (u32) y, por cada trama, los ms desde la anterior (u16),
el id (u16), la longitud (u8) y los datos.
"""
import gzip
import os
import struct
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
POR_DEFECTO = (os.path.join(RAIZ, "radar_toyota", "registros", "campo_20261106_tripode",
                            "campo_20261106_115427.log.gz"), "12:17:27", "12:18:07",
               os.path.join(os.path.dirname(AQUI), "main", "demo_radar.bin"))


def main():
    if len(sys.argv) == 1:
        ruta, desde, hasta, salida = POR_DEFECTO
    elif len(sys.argv) in (4, 5):
        ruta, desde, hasta = sys.argv[1:4]
        salida = sys.argv[4] if len(sys.argv) == 5 else POR_DEFECTO[3]
    else:
        sys.exit(__doc__)
    with gzip.open(ruta, "rt") as f:  # el día sale de la primera trama, como en candump_a_sse.py
        dia = time.strftime("%Y-%m-%d", time.localtime(float(f.readline().split()[0][1:-1])))
    ini, fin = (time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S")) for h in (desde, hasta))
    tramas = []
    with gzip.open(ruta, "rt") as f:
        for linea in f:
            try:
                ts, canal, trama = linea.split()
                ident, datos = trama.split("#")
            except ValueError:
                continue
            t = float(ts[1:-1])
            if t < ini:
                continue
            if t > fin:
                break
            ident = int(ident, 16)
            if canal == "can1" and (ident == 0x123 or 0x180 <= ident <= 0x19F):
                tramas.append((t, ident, bytes.fromhex(datos)))
    # empezar por un ciclo entero (justo después de una 0x19F)
    primero = next(k for k, (_, i, _) in enumerate(tramas) if i == 0x19F) + 1
    tramas = tramas[primero:]
    cuerpo = bytearray()
    anterior = round(tramas[0][0] * 1000)
    for t, ident, datos in tramas:
        ms = round(t * 1000)
        cuerpo += struct.pack("<HHB", ms - anterior, ident, len(datos)) + datos
        anterior = ms
    with open(salida, "wb") as f:
        f.write(b"RDM1" + struct.pack("<I", len(tramas)) + cuerpo)
    duracion = tramas[-1][0] - tramas[0][0]
    print(f"{salida}: {len(tramas)} tramas, {duracion:.1f} s, {8 + len(cuerpo)} bytes")


if __name__ == "__main__":
    main()
