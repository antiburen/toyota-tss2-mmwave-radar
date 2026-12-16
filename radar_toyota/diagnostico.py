#!/usr/bin/env python3
"""Diagnóstico del radar por UDS: solo lectura.

Pregunta al radar lo mismo que un equipo de taller: sus identificadores (versión de software,
número de serie, VIN guardado…) y sus códigos de avería. No escribe, no programa ni cambia nada.
La única excepción es --borrar-dtc, que pide confirmación.

El radar Toyota responde en 0x750 con direccionamiento extendido 0x0F (respuestas en 0x758).
En el coche se llega a él por el bus del coche, así que por defecto se usa can0.

  python3 diagnostico.py                         # lectura básica por can0
  python3 diagnostico.py --canal can1            # probar por el bus privado
  python3 diagnostico.py --escanear F100 F1FF    # leer todos los DID de un rango
  python3 diagnostico.py --borrar-dtc            # borra los códigos (pide confirmación)

La salida se guarda también en registros/diagnostico_FECHA.txt
"""
import argparse
import sys
import time

import can

import comun

NRC = {
    0x10: "rechazo general",
    0x11: "servicio no soportado",
    0x12: "subfunción no soportada",
    0x13: "longitud incorrecta",
    0x14: "respuesta demasiado larga",
    0x22: "condiciones no correctas",
    0x24: "secuencia incorrecta",
    0x31: "fuera de rango (no existe)",
    0x33: "acceso de seguridad denegado",
    0x35: "clave no válida",
    0x72: "fallo de programación",
    0x78: "respuesta pendiente",
    0x7E: "subfunción no soportada en esta sesión",
    0x7F: "servicio no soportado en esta sesión",
}

DIDS_BASICOS = {
    0xF180: "Software de arranque",
    0xF181: "Software de aplicación",
    0xF182: "Datos de aplicación",
    0xF187: "Número de recambio",
    0xF188: "Software de la ECU (número)",
    0xF189: "Versión de software",
    0xF18A: "Proveedor",
    0xF18B: "Fecha de fabricación",
    0xF18C: "Número de serie",
    0xF190: "VIN guardado",
    0xF191: "Hardware (número)",
    0xF192: "Hardware del proveedor",
    0xF193: "Versión de hardware del proveedor",
    0xF194: "Software del proveedor",
    0xF195: "Versión de software del proveedor",
    0xF197: "Nombre del sistema",
    0xF19E: "Fichero de descripción (ODX)",
}


class IsoTpExtendido:
    """ISO-TP mínimo con direccionamiento extendido (el primer byte de cada trama es la subdirección)."""

    def __init__(self, bus, tx, rx, ext, timeout=1.0, relleno=0x00):
        self.bus, self.tx, self.rx, self.ext = bus, tx, rx, ext
        self.timeout, self.relleno = timeout, relleno

    def _enviar(self, carga):
        datos = bytes([self.ext]) + bytes(carga)
        datos += bytes([self.relleno]) * (8 - len(datos))
        self.bus.send(can.Message(arbitration_id=self.tx, data=datos, is_extended_id=False))

    def _vaciar(self):
        while self.bus.recv(timeout=0) is not None:
            pass

    def _recibir_trama(self, limite):
        while True:
            restante = limite - time.monotonic()
            if restante <= 0:
                return None
            msg = self.bus.recv(timeout=restante)
            if msg is None:
                return None
            if msg.arbitration_id == self.rx and len(msg.data) >= 2 and msg.data[0] == self.ext:
                return bytes(msg.data)

    def peticion(self, datos):
        """Envía una petición UDS corta (hasta 6 bytes) y devuelve la respuesta completa, o None."""
        if len(datos) > 6:
            raise ValueError("solo se envían peticiones de una trama (hasta 6 bytes)")
        self._vaciar()
        self._enviar(bytes([len(datos)]) + bytes(datos))
        limite = time.monotonic() + self.timeout
        while True:
            trama = self._recibir_trama(limite)
            if trama is None:
                return None
            tipo = trama[1] >> 4
            if tipo == 0:  # trama única
                n = trama[1] & 0x0F
                resp = trama[2:2 + n]
                if len(resp) >= 3 and resp[0] == 0x7F and resp[2] == 0x78:
                    limite = time.monotonic() + 5.0  # el radar pide más tiempo
                    continue
                return resp
            if tipo == 1:  # primera trama de una respuesta larga
                total = ((trama[1] & 0x0F) << 8) | trama[2]
                buf = bytearray(trama[3:8])
                self._enviar(bytes([0x30, 0x00, 0x00]))  # control de flujo: enviar todo, sin pausa
                esperado = 1
                limite = time.monotonic() + self.timeout
                while len(buf) < total:
                    t = self._recibir_trama(limite)
                    if t is None:
                        return bytes(buf)  # respuesta incompleta
                    if t[1] >> 4 != 2:
                        continue
                    if (t[1] & 0x0F) != esperado:
                        return bytes(buf)
                    buf += t[2:8]
                    esperado = (esperado + 1) & 0x0F
                    limite = time.monotonic() + self.timeout
                return bytes(buf[:total])


class Salida:
    def __init__(self, ruta):
        self.f = open(ruta, "w", buffering=1)
        self.ruta = ruta

    def __call__(self, texto=""):
        print(texto)
        self.f.write(texto + "\n")

    def cerrar(self):
        self.f.close()


def texto_legible(datos):
    imprimible = "".join(chr(b) if 32 <= b < 127 else "." for b in datos)
    return f"{datos.hex(' ').upper()}  |{imprimible}|"


def describir_negativa(resp):
    if resp and resp[0] == 0x7F and len(resp) >= 3:
        return f"respuesta negativa: {NRC.get(resp[2], hex(resp[2]))}"
    return None


def leer_did(tp, did):
    resp = tp.peticion(bytes([0x22, did >> 8, did & 0xFF]))
    if resp is None:
        return None, "sin respuesta"
    neg = describir_negativa(resp)
    if neg:
        return None, neg
    if len(resp) >= 3 and resp[0] == 0x62 and resp[1] == did >> 8 and resp[2] == did & 0xFF:
        return resp[3:], None
    return None, f"respuesta inesperada: {resp.hex(' ')}"


def leer_dtc(tp, out, subfuncion, titulo):
    out(f"\n--- {titulo} ---")
    peticion = bytes([0x19, subfuncion, 0xFF]) if subfuncion == 0x02 else bytes([0x19, subfuncion])
    resp = tp.peticion(peticion)
    if resp is None:
        out("  sin respuesta")
        return
    neg = describir_negativa(resp)
    if neg:
        out(f"  {neg}")
        return
    if resp[0] != 0x59:
        out(f"  respuesta inesperada: {resp.hex(' ')}")
        return
    cuerpo = resp[3:]
    if len(cuerpo) < 4:
        out("  ninguno")
        return
    for i in range(0, len(cuerpo) - 3, 4):
        codigo = comun.texto_dtc(cuerpo[i], cuerpo[i + 1], cuerpo[i + 2])
        estado = cuerpo[i + 3]
        explicacion = comun.DTC_CONOCIDOS.get(codigo, "")
        linea = f"  {codigo}  estado 0x{estado:02X}"
        if subfuncion == 0x02:
            linea += f" ({comun.texto_estado_dtc(estado)})"
        if explicacion:
            linea += f"  ← {explicacion}"
        out(linea)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Diagnóstico UDS del radar (solo lectura).")
    ap.add_argument("--canal", default="can0", help="canal (por defecto can0, el bus del coche)")
    ap.add_argument("--interfaz", default="socketcan")
    ap.add_argument("--tx", type=lambda x: int(x, 16), default=0x750, help="id de petición en hex (por defecto 750)")
    ap.add_argument("--rx", type=lambda x: int(x, 16), default=0x758, help="id de respuesta en hex (por defecto 758)")
    ap.add_argument("--ext", type=lambda x: int(x, 16), default=0x0F, help="subdirección en hex (por defecto 0F)")
    ap.add_argument("--timeout", type=float, default=1.0)
    ap.add_argument("--escanear", nargs=2, metavar=("DESDE", "HASTA"),
                    help="leer todos los DID de un rango, en hex (p. ej. F100 F1FF)")
    ap.add_argument("--borrar-dtc", action="store_true", help="borrar los códigos de avería (pide confirmación)")
    args = ap.parse_args(argv)

    out = Salida(comun.ruta_registro("diagnostico", "txt"))
    filtros = [{"can_id": args.rx, "can_mask": 0x7FF, "extended": False}]
    try:
        bus = comun.abrir_bus(args.canal, args.interfaz, filtros)
    except Exception as exc:
        print(f"No se pudo abrir {args.canal}: {exc}")
        return 1
    tp = IsoTpExtendido(bus, args.tx, args.rx, args.ext, timeout=args.timeout)

    try:
        out(f"Diagnóstico del radar · {time.strftime('%Y-%m-%d %H:%M:%S')} · canal {args.canal} · "
            f"petición 0x{args.tx:03X} / respuesta 0x{args.rx:03X} / subdirección 0x{args.ext:02X}")

        resp = tp.peticion(bytes([0x3E, 0x00]))
        if resp is None:
            out("\nEl radar no responde a 'tester present' (3E 00).")
            out("Comprueba: radar alimentado, can0 en marcha a 500 kbit/s, H y L bien puestos, masa común.")
            out("Prueba también por el otro bus: python3 diagnostico.py --canal can1")
            return 2
        out(f"\nEl radar responde: {resp.hex(' ').upper()}")

        out("\n--- Identificadores ---")
        for did, nombre in DIDS_BASICOS.items():
            datos, error = leer_did(tp, did)
            if datos is not None:
                out(f"  {did:04X} {nombre:<32} {texto_legible(datos)}")
            else:
                out(f"  {did:04X} {nombre:<32} ({error})")
            time.sleep(0.02)

        leer_dtc(tp, out, 0x02, "Códigos de avería (19 02 FF)")
        leer_dtc(tp, out, 0x0A, "Códigos que el radar sabe generar (19 0A)")

        if args.escanear:
            desde, hasta = int(args.escanear[0], 16), int(args.escanear[1], 16)
            out(f"\n--- Escaneo de DID {desde:04X}–{hasta:04X} (solo los que responden) ---")
            encontrados = 0
            for did in range(desde, hasta + 1):
                datos, error = leer_did(tp, did)
                if datos is not None:
                    encontrados += 1
                    out(f"  {did:04X}  {texto_legible(datos)}")
                elif error not in ("respuesta negativa: fuera de rango (no existe)", "sin respuesta"):
                    out(f"  {did:04X}  ({error})")
                time.sleep(0.01)
            out(f"  {encontrados} DID con datos")

        if args.borrar_dtc:
            confirmar = input("\n¿Borrar los códigos de avería del radar? Escribe 'si' para confirmar: ")
            if confirmar.strip().lower() in ("si", "sí"):
                resp = tp.peticion(bytes([0x14, 0xFF, 0xFF, 0xFF]))
                if resp is None:
                    out("  sin respuesta al borrado")
                else:
                    out(f"  respuesta al borrado: {describir_negativa(resp) or resp.hex(' ').upper()}")
                    leer_dtc(tp, out, 0x02, "Códigos de avería tras el borrado")
            else:
                out("  no se ha borrado nada")
    finally:
        bus.shutdown()
        out(f"\nGuardado en: {out.ruta}")
        out.cerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
