"""Genera la placa portadora del radar (KiCad 10) a partir de una lista de componentes y conexiones.

Uso (con el Python de KiCad):
  "%LOCALAPPDATA%/Programs/KiCad/10.0/bin/python.exe" generar_placa.py   (el Python que trae KiCad 10)
Salida: radar_portadora.kicad_pcb (sin rutear) y radar_portadora.dsn (para Freerouting).

Coordenadas en mm desde la esquina superior izquierda de la placa (x a la derecha, y hacia abajo).
Rotaciones en grados, sentido antihorario tal como las muestra KiCad.
"""
import os
import re

import pcbnew as P

AQUI = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get("KICAD10_FOOTPRINT_DIR") or os.path.expandvars(
    "%LOCALAPPDATA%/Programs/KiCad/10.0/share/kicad/footprints")
X0, Y0 = 50.0, 50.0          # posición de la esquina de la placa en la hoja
ANCHO, ALTO = 100.0, 95.0    # tamaño de la placa (JLCPCB: precio mínimo hasta 100 x 100 mm)
NOMBRE = "radar_portadora"


def mm(x, y):
    return P.VECTOR2I_MM(X0 + x, Y0 + y)


# --------------------------------------------------------------------------------------------
# Componentes: ref, (librería, huella) o "fusible", valor, x, y, rot, {pad: red}, nota/LCSC
# --------------------------------------------------------------------------------------------
TERM2 = ("TerminalBlock_Phoenix", "TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal")
TERM4 = ("TerminalBlock_Phoenix", "TerminalBlock_Phoenix_MKDS-1,5-4-5.08_1x04_P5.08mm_Horizontal")
SOCK16 = ("Connector_PinSocket_2.54mm", "PinSocket_1x16_P2.54mm_Vertical")
SOCK8 = ("Connector_PinSocket_2.54mm", "PinSocket_1x08_P2.54mm_Vertical")
HDR2 = ("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical")
HDR3 = ("Connector_PinHeader_2.54mm", "PinHeader_1x03_P2.54mm_Vertical")
HDR8 = ("Connector_PinHeader_2.54mm", "PinHeader_1x08_P2.54mm_Vertical")
CP63 = ("Capacitor_THT", "CP_Radial_D6.3mm_P2.50mm")
CP8 = ("Capacitor_THT", "CP_Radial_D8.0mm_P3.50mm")
REG = ("Converter_DCDC", "Converter_DCDC_RECOM_R-78E-0.5_THT")
HOLE = ("MountingHole", "MountingHole_3.2mm_M3")
# Piezas SMD que monta JLCPCB (montaje económico, solo cara superior)
R0805 = ("Resistor_SMD", "R_0805_2012Metric")
C0805 = ("Capacitor_SMD", "C_0805_2012Metric")
C1206 = ("Capacitor_SMD", "C_1206_3216Metric")
SOIC8 = ("Package_SO", "SOIC-8_3.9x4.9mm_P1.27mm")
DSMB = ("Diode_SMD", "D_SMB")
SOD123 = ("Diode_SMD", "D_SOD-123")
LED0805 = ("LED_SMD", "LED_0805_2012Metric")

# Pines del ESP32-C6-DevKitC-1 (guía de usuario de Espressif, placa v1.2-1.4)
DEVKIT_J1 = {1: "3V3", 2: None, 3: "GPIO4", 4: "GPIO5", 5: "GPIO6", 6: "GPIO7", 7: "SERVO", 8: "FIN_CARRERA",
             9: None, 10: "TMC_PDN", 11: "TMC_UART_TX", 12: "GPIO2", 13: "VBAT_MEDIDA", 14: "5V_DEVKIT",
             15: "GND", 16: None}
DEVKIT_J3 = {1: "GND", 2: None, 3: None, 4: "PASO_EN", 5: "PASO_DIR", 6: "PASO_STEP", 7: "CAN0_TX",
             8: "CAN0_RX", 9: "CAN1_TX", 10: "CAN1_RX", 11: None, 12: "GND", 13: None, 14: None, 15: "GND", 16: None}

COMPONENTES = [
    # --- ESP32-C6-DevKitC-1 (antena fuera de la placa por el borde superior) ---
    ("J2", SOCK16, "DevKit J1 (izq.)", 9.0, 1.575, 0, DEVKIT_J1, "tira hembra 1x16 2,54 mm"),
    ("J3", SOCK16, "DevKit J3 (der.)", 31.86, 1.575, 0, DEVKIT_J3, "tira hembra 1x16 2,54 mm"),
    # --- CAN0: bus privado del radar (TJA1051T/3; pin 8 = S, a masa = modo normal) ---
    ("U2", SOIC8, "TJA1051T/3", 44.5, 8.0, 0,
     {1: "CAN0_TX", 2: "GND", 3: "+5V", 4: "CAN0_RX", 5: "3V3", 6: "PRIV_L", 7: "PRIV_H", 8: "GND"}, "C38695"),
    ("C4", C0805, "100nF", 38.6, 8.6, 0, {1: "+5V", 2: "GND"}, "C49678"),
    ("C5", C0805, "100nF", 50.2, 10.2, 0, {1: "3V3", 2: "GND"}, "C49678"),
    ("R4", R0805, "120", 50.2, 6.2, 0, {1: "PRIV_H", 2: "PRIV_TERM"}, "C17437"),
    ("JP1", HDR2, "TERM PRIV", 54.0, 4.6, 0, {1: "PRIV_TERM", 2: "PRIV_L"}, "a mano: puente cerrado"),
    # --- CAN1: bus del coche (diagnóstico) ---
    ("U3", SOIC8, "TJA1051T/3", 44.5, 22.0, 0,
     {1: "CAN1_TX", 2: "GND", 3: "+5V", 4: "CAN1_RX", 5: "3V3", 6: "CAR_L", 7: "CAR_H", 8: "GND"}, "C38695"),
    ("C6", C0805, "100nF", 38.6, 22.6, 0, {1: "+5V", 2: "GND"}, "C49678"),
    ("C7", C0805, "100nF", 50.2, 24.2, 0, {1: "3V3", 2: "GND"}, "C49678"),
    ("R5", R0805, "120", 50.2, 20.2, 0, {1: "CAR_H", 2: "CAR_TERM1"}, "C17437"),
    ("JP2", HDR2, "TERM COCHE 1", 54.0, 18.6, 0, {1: "CAR_TERM1", 2: "CAR_L"}, "a mano: puente cerrado"),
    ("R6", R0805, "120", 50.2, 28.4, 0, {1: "CAR_H", 2: "CAR_TERM2"}, "C17437"),
    ("JP3", HDR2, "TERM COCHE 2", 57.8, 18.6, 0, {1: "CAR_TERM2", 2: "CAR_L"}, "a mano: puente cerrado si no hay 120 externa"),
    # --- Radar: bornas en el borde derecho (cable entrando por la derecha) ---
    ("J5", TERM4, "RADAR CAN", 94.5, 28.0, 90,
     {4: "PRIV_H", 3: "PRIV_L", 2: "CAR_H", 1: "CAR_L"}, "a mano: Dorabo DB128V-5.08-4P C2915641"),
    ("J4", TERM2, "RADAR 12V", 94.5, 41.0, 90, {2: "RADAR_12V", 1: "GND"}, "a mano: Dorabo DB128V-5.08-2P C2915639"),
    ("F2", "fusible", "1A radar", 60.0, 47.0, 0, {1: "VBAT", 2: "RADAR_12V"}, "a mano: Xucheng BLX-A C3131 + fusible 5x20 1 A"),
    # --- Alimentación (abajo a la izquierda) ---
    ("J1", TERM2, "BATERIA 12V", 5.3, 66.0, 270, {1: "VIN_BAT", 2: "GND"}, "a mano: Dorabo DB128V-5.08-2P C2915639"),
    ("F1", "fusible", "3A general", 15.3, 77.0, 0, {1: "VIN_BAT", 2: "VIN_F"}, "a mano: Xucheng BLX-A C3131 + fusible 5x20 3 A"),
    ("D1", DSMB, "SS54B", 20.0, 86.5, 0, {1: "VBAT", 2: "VIN_F"}, "C18199181"),
    ("D2", DSMB, "SMBJ15A", 19.5, 66.5, 0, {1: "VBAT", 2: "GND"}, "C19077569"),
    ("U1", REG, "R-78E5.0-1.0", 44.0, 68.0, 0, {1: "VBAT", 2: "GND", 3: "+5V"}, "a mano: Recom R-78E5.0-1.0 C3033024"),
    ("C1", C1206, "10uF 50V", 44.5, 73.5, 0, {1: "VBAT", 2: "GND"}, "C13585"),
    ("C2", C1206, "22uF 25V", 49.5, 73.5, 0, {1: "+5V", 2: "GND"}, "C12891"),
    ("D3", SOD123, "B5819W", 13.0, 55.0, 0, {1: "5V_DEVKIT", 2: "+5V"}, "C8598"),
    ("LED1", LED0805, "verde", 22.0, 55.0, 0, {1: "LED_K", 2: "+5V"}, "C2297"),
    ("R1", R0805, "1k", 18.5, 55.0, 0, {1: "GND", 2: "LED_K"}, "C17513"),
    ("R2", R0805, "100k", 12.0, 59.0, 0, {1: "VBAT", 2: "VBAT_MEDIDA"}, "C149504"),
    ("R3", R0805, "22k", 16.0, 59.0, 0, {1: "VBAT_MEDIDA", 2: "GND"}, "C17560"),
    ("C3", C0805, "100nF", 20.0, 59.0, 0, {1: "VBAT_MEDIDA", 2: "GND"}, "C49678"),
    # --- Motor paso a paso: zócalo StepStick (TMC2209) ---
    ("J6", SOCK8, "StepStick lógica", 66.0, 58.0, 0,
     {1: "PASO_EN", 2: "MS1", 3: "MS2", 4: "TMC_PDN", 5: None, 6: None, 7: "PASO_STEP", 8: "PASO_DIR"}, "a mano: tira hembra 1x8"),
    ("J7", SOCK8, "StepStick potencia", 78.7, 58.0, 0,
     {1: "VBAT", 2: "GND", 3: "M_2B", 4: "M_2A", 5: "M_1A", 6: "M_1B", 7: "3V3", 8: "GND"}, "a mano: tira hembra 1x8"),
    ("C8", CP8, "100u 35V", 85.5, 58.0, 0, {1: "VBAT", 2: "GND"}, "a mano: electrolítico 100 µF 35 V radial 8 mm"),
    ("C9", C0805, "100nF", 83.0, 63.5, 0, {1: "VBAT", 2: "GND"}, "C49678"),
    ("JP4", HDR2, "MS1", 60.5, 57.5, 0, {1: "MS1", 2: "3V3"}, "a mano: puente abierto = 0"),
    ("JP5", HDR2, "MS2", 60.5, 64.5, 0, {1: "MS2", 2: "3V3"}, "a mano: puente abierto = 0"),
    ("R7", R0805, "1k", 57.0, 61.0, 90, {1: "TMC_UART_TX", 2: "TMC_PDN"}, "C17513"),
    ("J8", TERM4, "MOTOR", 66.0, 89.9, 0, {1: "M_1A", 2: "M_1B", 3: "M_2A", 4: "M_2B"}, "a mano: Dorabo DB128V-5.08-4P C2915641"),
    # --- Fin de carrera, servo y expansión ---
    ("J9", HDR3, "FIN CARRERA", 40.0, 90.0, 90, {1: "3V3", 2: "FIN_CARRERA", 3: "GND"}, "a mano: tira macho 1x3"),
    ("R8", R0805, "10k", 42.0, 86.0, 0, {1: "3V3", 2: "FIN_CARRERA"}, "C17414"),
    ("C10", C0805, "100nF", 46.0, 86.0, 0, {1: "FIN_CARRERA", 2: "GND"}, "C49678"),
    ("J10", HDR3, "SERVO", 50.0, 90.0, 90, {1: "SERVO", 2: "+5V", 3: "GND"}, "a mano: tira macho 1x3 (S + -)"),
    ("C11", CP63, "100u 10V", 59.0, 78.0, 0, {1: "+5V", 2: "GND"}, "a mano: electrolítico 100 µF 10 V radial 6,3 mm"),
    ("J11", HDR8, "EXPANSION", 3.0, 12.0, 0,
     {1: "3V3", 2: "GND", 3: "+5V", 4: "GPIO2", 5: "GPIO4", 6: "GPIO5", 7: "GPIO6", 8: "GPIO7"}, "a mano: tira macho 1x8"),
    # --- Agujeros de fijación M3 ---
    ("H1", HOLE, "M3", 3.5, 3.5, 0, {}, ""),
    ("H2", HOLE, "M3", 96.5, 3.5, 0, {}, ""),
    ("H3", HOLE, "M3", 3.5, 91.5, 0, {}, ""),
    ("H4", HOLE, "M3", 96.5, 91.5, 0, {}, ""),
]

# Etiquetas de serigrafía: texto, x, y, tamaño (mm), rotación
TEXTOS = [
    ("RADAR TSS2 · placa portadora v1 · 2026-11", 62.0, 37.5, 1.2, 0),
    ("ALVAROD.ES", 62.0, 40.3, 1.2, 0),
    ("ESP32-C6-DevKitC-1", 20.4, 26.0, 1.5, 90),
    ("ANTENA FUERA ↑  ·  USB ↓", 20.4, 46.0, 1.0, 0),
    ("solo piezas bajas (cable USB)", 20.4, 50.5, 0.8, 0),
    ("TERM PRIV", 54.0, 2.2, 0.8, 0), ("TERM COCHE 1 · 2", 55.75, 16.3, 0.8, 0),
    ("MS1", 60.5, 55.3, 0.8, 0), ("MS2", 60.5, 69.0, 0.8, 0),
    ("8 (5) H priv", 83.8, 12.7, 0.9, 0), ("7 (6) L priv", 83.8, 17.8, 0.9, 0),
    ("2 (3) H coche", 83.8, 22.9, 0.9, 0), ("3 (2) L coche", 83.8, 28.0, 0.9, 0),
    ("5 (8) +12V", 84.8, 35.3, 0.9, 0), ("4 (1) GND", 84.8, 41.0, 0.9, 0),
    ("RADAR · pin (oficial)", 85.5, 7.8, 0.8, 0),   # pin del conector del radar mirado de frente; entre paréntesis, el del manual
    ("+12V", 13.0, 66.0, 0.8, 0), ("GND", 13.0, 71.1, 0.8, 0),
    ("1A", 66.0, 86.0, 0.9, 0), ("1B", 71.1, 86.0, 0.9, 0), ("2A", 76.2, 86.0, 0.9, 0), ("2B", 81.3, 86.0, 0.9, 0),
    ("3V3 SIG GND", 42.5, 93.0, 0.8, 0), ("S + -", 52.5, 93.0, 0.8, 0),
    ("3V3", 5.6, 12.0, 0.8, 0), ("GND", 5.6, 14.54, 0.8, 0), ("5V", 5.6, 17.08, 0.8, 0), ("IO2", 5.6, 19.62, 0.8, 0),
    ("IO4", 5.6, 22.16, 0.8, 0), ("IO5", 5.6, 24.7, 0.8, 0), ("IO6", 5.6, 27.24, 0.8, 0), ("IO7", 5.6, 29.78, 0.8, 0),
    ("TMC2209 · EN arriba izq.", 72.35, 53.8, 0.9, 0),
]


def huella_fusible(board, ref):
    """Portafusibles 5x20 de una pieza (Xucheng BLX-A, LCSC C3131): 2 patas a 22 ± 0,5 mm."""
    fp = P.FOOTPRINT(board)
    fp.SetFPID(P.LIB_ID("radar", "Fuseholder_5x20_BLX-A_P22mm"))
    for num, x in (("1", 0.0), ("2", 22.0)):
        pad = P.PAD(fp)
        pad.SetNumber(num)
        pad.SetAttribute(P.PAD_ATTRIB_PTH)
        pad.SetShape(P.PAD_SHAPE_CIRCLE)
        pad.SetSize(P.VECTOR2I_MM(3.6, 3.6))
        pad.SetDrillSize(P.VECTOR2I_MM(2.2, 2.2))   # pata plana 1,5 x 0,35 mm con tolerancia de ± 0,5 mm
        pad.SetLayerSet(pad.PTHMask())
        pad.SetFPRelativePosition(P.VECTOR2I_MM(x, 0))
        fp.Add(pad)
    for capa, margen in ((P.F_SilkS, 0.0), (P.F_CrtYd, 0.5)):
        r = P.PCB_SHAPE(fp)
        r.SetShape(P.SHAPE_T_RECT)
        r.SetStart(P.VECTOR2I_MM(-3.5 - margen, -4.5 - margen))
        r.SetEnd(P.VECTOR2I_MM(25.5 + margen, 4.5 + margen))
        r.SetLayer(capa)
        r.SetWidth(P.FromMM(0.12 if capa == P.F_SilkS else 0.05))
        fp.Add(r)
    fp.Reference().SetFPRelativePosition(P.VECTOR2I_MM(11.0, -5.6))
    fp.Value().SetFPRelativePosition(P.VECTOR2I_MM(11.0, 0.0))
    fp.Value().SetLayer(P.F_Fab)
    return fp


def ampliar_taladros_bornas(fp):
    """Las bornas Dorabo DB128V piden agujero de 1,6 mm (la huella Phoenix trae 1,3 mm)."""
    for pad in fp.Pads():
        pad.SetDrillSize(P.VECTOR2I_MM(1.6, 1.6))
        pad.SetSize(P.VECTOR2I_MM(3.0, 3.0))


def construir():
    ruta_pcb = os.path.join(AQUI, NOMBRE + ".kicad_pcb")
    board = P.NewBoard(ruta_pcb)
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)

    redes = {}

    def red(nombre):
        if nombre not in redes:
            n = P.NETINFO_ITEM(board, nombre)
            board.Add(n)
            redes[nombre] = n
        return redes[nombre]

    for ref, lib, valor, x, y, rot, pads, nota in COMPONENTES:
        if lib == "fusible":
            fp = huella_fusible(board, ref)
        else:
            fp = P.FootprintLoad(os.path.join(LIB, lib[0] + ".pretty"), lib[1])
            if lib in (TERM2, TERM4):
                ampliar_taladros_bornas(fp)
        fp.SetReference(ref)
        fp.SetValue(valor)
        if re.fullmatch(r"C\d+", nota):
            fp.SetField("LCSC", nota)
            fp.SetField("Montaje", "JLC")
            fp.SetField("RotJLC", "0")
        else:
            fp.SetField("Montaje", "a mano")
            if nota:
                fp.SetField("Nota", nota.removeprefix("a mano: "))
        if ref.startswith("JP"):                              # ya llevan etiqueta propia (TERM, MS1...)
            fp.Reference().SetVisible(False)
        for campo in ("LCSC", "Montaje", "RotJLC", "Nota"):   # datos para la BOM: que no se impriman
            if fp.HasField(campo):
                fp.GetField(campo).SetVisible(False)
        fp.SetPosition(mm(x, y))
        fp.SetOrientationDegrees(rot)
        board.Add(fp)
        for pad in fp.Pads():
            nombre = pads.get(int(pad.GetNumber())) if pad.GetNumber().isdigit() else None
            if nombre:
                pad.SetNet(red(nombre))

    # contorno de la placa
    borde = P.PCB_SHAPE(board)
    borde.SetShape(P.SHAPE_T_RECT)
    borde.SetStart(mm(0, 0))
    borde.SetEnd(mm(ANCHO, ALTO))
    borde.SetLayer(P.Edge_Cuts)
    borde.SetWidth(P.FromMM(0.1))
    board.Add(borde)

    # siluetas de los módulos en serigrafía
    for x1, y1, x2, y2 in ((7.73, 0.25, 33.13, 51.8),          # ESP32-C6-DevKitC-1 (25,4 x 51,8 mm; borde de antena = borde de placa)
                           (64.73, 56.73, 79.97, 77.05)):      # StepStick (15,24 x 20,32 mm)
        r = P.PCB_SHAPE(board)
        r.SetShape(P.SHAPE_T_RECT)
        r.SetStart(mm(x1, y1))
        r.SetEnd(mm(x2, y2))
        r.SetLayer(P.F_SilkS)
        r.SetWidth(P.FromMM(0.15))
        board.Add(r)

    for texto, x, y, tam, rot in TEXTOS:
        t = P.PCB_TEXT(board)
        t.SetText(texto)
        t.SetPosition(mm(x, y))
        t.SetLayer(P.F_SilkS)
        t.SetTextSize(P.VECTOR2I_MM(tam, tam))
        t.SetTextThickness(P.FromMM(max(0.12, tam * 0.15)))
        t.SetTextAngleDegrees(rot)
        board.Add(t)

    P.SaveBoard(ruta_pcb, board)
    P.ExportSpecctraDSN(board, os.path.join(AQUI, NOMBRE + ".dsn"))
    print(f"{len(COMPONENTES)} componentes, {len(redes)} redes -> {ruta_pcb}")
    return board


if __name__ == "__main__":
    construir()
