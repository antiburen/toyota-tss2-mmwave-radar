#!/usr/bin/env python3
"""Emula la cámara delantera en el bus privado (can1) para que el radar funcione en el banco.

Genera los 15 mensajes de la cámara de un Corolla británico (los que tiene que oír el radar),
con el coche yendo recto, sin acelerar y a la velocidad que se elija.

  python3 camara.py                 # 0 km/h (radar quieto), hasta Ctrl+C
  python3 camara.py --velocidad 10
  python3 camara.py --velocidad 0 --segundos 30

También se puede usar desde otro script: EmuladorCamara(bus).arrancar() / .parar() / .velocidad = 10
Origen de las plantillas: commaCarSegments, dispositivo 7277bddf4748e615 (VIN SB1Z93BE…). Ver LEEME.md.
"""
import argparse
import threading
import time

import can

import comun

# Plantillas (sin el checksum, que se calcula al enviar). Valores típicos de la cámara británica.
P_128 = bytes.fromhex("06C0A00008")        # aceleraciones de crucero (bits 0-8 longitudinal, 11-26 lateral)
P_130 = bytes.fromhex("000000000000")
P_160 = bytes.fromhex("0000088401319C")    # no sigue a nada del coche: se manda fijo
P_440 = bytes.fromhex("FF01633D000000")
P_441 = bytes.fromhex("7FFF7FFF000000")
CUERPO_24X = bytes.fromhex("00100100100100")  # 0x240-0x247, tras el byte del contador
CUERPO_248 = bytes.fromhex("00010000000000")

# (id, periodo en ms)
PERIODOS = [(0x128, 32), (0x160, 64), (0x161, 64), *((i, 50) for i in range(0x240, 0x249)),
            (0x130, 1000), (0x440, 500), (0x441, 500)]


def con_checksum(ident, cuerpo):
    datos = bytearray(cuerpo) + b"\x00"
    datos[-1] = comun.toyota_checksum(ident, datos)
    return bytes(datos)


def trama_161(velocidad_kmh, volante=0):
    """0x161: bytes 1-2 velocidad (valor/256 - 30 km/h), byte 3 volante (0 = recto)."""
    crudo = max(0, min(0xFFFF, round((velocidad_kmh + 30) * 256)))
    cuerpo = bytes([0x80, crudo >> 8, crudo & 0xFF, volante & 0xFF, 0x00, 0x08])
    return con_checksum(0x161, cuerpo)


class EmuladorCamara:
    def __init__(self, bus, velocidad=0.0):
        self.bus = bus
        self.velocidad = velocidad
        self.enviadas = 0
        self.fallos = 0
        self._parar = threading.Event()
        self._hilo = None
        self._contador = {}

    def _trama(self, ident):
        if ident == 0x161:
            return trama_161(self.velocidad)
        if 0x240 <= ident <= 0x248:
            c = self._contador.get(ident, 0) % 7 + 1          # 1..7, en los 3 bits altos del byte 0
            self._contador[ident] = c
            if ident == 0x248:
                return bytes([c << 5 | 0x0C]) + CUERPO_248
            return bytes([c << 5]) + CUERPO_24X
        plantilla = {0x128: P_128, 0x130: P_130, 0x160: P_160, 0x440: P_440, 0x441: P_441}[ident]
        return con_checksum(ident, plantilla)

    def _bucle(self):
        inicio = time.monotonic()
        proximo = {ident: inicio for ident, _ in PERIODOS}
        while not self._parar.is_set():
            ahora = time.monotonic()
            for ident, periodo in PERIODOS:
                if ahora >= proximo[ident]:
                    try:
                        self.bus.send(can.Message(arbitration_id=ident, data=self._trama(ident),
                                                  is_extended_id=False), timeout=0.01)
                        self.enviadas += 1
                    except can.CanError:
                        self.fallos += 1
                    proximo[ident] += periodo / 1000
                    if proximo[ident] < ahora:          # si nos hemos retrasado mucho, no recuperar a ráfagas
                        proximo[ident] = ahora + periodo / 1000
            time.sleep(max(0.0, min(proximo.values()) - time.monotonic()))

    def arrancar(self):
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()
        return self

    def parar(self):
        self._parar.set()
        if self._hilo:
            self._hilo.join(timeout=1)


def main():
    ap = argparse.ArgumentParser(description="Emula la cámara delantera en el bus privado del radar.")
    ap.add_argument("--canal", default="can1", help="bus privado radar-cámara (por defecto can1)")
    ap.add_argument("--velocidad", type=float, default=0.0, help="velocidad simulada en km/h (por defecto 0: radar quieto)")
    ap.add_argument("--segundos", type=float, default=0, help="parar solo al cabo de N segundos (0 = Ctrl+C)")
    args = ap.parse_args()
    bus = comun.abrir_bus(args.canal)
    emu = EmuladorCamara(bus, args.velocidad).arrancar()
    print(f"Emulando la cámara en {args.canal} a {args.velocidad} km/h. Ctrl+C para parar.")
    inicio = time.time()
    try:
        while not args.segundos or time.time() - inicio < args.segundos:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    emu.parar()
    bus.shutdown()
    print(f"Tramas enviadas: {emu.enviadas} (fallos {emu.fallos})")


if __name__ == "__main__":
    main()
