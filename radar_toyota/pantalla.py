#!/usr/bin/env python3
"""Pantalla de radar en el navegador.

Emula la cámara en can1 (para que el radar mida), lee sus pistas y las sirve en una página web:

  python3 pantalla.py                    # http://<ip de la raspberry>:8080
  python3 pantalla.py --puerto 8000 --velocidad 0

Rutas: /            la pantalla (pantalla.html)
       /datos       flujo de datos en vivo (Server-Sent Events, JSON a 20 Hz)
       /velocidad?v=5  cambia la velocidad que la cámara emulada le dice al radar
"""
import argparse
import json
import math
import os
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import camara
import comun

AQUI = os.path.dirname(os.path.abspath(__file__))
CAMARA = {ident for ident, _ in camara.PERIODOS}
ULTIMO_ID_CICLO = 0x19F  # última pista B de cada ciclo: cuando llega, el ciclo está completo
# Fuera de su «carril» (±1,5 m del eje) el radar marca las pistas como no válidas aunque sean una persona andando
# (prueba de campo 2026-11-06), y también una persona parada a un lado. Se mandan todas (con "ok": False) y la
# página elige cuáles enseñar según su velocidad: las quietas incluyen matorrales y rebotes del suelo.
MIN_V_NO_VALIDA = 0.0


class Radar:
    """Guarda lo último que ha dicho el radar y avisa cuando se completa un ciclo de pistas."""

    def __init__(self, canal):
        self.dec = comun.DecodificadorRadar()
        self.bus = comun.abrir_bus(canal)
        self.cond = threading.Condition()
        self.ultimos = {}
        self.t_estado = 0.0
        self.estado = None
        self.ciclo = 0
        self._parar = threading.Event()
        threading.Thread(target=self._leer, daemon=True).start()

    def _leer(self):
        while not self._parar.is_set():
            m = self.bus.recv(0.2)
            if m is None or m.arbitration_id in CAMARA:
                continue
            ahora = time.time()
            with self.cond:
                self.ultimos[m.arbitration_id] = (ahora, bytes(m.data))
                if m.arbitration_id == comun.ID_ESTADO:
                    self.estado = self.dec.estado(m.data)
                    self.t_estado = ahora
                elif m.arbitration_id == ULTIMO_ID_CICLO:
                    self.ciclo += 1
                    self.cond.notify_all()

    def foto(self, velocidad):
        ahora = time.time()
        with self.cond:
            ultimos = dict(self.ultimos)
            estado, t_estado, ciclo = self.estado, self.t_estado, self.ciclo
        pistas = []
        for p in self.dec.pistas(ultimos, ahora, moviles_no_validas=MIN_V_NO_VALIDA):
            x, y = p["distancia"], p["lateral"]  # y positivo = izquierda
            pistas.append({
                "i": p["indice"], "x": round(x, 2), "y": round(y, 2), "v": round(p["velocidad"], 2),
                "a": None if p["aceleracion"] is None else round(p["aceleracion"], 2),
                "p": p["puntuacion"], "n": p["nueva"], "ok": p["op"],
                "r": round(math.hypot(x, y), 2), "ang": round(math.degrees(math.atan2(y, x)), 1),
            })
        return {
            "t": ahora, "ciclo": ciclo, "vivo": ahora - t_estado < 1.0, "velocidad": velocidad,
            "estado": comun.ESTADOS_RADAR.get(estado["RADAR_STATUS"], "?") if estado else None,
            "prefallo": comun.PREFALLO.get(estado["RADAR_PRE_FAULT"], "?") if estado else None,
            "invalidez": estado["INVALID_COUNTER"] if estado else None,
            "pistas": pistas,
        }

    def esperar_ciclo(self, ultimo, timeout=0.5):
        with self.cond:
            self.cond.wait_for(lambda: self.ciclo != ultimo, timeout=timeout)
            return self.ciclo

    def cerrar(self):
        self._parar.set()
        self.bus.shutdown()


def crear_manejador(radar, emu):
    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, formato, *args):  # sin una línea por petición
            pass

        def _responder(self, codigo, tipo, cuerpo):
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                with open(os.path.join(AQUI, "pantalla.html"), "rb") as f:
                    self._responder(200, "text/html; charset=utf-8", f.read())
            elif url.path == "/velocidad":
                try:
                    emu.velocidad = max(0.0, min(200.0, float(parse_qs(url.query)["v"][0])))
                    self._responder(200, "application/json", json.dumps({"velocidad": emu.velocidad}).encode())
                except (KeyError, ValueError):
                    self._responder(400, "text/plain; charset=utf-8", b"usa /velocidad?v=<km/h>")
            elif url.path == "/datos":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                ciclo = -1
                try:
                    while True:
                        ciclo = radar.esperar_ciclo(ciclo)
                        datos = json.dumps(radar.foto(emu.velocidad), separators=(",", ":"))
                        self.wfile.write(f"data: {datos}\n\n".encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self._responder(404, "text/plain; charset=utf-8", b"no existe")

    return Manejador


def main():
    ap = argparse.ArgumentParser(description="Pantalla de radar en el navegador.")
    ap.add_argument("--puerto", type=int, default=8080)
    ap.add_argument("--canal", default="can1", help="bus privado radar-cámara (por defecto can1)")
    ap.add_argument("--velocidad", type=float, default=0.0, help="velocidad que se le dice al radar (km/h)")
    ap.add_argument("--sin-camara", action="store_true", help="no emular la cámara (si ya lo hace otro programa)")
    args = ap.parse_args()

    radar = Radar(args.canal)
    bus_cam = None
    if args.sin_camara:
        emu = camara.EmuladorCamara(None, args.velocidad)  # solo guarda la velocidad para mostrarla
    else:
        bus_cam = comun.abrir_bus(args.canal)
        emu = camara.EmuladorCamara(bus_cam, args.velocidad).arrancar()

    servidor = ThreadingHTTPServer(("0.0.0.0", args.puerto), crear_manejador(radar, emu))
    servidor.daemon_threads = True

    def al_parar(*_):  # systemctl stop manda SIGTERM: parar igual que con Ctrl+C
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, al_parar)
    print(f"Pantalla de radar en http://<ip de la raspberry>:{args.puerto}  (Ctrl+C para parar)", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
        emu.parar()
        radar.cerrar()
        if bus_cam:
            bus_cam.shutdown()


if __name__ == "__main__":
    main()
