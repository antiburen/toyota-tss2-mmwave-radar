#!/usr/bin/env python3
"""Pruebas en el PC de la parte del firmware que no depende del ESP32 (components/protocolo_radar).

Compila herramienta_pc.c con gcc y compara lo que da la biblioteca en C con lo que hacen los scripts de la
Raspberry (radar_toyota/camara.py y comun.py, importados tal cual) y con las grabaciones de campo:

  1. Cámara: las tramas de cada mensaje y la 0x161 a varias velocidades, igual que camara.py.
  2. Cámara: el planificador (qué sale y cuándo) igual que el bucle de camara.py, con un reloj simulado.
  3. Cámara: las tramas que mandó de verdad la Raspberry en el campo (candump) salen del emulador en C.
  4. Redondeo: los números del JSON se escriben como json.dumps(round(x, n)) de Python.
  5. Decodificador: con el candump de cada sesión, el JSON de /datos en los mismos instantes que las
     grabaciones .sse de pantalla.py (mismas pistas, campo a campo).
  6. Diagnóstico UDS contra un radar simulado (respuesta larga, «respuesta pendiente», trama fuera de orden
     y sin respuesta), con los códigos que dio el radar el 2026-11-06.

  python -I probar.py              # todo (tarda 1-2 minutos por las grabaciones)
  python -I probar.py --rapido     # sin la 5
  python -I probar.py --gcc RUTA   # si gcc no está en el PATH ni en la carpeta de w64devkit

Sale con código 0 si todo pasa.
"""
import argparse
import gzip
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import threading
import types
from collections import Counter, defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
FIRMWARE = os.path.dirname(AQUI)
RAIZ = os.path.dirname(FIRMWARE)
RADAR_TOYOTA = os.path.join(RAIZ, "radar_toyota")
REGISTROS = os.path.join(RADAR_TOYOTA, "registros")
BIBLIOTECA = os.path.join(FIRMWARE, "components", "protocolo_radar")
COMPILADO = os.path.join(AQUI, "compilado")

# (candump, grabación de /datos, MIN_V de pantalla.py en esa grabación: None = solo válidas, sin "ok")
SESIONES = [
    ("campo_20261106/campo_20261106_104051.log.gz", "campo_20261106/campo_20261106_104152_pistas.sse.gz", None),
    ("campo_20261106_tripode/campo_20261106_115427.log.gz",
     "campo_20261106_tripode/campo_20261106_115427_pistas.sse.gz", None),
    ("campo_20261106_tripode/campo_20261106_115427.log.gz",
     "campo_20261106_tripode/campo_20261106_122650_pistas.sse.gz", 0.8),
    ("campo_20261106_tripode/campo_20261106_115427.log.gz",
     "campo_20261106_tripode/campo_20261106_123433_pistas.sse.gz", 0.0),
]

fallos = []


def comprobar(condicion, texto):
    print(("  ok    " if condicion else "  FALLO ") + texto)
    if not condicion:
        fallos.append(texto)


# --- compilar ---

def buscar_gcc(ruta=None):
    candidatos = [ruta, shutil.which("gcc"),
                  os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "w64devkit", "bin", "gcc.exe")]
    for c in candidatos:
        if c and os.path.isfile(c):
            return c
    sys.exit("No encuentro gcc: instala w64devkit (ver LEEME.md) o pasa --gcc RUTA")


def compilar(gcc):
    os.makedirs(COMPILADO, exist_ok=True)
    exe = os.path.join(COMPILADO, "herramienta_pc" + (".exe" if os.name == "nt" else ""))
    fuentes = [os.path.join(AQUI, "herramienta_pc.c")] + [
        os.path.join(BIBLIOTECA, f) for f in ("camara_emulada.c", "decodificador_radar.c", "uds_radar.c")]
    orden = [gcc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", os.path.join(BIBLIOTECA, "include"),
             *fuentes, "-o", exe, "-lm"]
    r = subprocess.run(orden, capture_output=True, text=True)
    if r.returncode:
        sys.exit("Error al compilar:\n" + r.stdout + r.stderr)
    return exe


def ejecutar(exe, *args, entrada=None):
    r = subprocess.run([exe, *map(str, args)], input=entrada, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"{args}: {r.stderr}")
    return r.stdout.splitlines()


# --- los scripts de la Raspberry, sin python-can ni cantools ---

def importar_raspberry():
    can = types.ModuleType("can")

    class Message:
        def __init__(self, arbitration_id=0, data=b"", is_extended_id=False, timestamp=None):
            self.arbitration_id, self.data, self.is_extended_id = arbitration_id, bytes(data), is_extended_id
            self.timestamp = timestamp

    class CanError(Exception):
        pass

    can.Message, can.CanError, can.Bus = Message, CanError, None
    sys.modules["can"] = can
    sys.modules["cantools"] = types.ModuleType("cantools")
    sys.path.insert(0, RADAR_TOYOTA)
    import camara
    import comun
    return camara, comun


# --- 1 a 3: cámara ---

def probar_camara(exe, camara):
    print("\n1. Tramas de la cámara (C contra camara.py)")
    for ident, _ in camara.PERIODOS:
        emu = camara.EmuladorCamara(None, 0.0)
        esperado = [emu._trama(ident).hex().upper() for _ in range(20)]
        comprobar(ejecutar(exe, "secuencia", f"{ident:X}", 20) == esperado, f"0x{ident:03X}: 20 tramas seguidas")
    velocidades = [0, 0.5, 1, 5, 10, 30, 50, 117.3, 200, -10, -30, -40, 300, 0.001953125, 0.005859375, 225.99]
    esperado = [camara.trama_161(v).hex().upper() for v in velocidades]
    comprobar(ejecutar(exe, "trama161", *velocidades) == esperado,
              f"0x161 a {len(velocidades)} velocidades (incluidos empates de redondeo y límites)")

    print("\n2. Planificador de la cámara (C contra el bucle de camara.py con reloj simulado)")
    segundos = 10

    class Reloj:
        t = 0.0

        @classmethod
        def monotonic(cls):
            return cls.t

        @classmethod
        def sleep(cls, dt):
            cls.t += dt
            if cls.t > segundos + 1:  # un segundo de margen: se compara hasta `segundos`
                emu._parar.set()

    class BusFalso:
        def __init__(self):
            self.tramas = []

        def send(self, msg, timeout=None):
            self.tramas.append((round(Reloj.t * 1000), msg.arbitration_id, bytes(msg.data).hex().upper()))

    bus = BusFalso()
    emu = camara.EmuladorCamara(bus, 0.0)
    tiempo_original = camara.time
    camara.time = Reloj
    try:
        emu._bucle()
    finally:
        camara.time = tiempo_original
    py = [x for x in bus.tramas if x[0] <= segundos * 1000]
    c = []
    for linea in ejecutar(exe, "camara", 0, segundos * 1000):
        ms, ident, datos = linea.split()
        c.append((int(ms), int(ident, 16), datos))
    comprobar(sorted(py) == sorted(c), f"{segundos} s: las mismas {len(c)} tramas en los mismos milisegundos")
    porid = Counter(i for _, i, _ in c)
    comprobar(porid[0x128] == 313 and porid[0x160] == 157 and porid[0x240] == 201 and porid[0x130] == 11
              and porid[0x440] == 21, "frecuencias: 0x128 cada 32 ms, 0x160 64, 0x240 50, 0x130 1000, 0x440 500")
    return c


def probar_camara_real(exe, camara):
    print("\n3. Tramas de cámara que mandó la Raspberry en el campo (candump de las 11:54)")
    ruta = os.path.join(REGISTROS, "campo_20261106_tripode/campo_20261106_115427.log.gz")
    ids = {i for i, _ in camara.PERIODOS}
    vistas = defaultdict(list)
    with gzip.open(ruta, "rt") as f:
        for n, linea in enumerate(f):
            if n > 400000:
                break
            try:
                ts, canal, trama = linea.split()
                ident, datos = trama.split("#")
            except ValueError:
                continue
            if canal == "can1" and int(ident, 16) in ids:
                vistas[int(ident, 16)].append((float(ts[1:-1]), datos.upper()))
    for ident in sorted(ids):
        tramas = vistas[ident]
        if 0x240 <= ident <= 0x248:
            ciclo = ejecutar(exe, "secuencia", f"{ident:X}", 7)        # contadores 1..7
            bien = all(d in ciclo for _, d in tramas)
            pos = [(t, ciclo.index(d)) for t, d in tramas if d in ciclo]
            # Un salto del contador solo vale si cuadra con un hueco de tiempo en el bus (tramas que la Raspberry
            # no llegó a mandar: camara.py avanza el contador aunque falle el envío).
            huecos = [round((b[0] - a[0]) * 1000) for a, b in zip(pos, pos[1:]) if b[1] != (a[1] + 1) % 7]
            raros = sum(1 for (a, b) in zip(pos, pos[1:])
                        if (b[1] - a[1]) % 7 != round((b[0] - a[0]) / 0.05) % 7)
            comprobar(bien and raros == 0, f"0x{ident:03X}: {len(tramas)} tramas iguales a las del emulador, "
                                           f"contador 1..7 seguido" +
                      (f" (salvo {len(huecos)} hueco(s) del bus de {huecos} ms, con el salto que toca)"
                       if huecos else ""))
        elif ident == 0x161:
            velocidades = sorted({int(d[2:6], 16) / 256 - 30 for _, d in tramas})
            esperadas = set(ejecutar(exe, "trama161", *velocidades))
            comprobar(all(d in esperadas for _, d in tramas),
                      f"0x161: {len(tramas)} tramas, velocidades {velocidades} km/h, iguales a las del emulador")
        else:
            esperada = ejecutar(exe, "secuencia", f"{ident:X}", 1)[0]
            comprobar(all(d == esperada for _, d in tramas), f"0x{ident:03X}: {len(tramas)} tramas = {esperada}")
        if len(tramas) > 10:
            dts = sorted(b[0] - a[0] for a, b in zip(tramas, tramas[1:]))
            mediana = dts[len(dts) // 2] * 1000
            periodo = dict(camara.PERIODOS)[ident]
            comprobar(abs(mediana - periodo) < 3, f"0x{ident:03X}: periodo mediano {mediana:.1f} ms (debe ser {periodo})")


# --- 4: redondeo ---

def probar_redondeo(exe):
    print("\n4. Números del JSON (C contra json.dumps(round(x, n)) de Python)")
    azar = random.Random(20261106)
    casos = []
    for raw in range(-2048, 2048):
        casos += [(raw * 0.025 + 0, 2), (raw * 0.04 + 0, 2), (-(raw * 0.04 + 0), 2), (raw * 0.01 + 0, 2)]
    for _ in range(20000):
        x = azar.uniform(-300, 300)
        casos += [(x, 1), (x, 2), (x, 3)]
    for v in (0.0, -0.0, 0.125, 0.375, 2.675, 1.005, -0.125, 0.05, 0.15, 0.25, 0.35, 12.5, -12.5, 0.0049, -0.004):
        casos += [(v, 1), (v, 2), (v, 3)]
    entrada = "".join(f"{struct.unpack('<Q', struct.pack('<d', v))[0]:016x} {d}\n" for v, d in casos)
    salida = ejecutar(exe, "redondeo", entrada=entrada)
    malos = [(v, d, s) for (v, d), s in zip(casos, salida) if s != json.dumps(round(v, d))]
    comprobar(len(salida) == len(casos) and not malos,
              f"{len(casos)} números (crudos de distancia, lateral y velocidad, al azar y empates)")
    for v, d, s in malos[:5]:
        print(f"        {v!r} con {d} decimales: C {s}, Python {json.dumps(round(v, d))}")


# --- 5: decodificador contra las grabaciones ---

def leer_sse(ruta):
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        return [json.loads(linea[6:]) for linea in f if linea.startswith("data: ")]


def decodificar(exe, texto_candump, momentos, min_v):
    ruta_momentos = os.path.join(COMPILADO, "momentos.txt")
    with open(ruta_momentos, "w") as f:
        f.write("".join(f"{struct.unpack('<Q', struct.pack('<d', t))[0]:016x}\n" for t in momentos))
    proc = subprocess.Popen([exe, "decodificar", ruta_momentos, str(-1 if min_v is None else min_v)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def escribir():
        try:
            proc.stdin.write(texto_candump)
        except (BrokenPipeError, OSError):
            pass  # ya tiene todos los instantes
        proc.stdin.close()

    hilo = threading.Thread(target=escribir)
    hilo.start()
    salida = proc.stdout.read().decode().splitlines()
    hilo.join()
    proc.wait()
    return [json.loads(s) for s in salida]


def ciclos_del_candump(texto):
    """[(instante de la 0x19F, contador de ciclo, ¿completo?)] y el instante de la última trama.

    El byte 0 de cada trama del radar es un contador de ciclo común: un ciclo está completo en el candump si las
    32 tramas 0x180-0x19F llevan el mismo contador. Si falta alguna, candump no la grabó (en la Raspberry hubo
    algún hueco de hasta 300 ms en que candump perdió tramas que pantalla.py sí recibió).
    """
    ciclos, contador, ultimo_t = [], {}, 0.0
    for linea in texto.splitlines():
        try:
            ts, canal, trama = linea.split()
            ident, datos = trama.split(b"#")
        except ValueError:
            continue
        ultimo_t = float(ts[1:-1])
        if canal != b"can1":
            continue
        ident = int(ident, 16)
        if 0x180 <= ident <= 0x19F:
            c = int(datos[:2], 16)
            contador[ident] = c
            if ident == 0x19F:
                ciclos.append((ultimo_t, c, all(contador.get(i) == c for i in range(0x180, 0x19F))))
    return ciclos, ultimo_t


def probar_decodificador(exe):
    print("\n5. Decodificador (C con el candump contra las grabaciones de /datos de pantalla.py)")
    candumps = {}
    for log, sse, min_v in SESIONES:
        if log not in candumps:
            with gzip.open(os.path.join(REGISTROS, log), "rb") as f:
                texto = f.read()
            candumps[log] = (texto, *ciclos_del_candump(texto))
        texto, ciclos, fin_candump = candumps[log]
        py = leer_sse(os.path.join(REGISTROS, sse))
        c = decodificar(exe, texto, [d["t"] for d in py], min_v)
        nombre = os.path.basename(sse)
        if len(c) != len(py):
            comprobar(False, f"{nombre}: {len(c)} fotos en C para {len(py)} de la grabación")
            continue
        # Cada foto se compara si el último ciclo que había llegado antes está entero en el candump.
        tiempos = [t for t, _, _ in ciclos]
        claves = ("i", "x", "y", "v", "a", "p", "n", "r", "ang") + (() if min_v is None else ("ok",))
        comparadas, en_hueco, fuera, n_pistas = 0, 0, 0, 0
        distintas, ejemplos = 0, []
        cabecera = Counter()
        saltos_ciclo, anterior = 0, None
        k = 0
        for a, b in zip(py, c):
            # el primer segundo del candump no vale: aún no ha llegado ni la 0x123 ni la 0x161
            if a["t"] > fin_candump - 0.1 or a["t"] < tiempos[0] + 1.0:
                fuera += 1
                anterior = None
                continue
            while k + 1 < len(tiempos) and tiempos[k + 1] <= a["t"]:
                k += 1
            t19f, contador, completo = ciclos[k]
            # y que candump no perdiera el ciclo siguiente: si no, la foto de Python pudo salir de ese
            siguiente_bien = k + 1 < len(ciclos) and ciclos[k + 1][1] == (contador + 1) % 256
            if not completo or not siguiente_bien or a["t"] - t19f > 0.075:
                en_hueco += 1
                anterior = None
                continue
            comparadas += 1
            pa = [{q: p.get(q) for q in claves} for p in a["pistas"]]
            pb = [{q: p.get(q) for q in claves} for p in b["pistas"]]
            n_pistas += len(pa)
            if pa != pb:
                distintas += 1
                if len(ejemplos) < 3:
                    ejemplos.append((a["t"], pa, pb))
            for q in ("vivo", "estado", "prefallo", "invalidez"):
                if a[q] != b[q]:
                    cabecera[q] += 1
            if abs(a["velocidad"] - b["velocidad"]) > 1e-9:
                cabecera["velocidad"] += 1
            if abs(a["t"] - b["t"]) > 2e-6:
                cabecera["t"] += 1
            # pantalla.py cuenta un ciclo por cada 0x19F: entre dos fotos tiene que avanzar lo mismo que el
            # contador del radar (en C se cuenta igual, pero desde que empezó el candump).
            if anterior and (a["ciclo"] - anterior[0]) % 256 != (contador - anterior[1]) % 256:
                saltos_ciclo += 1
            anterior = (a["ciclo"], contador)
        comprobar(distintas == 0 and comparadas > 0.9 * (len(py) - fuera),
                  f"{nombre}: {comparadas} fotos y {n_pistas} pistas idénticas campo a campo "
                  f"({', '.join(claves)})" + (f"; {distintas} DISTINTAS" if distintas else "") +
                  f" [sin comparar: {en_hueco} en huecos del candump, {fuera} fuera de él]")
        for t, pa, pb in ejemplos:
            print(f"        t={t}: Python {pa}\n                  C      {pb}")
        comprobar(not any(cabecera[q] for q in ("vivo", "estado", "prefallo", "invalidez", "t")),
                  f"{nombre}: vivo, estado, prefallo, invalidez y t iguales" +
                  (f" (distintos: {dict(cabecera)})" if cabecera else ""))
        # La velocidad la cambia la página al instante y la 0x161 sale hasta 64 ms después: se toleran esas fotos.
        comprobar(cabecera["velocidad"] <= 4 * 5, f"{nombre}: velocidad emulada igual salvo justo al cambiarla "
                                                  f"({cabecera['velocidad']} fotos)")
        comprobar(saltos_ciclo == 0, f"{nombre}: el contador de ciclos avanza uno por ciclo del radar" +
                  (f" ({saltos_ciclo} saltos)" if saltos_ciclo else ""))


# --- 6: UDS ---

def probar_uds(exe, comun):
    print("\n6. Diagnóstico UDS contra un radar simulado")
    dtc_esperados = [("C1A1100", 0x10), ("U010487", 0x28), ("U030557", 0x20)]
    esperado = {"responde": True, "software": "8821F3301200", "dtc": [
        {"codigo": c, "estado": e, "texto": comun.texto_estado_dtc(e), "explicacion": comun.DTC_CONOCIDOS.get(c)}
        for c, e in dtc_esperados], "error_dtc": None}
    for escenario in ("normal", "pendiente"):
        r = json.loads(ejecutar(exe, "uds", escenario)[0])
        comprobar(r == esperado, f"{escenario}: software y los 3 códigos de avería como diagnostico.py")
    r = json.loads(ejecutar(exe, "uds", "desordenada")[0])
    comprobar(r["responde"] and r["software"] is None and r["error_dtc"] == "respuesta incompleta",
              "trama consecutiva fuera de orden: respuesta incompleta, sin inventar datos")
    r = json.loads(ejecutar(exe, "uds", "mudo")[0])
    comprobar(r == {"responde": False}, "radar que no contesta")
    for b, texto in (((0xC1, 0x04, 0x87), "U010487"), ((0x5A, 0x11, 0x00), "C1A1100"), ((0x01, 0x23, 0x45), "P012345")):
        comprobar(comun.texto_dtc(*b) == texto, f"texto_dtc de comun.py da {texto} (referencia del simulador)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rapido", action="store_true", help="sin comparar con las grabaciones")
    ap.add_argument("--gcc", help="ruta de gcc")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    gcc = buscar_gcc(args.gcc)
    print(f"Compilando con {gcc}")
    exe = compilar(gcc)
    camara, comun = importar_raspberry()
    probar_camara(exe, camara)
    probar_camara_real(exe, camara)
    probar_redondeo(exe)
    if not args.rapido:
        probar_decodificador(exe)
    probar_uds(exe, comun)
    print()
    if fallos:
        print(f"{len(fallos)} FALLOS")
        return 1
    print("Todo bien.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
