"""Como reproducir_y_vigilar.py, pero vigila todo lo que NO se reproduce (para ver ids nuevos del radar)
y lee los DTC también durante la reproducción.

Uso: python3 reproducir_y_vigilar2.py <fichero_canplayer> [segundos]
"""
import collections
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402
import diagnostico  # noqa: E402

FICHERO = sys.argv[1]
SEGUNDOS = float(sys.argv[2]) if len(sys.argv) > 2 else 60
REPRODUCIDOS = {int(l.split()[2].split("#")[0], 16) for l in open(FICHERO) if "#" in l}
FLAGS = [0x1001, 0x1002, 0x1003, 0x1004, 0x1005, 0x1006, 0x100F, 0x1010, 0x1011, 0x1012, 0x1013, 0x1014, 0x1015]

bus_diag = comun.abrir_bus("can0")
tp = diagnostico.IsoTpExtendido(bus_diag, 0x750, 0x758, 0x0F, timeout=0.5)
dec = comun.DecodificadorRadar()


def leer_dtc():
    resp = tp.peticion(bytes([0x19, 0x02, 0xFF]))
    if resp is None or resp[0] != 0x59:
        return f"sin respuesta válida ({resp.hex(' ') if resp else None})"
    c = resp[3:]
    return ", ".join(f"{comun.texto_dtc(*c[i:i + 3])} (0x{c[i + 3]:02X})" for i in range(0, len(c) - 3, 4)) or "ninguno"


def leer(d):
    return (diagnostico.leer_did(tp, d)[0] or b"").hex(" ").upper()


ultimos, estados, vistos = {}, [], collections.Counter()
lock = threading.Lock()
parar = threading.Event()


def vigilar():
    bus = comun.abrir_bus("can1")
    while not parar.is_set():
        m = bus.recv(0.2)
        if m is None or m.arbitration_id in REPRODUCIDOS:
            continue
        with lock:
            vistos[m.arbitration_id] += 1
            ultimos[m.arbitration_id] = (time.time(), bytes(m.data))
            if m.arbitration_id == comun.ID_ESTADO:
                estados.append(bytes(m.data))
    bus.shutdown()


print("Reproduce:", " ".join(f"{i:03X}" for i in sorted(REPRODUCIDOS)))
print("DTC antes:", leer_dtc())
flags0 = {d: leer(d) for d in FLAGS}
h = threading.Thread(target=vigilar, daemon=True)
h.start()
time.sleep(3)
with lock:
    base = set(vistos)
    vistos.clear()
reproductor = subprocess.Popen(["canplayer", "-I", FICHERO, "-l", "i"])
inicio = time.time()
try:
    while time.time() - inicio < SEGUNDOS:
        time.sleep(5)
        with lock:
            copia, ests = dict(ultimos), list(estados)
            estados.clear()
            nuevos = {f"{i:03X}": n for i, n in vistos.items() if i not in base}
            ultimos_nuevos = {f"{i:03X}": ultimos[i][1].hex().upper() for i in vistos if i not in base}
        res = collections.Counter()
        for e in ests:
            d = dec.estado(e)
            if d:
                res[(comun.ESTADOS_RADAR.get(d["RADAR_STATUS"], d["RADAR_STATUS"]), d["INVALID_COUNTER"])] += 1
        pistas = dec.pistas(copia, time.time())
        flags = {f"{d:04X}": v for d in FLAGS if (v := leer(d)) != flags0[d]}
        print(f"t={time.time() - inicio:4.0f} s · estado {dict(res)} · pistas {len(pistas)} · vel {leer(0x1018)}"
              f" · flags cambiados {flags or '-'}")
        if nuevos:
            print(f"      ids NUEVOS del radar: {nuevos} · últimos datos {ultimos_nuevos}")
        for p in sorted(pistas, key=lambda p: p["distancia"])[:5]:
            print(f"      #{p['indice']:2d} {p['distancia']:6.2f} m  lat {p['lateral']:+5.2f} m  "
                  f"vel {p['velocidad']:+6.2f} m/s  punt {p['puntuacion']}")
        if abs(time.time() - inicio - SEGUNDOS / 2) < 3:
            print("      DTC durante:", leer_dtc())
finally:
    reproductor.terminate()
    reproductor.wait(3)
    time.sleep(1)
    parar.set()
    h.join(1)
print("\nDTC después:", leer_dtc())
bus_diag.shutdown()
