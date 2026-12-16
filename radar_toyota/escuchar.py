#!/usr/bin/env python3
"""Escucha los buses CAN del radar, lo guarda todo y muestra un resumen en pantalla.

Solo escucha: no envía nada al radar.

  python3 escuchar.py                  # can0 y can1 hasta pulsar Ctrl+C
  python3 escuchar.py --segundos 60    # se para solo al cabo de 60 s

Deja en la carpeta registros/ dos ficheros:
  escucha_FECHA.log          todas las tramas (formato candump -L, se reproduce con canplayer)
  escucha_FECHA.resumen.txt  la lista de identificadores de cada canal
"""
import argparse
import collections
import sys
import threading
import time

import can

import comun


class Recogida:
    """Todo lo recibido, por canal e identificador."""

    def __init__(self, canales):
        self.lock = threading.Lock()
        self.canales = canales
        self.ids = {c: {} for c in canales}
        self.errores = collections.Counter()
        self.fallos = collections.Counter()
        self.total = collections.Counter()

    def anotar(self, canal, msg, t):
        with self.lock:
            if msg.is_error_frame:
                self.errores[canal] += 1
                return
            self.total[canal] += 1
            e = self.ids[canal].get(msg.arbitration_id)
            if e is None:
                e = {"n": 0, "primero": t, "tiempos": collections.deque(maxlen=400), "longitudes": set()}
                self.ids[canal][msg.arbitration_id] = e
            e["n"] += 1
            e["ultimo"] = t
            e["datos"] = bytes(msg.data)
            e["tiempos"].append(t)
            e["longitudes"].add(len(msg.data))

    def anotar_fallo(self, canal):
        with self.lock:
            self.fallos[canal] += 1

    def foto(self):
        with self.lock:
            return {c: {i: dict(e, tiempos=list(e["tiempos"])) for i, e in d.items()} for c, d in self.ids.items()}


def leer(bus, canal, recogida, registro, parar):
    while not parar.is_set():
        try:
            msg = bus.recv(timeout=0.2)
        except can.CanError:
            recogida.anotar_fallo(canal)
            time.sleep(0.2)
            continue
        if msg is None:
            continue
        t = time.time()
        recogida.anotar(canal, msg, t)
        if not msg.is_error_frame:
            registro.escribir(comun.linea_candump(msg, canal, t))


def frecuencia(tiempos, ahora, ventana=2.0):
    return sum(1 for x in tiempos if ahora - x <= ventana) / ventana


def componer(recogida, dec, inicio, ruta, max_ids, final=False):
    ahora = time.time()
    foto = recogida.foto()
    lineas = []
    if not final:
        lineas.append(f"Escuchando desde hace {ahora - inicio:.0f} s  ·  registro: {ruta}  ·  Ctrl+C para parar")
    for canal in recogida.canales:
        ids = foto[canal]
        lineas.append("")
        lineas.append(f"== {canal}: {len(ids)} identificadores, {recogida.total[canal]} tramas, "
                      f"{recogida.errores[canal]} tramas de error, {recogida.fallos[canal]} fallos de lectura ==")
        if not ids:
            lineas.append("   (nada recibido)")
            continue
        lineas.append("   ID     tramas      Hz  long  últimos datos             nombre")
        orden = sorted(ids.items())
        for ident, e in orden[:max_ids]:
            hz = frecuencia(e["tiempos"], ahora) if not final else e["n"] / max(e["ultimo"] - e["primero"], 1e-3)
            callado = "  (callado)" if not final and ahora - e["ultimo"] > 2 else ""
            longitudes = "/".join(str(x) for x in sorted(e["longitudes"]))
            lineas.append(f"   {ident:03X}  {e['n']:8d}  {hz:6.1f}  {longitudes:>4}  "
                          f"{e['datos'].hex(' ').upper():<24}  {dec.nombre(ident)}{callado}")
        if len(orden) > max_ids:
            lineas.append(f"   … y {len(orden) - max_ids} identificadores más (están en el registro)")

        if comun.ID_ESTADO in ids:
            est = dec.estado(ids[comun.ID_ESTADO]["datos"])
            if est:
                lineas.append(f"   Estado del radar (0x123): {comun.ESTADOS_RADAR.get(est['RADAR_STATUS'], est['RADAR_STATUS'])}"
                              f" · pre-fallo: {comun.PREFALLO.get(est['RADAR_PRE_FAULT'], est['RADAR_PRE_FAULT'])}"
                              f" · contador de invalidez: {est['INVALID_COUNTER']}")

        ultimos = {i: (e["ultimo"], e["datos"]) for i, e in ids.items()}
        referencia = ahora if not final else max(x["ultimo"] for x in ids.values())
        pistas = dec.pistas(ultimos, referencia)
        if any(i in ids for _, a, _b in comun.BLOQUES_PISTAS for i in a):
            lineas.append(f"   Pistas válidas ahora: {len(pistas)}")
            for p in sorted(pistas, key=lambda p: p["distancia"]):
                lineas.append(f"     {p['bloque']} #{p['indice']:2d}: {p['distancia']:7.2f} m  lateral {p['lateral']:+6.2f} m  "
                              f"vel. rel. {p['velocidad']:+6.2f} m/s  puntuación {p['puntuacion']}")
    return lineas


def main(argv=None):
    ap = argparse.ArgumentParser(description="Escucha los buses CAN del radar (solo lectura).")
    ap.add_argument("--canales", default="can0,can1", help="canales separados por comas (por defecto can0,can1)")
    ap.add_argument("--interfaz", default="socketcan", help="interfaz de python-can (por defecto socketcan)")
    ap.add_argument("--segundos", type=float, default=0, help="parar solo al cabo de N segundos (0 = hasta Ctrl+C)")
    ap.add_argument("--max-ids", type=int, default=40, help="identificadores que se muestran por canal")
    ap.add_argument("--sin-pantalla", action="store_true", help="no refrescar la pantalla; solo el resumen final")
    args = ap.parse_args(argv)

    canales = [c.strip() for c in args.canales.split(",") if c.strip()]
    dec = comun.DecodificadorRadar()
    ruta = comun.ruta_registro("escucha")
    registro = comun.Registro(ruta)
    recogida = Recogida(canales)
    parar = threading.Event()

    buses = []
    try:
        for c in canales:
            buses.append(comun.abrir_bus(c, args.interfaz))
    except Exception as exc:
        print(f"No se pudo abrir {c}: {exc}")
        print("¿Has ejecutado ./arrancar_can.sh? Comprueba con: ip -details link show " + c)
        for b in buses:
            b.shutdown()
        registro.cerrar()
        return 1

    hilos = [threading.Thread(target=leer, args=(b, c, recogida, registro, parar), daemon=True)
             for b, c in zip(buses, canales)]
    for h in hilos:
        h.start()

    inicio = time.time()
    pantalla = sys.stdout.isatty() and not args.sin_pantalla
    try:
        while not parar.is_set():
            time.sleep(1.0)
            if pantalla:
                print("\033[2J\033[H" + "\n".join(componer(recogida, dec, inicio, ruta, args.max_ids)), flush=True)
            if args.segundos and time.time() - inicio >= args.segundos:
                break
    except KeyboardInterrupt:
        pass
    finally:
        parar.set()
        for h in hilos:
            h.join(timeout=1)
        for b in buses:
            b.shutdown()
        registro.cerrar()

    duracion = time.time() - inicio
    resumen = [f"Escucha de {duracion:.0f} s en {', '.join(canales)} · {time.strftime('%Y-%m-%d %H:%M:%S')}"]
    resumen += componer(recogida, dec, inicio, ruta, max_ids=10_000, final=True)
    ruta_resumen = ruta[:-4] + ".resumen.txt"
    with open(ruta_resumen, "w") as f:
        f.write("\n".join(resumen) + "\n")
    print("\n".join(resumen))
    print(f"\nTramas guardadas en: {ruta}")
    print(f"Resumen guardado en: {ruta_resumen}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
