#!/usr/bin/env python3
"""EXPERIMENTAL: manda al radar mensajes de «coche» para intentar que dé pistas.

Solo para el banco, con el radar suelto. No lo conectes nunca a un coche de verdad.

Primero escucha unos segundos sin enviar nada (para saber qué emite el radar por su cuenta),
después empieza a enviar y muestra qué cambia: estado del radar, pistas válidas e
identificadores nuevos.

Qué puede enviar:
  · Velocidad del coche (0xB4 SPEED y 0xAA WHEEL_SPEEDS, formato Toyota de opendbc),
    constante, al bus del coche, al privado o a los dos.
  · --plantilla-tssp: los mensajes fijos con los que se despierta el radar TSS-P
    (los de la antigua DSU, sacados de openpilot). En el TSS2 no hay DSU: es solo una prueba.

  python3 despertar.py                                  # 10 km/h por el bus del coche
  python3 despertar.py --velocidad 5 --velocidad-en ambos
  python3 despertar.py --velocidad-en ninguno --plantilla-tssp
  python3 despertar.py --velocidad 10 --plantilla-tssp --segundos 60
"""
import argparse
import sys
import threading
import time

import can
import cantools

import comun
from escuchar import Recogida, componer, leer

# Mensajes fijos de la DSU del TSS-P: (id, bus 0 = coche / 1 = radar, cada cuántos ciclos de 10 ms, datos).
# Origen: STATIC_DSU_MSGS de openpilot, tal como los usa SamSkjord/toyota-radar-driver.
PLANTILLA_TSSP = [
    (0x141, 1, 2, "00 00 00 46"),
    (0x128, 1, 3, "F4 01 90 83 00 37"),
    (0x283, 0, 3, "00 00 00 00 00 00 8C"),
    (0x344, 0, 5, "00 00 01 00 00 00 00 50"),
    (0x160, 1, 7, "00 00 08 12 01 31 9C 51"),
    (0x161, 1, 7, "00 1E 00 00 00 80 07"),
    (0x365, 0, 20, "00 00 00 80 FC 00 08"),
    (0x366, 0, 20, "00 72 07 FF 09 FE 00"),
    (0x4CB, 0, 100, "0C 00 00 00 00 00 00 00"),
]
ID_ACC_CONTROL = 0x343


def trama_acc_control():
    datos = bytearray(bytes.fromhex("00 00 63 C0 00 00 00 00"))
    datos[7] = comun.toyota_checksum(ID_ACC_CONTROL, datos)
    return bytes(datos)


class Emisor:
    def __init__(self, bus_coche, bus_radar, velocidad, velocidad_en, plantilla):
        self.bus = {0: bus_coche, 1: bus_radar}
        self.velocidad = velocidad
        self.velocidad_en = velocidad_en
        self.plantilla = [(i, b, paso, bytes.fromhex(d)) for i, b, paso, d in PLANTILLA_TSSP] if plantilla else []
        self.enviadas = 0
        self.fallos = 0
        db = cantools.database.load_file(comun.RUTA_DBC_COCHE, strict=False)
        self.m_speed = db.get_message_by_name("SPEED")
        self.m_ruedas = db.get_message_by_name("WHEEL_SPEEDS")

    def _enviar(self, bus, ident, datos):
        try:
            bus.send(can.Message(arbitration_id=ident, data=datos, is_extended_id=False), timeout=0.005)
            self.enviadas += 1
        except can.CanError:
            self.fallos += 1

    def tramas_velocidad(self):
        v = self.velocidad
        speed = bytearray(self.m_speed.encode({"ENCODER": 0, "SPEED": v, "CHECKSUM": 0}))
        speed[7] = comun.toyota_checksum(self.m_speed.frame_id, speed)
        ruedas = self.m_ruedas.encode({"WHEEL_SPEED_FR": v, "WHEEL_SPEED_FL": v,
                                       "WHEEL_SPEED_RR": v, "WHEEL_SPEED_RL": v})
        return [(self.m_speed.frame_id, bytes(speed)), (self.m_ruedas.frame_id, bytes(ruedas))]

    def buses_velocidad(self):
        return {"coche": [0], "radar": [1], "ambos": [0, 1], "ninguno": []}[self.velocidad_en]

    def bucle(self, parar):
        velocidad = self.tramas_velocidad()
        destinos = self.buses_velocidad()
        acc = trama_acc_control()
        ciclo = 0
        siguiente = time.monotonic()
        while not parar.is_set():
            if ciclo % 2 == 0:  # 50 Hz
                for b in destinos:
                    for ident, datos in velocidad:
                        self._enviar(self.bus[b], ident, datos)
            if self.plantilla:
                self._enviar(self.bus[0], ID_ACC_CONTROL, acc)  # 100 Hz
                for ident, b, paso, datos in self.plantilla:
                    if ciclo % paso == 0:
                        self._enviar(self.bus[b], ident, datos)
            ciclo += 1
            siguiente += 0.01
            espera = siguiente - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            else:
                siguiente = time.monotonic()


def main(argv=None):
    ap = argparse.ArgumentParser(description="EXPERIMENTAL: intenta despertar el radar en el banco.")
    ap.add_argument("--coche", default="can0", help="canal del bus del coche (por defecto can0)")
    ap.add_argument("--radar", default="can1", help="canal del bus privado radar-cámara (por defecto can1)")
    ap.add_argument("--interfaz", default="socketcan")
    ap.add_argument("--velocidad", type=float, default=10.0, help="velocidad simulada en km/h (por defecto 10)")
    ap.add_argument("--velocidad-en", choices=["coche", "radar", "ambos", "ninguno"], default="coche",
                    help="por qué bus mandar la velocidad (por defecto coche)")
    ap.add_argument("--plantilla-tssp", action="store_true", help="mandar también los mensajes fijos de la DSU del TSS-P")
    ap.add_argument("--espera", type=float, default=5.0, help="segundos escuchando antes de empezar a enviar")
    ap.add_argument("--segundos", type=float, default=0, help="parar solo al cabo de N segundos (0 = Ctrl+C)")
    args = ap.parse_args(argv)

    canales = [args.coche, args.radar]
    dec = comun.DecodificadorRadar()
    ruta = comun.ruta_registro("despertar")
    registro = comun.Registro(ruta)
    recogida = Recogida(canales)
    parar_lectura = threading.Event()
    parar_envio = threading.Event()

    try:
        bus_coche = comun.abrir_bus(args.coche, args.interfaz)
        bus_radar = comun.abrir_bus(args.radar, args.interfaz)
    except Exception as exc:
        print(f"No se pudieron abrir los canales: {exc}")
        registro.cerrar()
        return 1

    emisor = Emisor(bus_coche, bus_radar, args.velocidad, args.velocidad_en, args.plantilla_tssp)
    lectores = [threading.Thread(target=leer, args=(b, c, recogida, registro, parar_lectura), daemon=True)
                for b, c in ((bus_coche, args.coche), (bus_radar, args.radar))]
    for h in lectores:
        h.start()

    hilo_envio = threading.Thread(target=emisor.bucle, args=(parar_envio,), daemon=True)
    inicio = time.time()
    base = None
    inicio_envio = None
    pantalla = sys.stdout.isatty()
    try:
        while True:
            time.sleep(1.0)
            transcurrido = time.time() - inicio
            if base is None and transcurrido >= args.espera:
                base = {c: set(d) for c, d in recogida.foto().items()}
                inicio_envio = time.time()
                hilo_envio.start()
            foto = recogida.foto()
            lineas = [f"{'ENVIANDO' if base is not None else 'Escuchando sin enviar'} · {transcurrido:.0f} s · "
                      f"tramas enviadas {emisor.enviadas} (fallos {emisor.fallos}) · Ctrl+C para parar",
                      f"velocidad {args.velocidad} km/h por {args.velocidad_en} · plantilla TSS-P: "
                      f"{'sí' if args.plantilla_tssp else 'no'} · registro: {ruta}"]
            ahora = time.time()
            for canal in canales:
                ids = foto[canal]
                lineas.append(f"\n== {canal}: {len(ids)} identificadores, {recogida.errores[canal]} tramas de error ==")
                if base is not None:
                    nuevos = sorted(set(ids) - base[canal])
                    lineas.append("   Nuevos desde que se envía: " + (" ".join(f"{i:03X}" for i in nuevos) or "ninguno"))
                if comun.ID_ESTADO in ids:
                    est = dec.estado(ids[comun.ID_ESTADO]["datos"])
                    if est:
                        lineas.append(f"   Estado: {comun.ESTADOS_RADAR.get(est['RADAR_STATUS'], est['RADAR_STATUS'])}"
                                      f" · pre-fallo: {comun.PREFALLO.get(est['RADAR_PRE_FAULT'], est['RADAR_PRE_FAULT'])}"
                                      f" · contador: {est['INVALID_COUNTER']}")
                pistas = dec.pistas({i: (e["ultimo"], e["datos"]) for i, e in ids.items()}, ahora)
                lineas.append(f"   Pistas válidas: {len(pistas)}")
                for p in sorted(pistas, key=lambda p: p["distancia"])[:8]:
                    lineas.append(f"     #{p['indice']:2d} {p['distancia']:7.2f} m  lat {p['lateral']:+6.2f} m  "
                                  f"vel {p['velocidad']:+6.2f} m/s  punt. {p['puntuacion']}")
            if pantalla:
                print("\033[2J\033[H" + "\n".join(lineas), flush=True)
            if args.segundos and transcurrido >= args.segundos:
                break
    except KeyboardInterrupt:
        pass
    finally:
        parar_envio.set()
        if hilo_envio.is_alive():
            hilo_envio.join(timeout=1)
        parar_lectura.set()
        for h in lectores:
            h.join(timeout=1)
        bus_coche.shutdown()
        bus_radar.shutdown()
        registro.cerrar()

    resumen = [f"Prueba de despertar · velocidad {args.velocidad} km/h por {args.velocidad_en} · "
               f"plantilla TSS-P: {args.plantilla_tssp} · enviadas {emisor.enviadas} (fallos {emisor.fallos})"]
    if inicio_envio is not None:
        resumen.append(f"El envío empezó en la marca de tiempo {inicio_envio:.6f} del registro "
                       f"({inicio_envio - inicio:.0f} s después de arrancar)")
    if base is not None:
        foto = recogida.foto()
        for canal in canales:
            nuevos = sorted(set(foto[canal]) - base[canal])
            resumen.append(f"{canal}: identificadores nuevos tras empezar a enviar: "
                           + (" ".join(f"{i:03X}" for i in nuevos) or "ninguno"))
    resumen += componer(recogida, dec, inicio, ruta, max_ids=10_000, final=True)
    ruta_resumen = ruta[:-4] + ".resumen.txt"
    with open(ruta_resumen, "w") as f:
        f.write("\n".join(resumen) + "\n")
    print("\n".join(resumen))
    print(f"\nTramas guardadas en: {ruta}\nResumen guardado en: {ruta_resumen}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
