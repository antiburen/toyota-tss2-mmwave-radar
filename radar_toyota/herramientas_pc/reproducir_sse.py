"""Servidor mínimo para probar pantalla.html sin la Raspberry: reproduce una grabación .sse.gz a su ritmo.

  python -I reproducir_sse.py HTML GRABACION.sse.gz [--puerto 8099] [--desde HH:MM:SS] [--hasta HH:MM:SS]

Rutas: /            pantalla.html (se vuelve a leer en cada petición)
       /datos       la grabación como Server-Sent Events, respetando el campo "t" (vuelve a empezar al acabar)
       /velocidad?v=5   devuelve {"velocidad": 5}
       /saltar?h=HH:MM:SS   salta a esa hora de la grabación (para todos los clientes)
"""
import argparse
import gzip
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


def hms(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


class Reproductor:
    def __init__(self, ruta, desde=None, hasta=None):
        self.marcos = []   # (t, línea "data: ...")
        for l in gzip.open(ruta, "rt", encoding="utf-8"):
            if l.startswith("data: "):
                t = json.loads(l[6:])["t"]
                if hasta and hms(t) > hasta:
                    break
                self.marcos.append((t, l.strip()))
        self.cond = threading.Condition()
        self.actual = None
        self.n = 0
        self.saltar(desde)
        threading.Thread(target=self._bucle, daemon=True).start()

    def saltar(self, h):
        k = 0
        if h:
            k = next((i for i, (t, _) in enumerate(self.marcos) if hms(t) >= h), 0)
        self._k = k
        self._t0 = time.monotonic() - 0.0
        self._g0 = self.marcos[k][0]

    def _bucle(self):
        while True:
            if self._k >= len(self.marcos):
                self.saltar(None)
            t, linea = self.marcos[self._k]
            espera = (t - self._g0) - (time.monotonic() - self._t0)
            if espera > 0:
                time.sleep(min(espera, 0.5))
                continue
            with self.cond:
                self.actual = linea
                self.n += 1
                self.cond.notify_all()
            self._k += 1

    def esperar(self, ultimo):
        with self.cond:
            self.cond.wait_for(lambda: self.n != ultimo, timeout=1.0)
            return self.n, self.actual


def crear_manejador(html, rep):
    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, formato, *args):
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
            q = parse_qs(url.query)
            if url.path in ("/", "/index.html"):
                with open(html, "rb") as f:
                    self._responder(200, "text/html; charset=utf-8", f.read())
            elif url.path == "/velocidad":
                try:
                    v = float(q["v"][0])
                    self._responder(200, "application/json", json.dumps({"velocidad": v}).encode())
                except (KeyError, ValueError):
                    self._responder(400, "text/plain; charset=utf-8", b"usa /velocidad?v=<km/h>")
            elif url.path == "/saltar":
                rep.saltar(q.get("h", [None])[0])
                self._responder(200, "application/json", json.dumps({"saltar": q.get("h", [None])[0]}).encode())
            elif url.path == "/datos":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                n = -1
                try:
                    while True:
                        n2, linea = rep.esperar(n)
                        if n2 == n or linea is None:
                            continue
                        n = n2
                        self.wfile.write((linea + "\n\n").encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass
            else:
                self._responder(404, "text/plain; charset=utf-8", b"no existe")

    return Manejador


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    ap.add_argument("grabacion")
    ap.add_argument("--puerto", type=int, default=8099)
    ap.add_argument("--desde")
    ap.add_argument("--hasta")
    a = ap.parse_args()
    rep = Reproductor(a.grabacion, a.desde, a.hasta)
    print(f"{len(rep.marcos)} marcos, {hms(rep.marcos[0][0])}–{hms(rep.marcos[-1][0])}; http://localhost:{a.puerto}", flush=True)
    srv = ThreadingHTTPServer(("127.0.0.1", a.puerto), crear_manejador(a.html, rep))
    srv.daemon_threads = True
    srv.serve_forever()


if __name__ == "__main__":
    main()
