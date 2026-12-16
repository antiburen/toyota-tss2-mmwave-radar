#!/usr/bin/env python3
"""Prueba camara.py a varias velocidades y mira cómo responde el radar.

  python3 probar_camara.py                  # 5, 1, 0, 10 y 30 km/h, 15 s cada una
  python3 probar_camara.py 2 0.5 --segundos 20
"""
import argparse
import collections
import threading
import time

import camara
import comun
import diagnostico

ap = argparse.ArgumentParser()
ap.add_argument("velocidades", nargs="*", type=float, default=[5, 1, 0, 10, 30])
ap.add_argument("--segundos", type=float, default=15)
args = ap.parse_args()

bus_diag = comun.abrir_bus("can0")
tp = diagnostico.IsoTpExtendido(bus_diag, 0x750, 0x758, 0x0F, timeout=0.5)
dec = comun.DecodificadorRadar()
CAMARA = {ident for ident, _ in camara.PERIODOS}


def leer_dtc():
    resp = tp.peticion(bytes([0x19, 0x02, 0xFF]))
    if resp is None or resp[0] != 0x59:
        return "sin respuesta"
    c = resp[3:]
    return ", ".join(f"{comun.texto_dtc(*c[i:i + 3])} (0x{c[i + 3]:02X})" for i in range(0, len(c) - 3, 4)) or "ninguno"


def velocidad_radar():
    d = diagnostico.leer_did(tp, 0x1018)[0]
    return f"{int.from_bytes(d[:2], 'big') / 256 - 30:.1f} km/h" if d else "?"


ultimos, estados = {}, []
lock = threading.Lock()
parar = threading.Event()


def vigilar():
    bus = comun.abrir_bus("can1")
    while not parar.is_set():
        m = bus.recv(0.2)
        if m is None or m.arbitration_id in CAMARA:
            continue
        with lock:
            ultimos[m.arbitration_id] = (time.time(), bytes(m.data))
            if m.arbitration_id == comun.ID_ESTADO:
                estados.append(bytes(m.data))
    bus.shutdown()


print("DTC antes:", leer_dtc())
threading.Thread(target=vigilar, daemon=True).start()
bus_cam = comun.abrir_bus("can1")
emu = camara.EmuladorCamara(bus_cam, args.velocidades[0]).arrancar()
try:
    for v in args.velocidades:
        emu.velocidad = v
        with lock:
            estados.clear()
        time.sleep(args.segundos)
        with lock:
            copia, ests = dict(ultimos), list(estados)
        res = collections.Counter()
        for e in ests:
            d = dec.estado(e)
            if d:
                res[comun.ESTADOS_RADAR.get(d["RADAR_STATUS"], d["RADAR_STATUS"])] += 1
        pistas = sorted(dec.pistas(copia, time.time()), key=lambda p: p["distancia"])
        print(f"\n{v:5.1f} km/h · el radar lee {velocidad_radar()} · estado {dict(res)} · pistas {len(pistas)}"
              f" · DTC {leer_dtc()}")
        for p in pistas[:6]:
            print(f"      #{p['indice']:2d} {p['distancia']:6.2f} m  lat {p['lateral']:+5.2f} m  "
                  f"vel {p['velocidad']:+6.2f} m/s  punt {p['puntuacion']}")
finally:
    emu.parar()
    print(f"\nTramas de cámara enviadas: {emu.enviadas} (fallos {emu.fallos})")
    time.sleep(1)
    parar.set()
    bus_cam.shutdown()
    print("DTC después:", leer_dtc())
    bus_diag.shutdown()
