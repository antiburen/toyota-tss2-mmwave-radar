"""Utilidades compartidas por los scripts del radar Toyota TSS2 (Denso 88210-33120).

Las definiciones de las pistas vienen de opendbc (comma.ai, licencia MIT):
toyota_tss2_adas.dbc, copiado aquí como radar_tss2.dbc.
"""
import os
import threading
import time

import can
import cantools

AQUI = os.path.dirname(os.path.abspath(__file__))
RUTA_DBC_RADAR = os.path.join(AQUI, "radar_tss2.dbc")
RUTA_DBC_COCHE = os.path.join(AQUI, "coche_toyota.dbc")
CARPETA_REGISTROS = os.path.join(AQUI, "registros")

ID_ESTADO = 0x123

# (nombre, ids de las pistas A, ids de las pistas B). El TSS2 usa 0x180-0x19F; el TSS-P, 0x210-0x22F.
BLOQUES_PISTAS = (
    ("TSS2", range(0x180, 0x190), range(0x190, 0x1A0)),
    ("TSS-P", range(0x210, 0x220), range(0x220, 0x230)),
)

ESTADOS_RADAR = {0: "sin puntos", 1: "OK", 2: "desconocido (2)", 3: "FALLO"}
PREFALLO = {0: "ok", 1: "desconocido (1)", 2: "desconocido (2)", 3: "FALLO"}

# Códigos de avería del radar según el manual de taller (RM35UB).
DTC_CONOCIDOS = {
    "U010487": "Sin comunicación con la cámara (bus privado) durante 10 s o más",
    "U030557": "La información del vehículo no coincide con la que manda la cámara",
    "C1A1100": "Eje del haz desalineado",
    "C1A8D1C": "Alimentación fuera de rango",
    "C1A8C46": "Avería interna: memoria de parámetros o calibración",
    "C1A9000": "Avería interna: circuito de ondas milimétricas",
    "C1A9100": "Avería interna: acelerómetro",
}


def abrir_bus(canal, interfaz="socketcan", filtros=None):
    kwargs = {"channel": canal, "interface": interfaz}
    if filtros:
        kwargs["can_filters"] = filtros
    return can.Bus(**kwargs)


def toyota_checksum(direccion, datos):
    """Checksum Toyota: suma de los bytes de la dirección, la longitud y los datos (sin el último byte)."""
    s = len(datos)
    a = direccion
    while a:
        s += a & 0xFF
        a >>= 8
    s += sum(datos[:-1])
    return s & 0xFF


def linea_candump(msg, canal, t=None):
    """Una trama en formato `candump -L` (se puede reproducir con canplayer)."""
    marca = msg.timestamp or t or time.time()
    ident = f"{msg.arbitration_id:08X}" if msg.is_extended_id else f"{msg.arbitration_id:03X}"
    return f"({marca:.6f}) {canal} {ident}#{bytes(msg.data).hex().upper()}"


def ruta_registro(prefijo, extension="log"):
    os.makedirs(CARPETA_REGISTROS, exist_ok=True)
    marca = time.strftime("%Y%m%d_%H%M%S")
    return os.path.join(CARPETA_REGISTROS, f"{prefijo}_{marca}.{extension}")


class Registro:
    """Fichero de texto en el que pueden escribir varios hilos a la vez."""

    def __init__(self, ruta):
        self.ruta = ruta
        self._f = open(ruta, "w", buffering=1)
        self._lock = threading.Lock()

    def escribir(self, linea):
        with self._lock:
            self._f.write(linea + "\n")

    def cerrar(self):
        with self._lock:
            self._f.close()


class DecodificadorRadar:
    """Decodifica el mensaje de estado (0x123) y las pistas del radar."""

    def __init__(self, ruta=RUTA_DBC_RADAR):
        self.db = cantools.database.load_file(ruta, strict=False)
        self.m_estado = self.db.get_message_by_frame_id(ID_ESTADO)
        self.m_pista_a = self.db.get_message_by_name("TRACK_A_0")
        self.m_pista_b = self.db.get_message_by_name("TRACK_B_0")
        self.nombres = {m.frame_id: m.name for m in self.db.messages}
        for bloque, ids_a, ids_b in BLOQUES_PISTAS:
            for i, (ida, idb) in enumerate(zip(ids_a, ids_b)):
                self.nombres.setdefault(ida, f"pista A{i} ({bloque})")
                self.nombres.setdefault(idb, f"pista B{i} ({bloque})")

    def nombre(self, ident):
        return self.nombres.get(ident, "")

    @staticmethod
    def _decodificar(mensaje, datos):
        datos = bytes(datos)
        if len(datos) < mensaje.length:
            datos = datos + bytes(mensaje.length - len(datos))
        try:
            return mensaje.decode(datos[: mensaje.length], decode_choices=False, scaling=True)
        except Exception:
            return None

    def estado(self, datos):
        return self._decodificar(self.m_estado, datos)

    def pistas(self, ultimos, ahora, max_edad=0.5, moviles_no_validas=None):
        """Pistas válidas a partir de los últimos datos de un canal.

        ultimos: dict id -> (instante de recepción, datos).
        Criterio de openpilot: VALID = 1, o puntuación > 50 con distancia < 255 m.
        moviles_no_validas: si es un número (m/s), añade también las que no cumplen ese criterio pero se
        mueven al menos a esa velocidad, con "op" = False. En campo (2026-11-06) el radar siguió a una persona
        andando hasta ±45° con VALID = 0 y puntuación 0: fuera de su «carril» las marca como no válidas.
        """
        resultado = []
        for bloque, ids_a, ids_b in BLOQUES_PISTAS:
            for i, (ida, idb) in enumerate(zip(ids_a, ids_b)):
                ea = ultimos.get(ida)
                if ea is None or ahora - ea[0] > max_edad:
                    continue
                a = self._decodificar(self.m_pista_a, ea[1])
                if a is None:
                    continue
                b = None
                eb = ultimos.get(idb)
                if eb is not None and ahora - eb[0] <= max_edad:
                    b = self._decodificar(self.m_pista_b, eb[1])
                puntuacion = b["SCORE"] if b else 0
                valida = a["VALID"] == 1 or (puntuacion > 50 and a["LONG_DIST"] < 255)
                movil = (moviles_no_validas is not None and a["LONG_DIST"] < 255
                         and abs(a["REL_SPEED"]) >= moviles_no_validas)
                if valida or movil:
                    resultado.append({
                        "bloque": bloque,
                        "indice": i,
                        "distancia": a["LONG_DIST"],
                        "lateral": -a["LAT_DIST"],  # positivo = izquierda, como en openpilot
                        "velocidad": a["REL_SPEED"],
                        "nueva": a["NEW_TRACK"],
                        "valida": a["VALID"],
                        "puntuacion": puntuacion,
                        "aceleracion": b["REL_ACCEL"] if b else None,
                        "op": valida,  # False = no válida para openpilot, incluida solo por moverse
                    })
        return resultado


def texto_dtc(b0, b1, b2):
    """Tres bytes de DTC en formato UDS a texto (C1 04 87 -> U010487)."""
    letra = "PCBU"[b0 >> 6]
    return f"{letra}{(b0 >> 4) & 3}{b0 & 0xF:X}{b1:02X}{b2:02X}"


def texto_estado_dtc(estado):
    partes = []
    if estado & 0x01:
        partes.append("falla ahora")
    if estado & 0x04:
        partes.append("pendiente")
    if estado & 0x08:
        partes.append("confirmado")
    if estado & 0x80:
        partes.append("testigo")
    return ", ".join(partes) or "histórico"
