"""BOM y centroid para PCBWay a partir de los de JLCPCB (PCBWay compra las piezas por fabricante y MPN).

  python pcbway.py      -> fabricacion/pcbway/BOM_PCBWay{,_completo}.csv y Centroid_PCBWay{,_completo}.csv
Los fabricantes y MPN salen de las fichas de JLCPCB/LCSC consultadas el 2026-11-03.
"""
import csv
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
FAB = os.path.join(AQUI, "fabricacion")
SALIDA = os.path.join(FAB, "pcbway")

# LCSC -> (fabricante, MPN, descripción, tipo de montaje)
PIEZAS = {
    "C13585": ("Samsung", "CL31A106KBHNNNE", "Capacitor 10uF 50V X5R 1206", "SMD"),
    "C49678": ("YAGEO", "CC0805KRX7R9BB104", "Capacitor 100nF 50V X7R 0805", "SMD"),
    "C12891": ("Samsung", "CL31A226KAHNNNE", "Capacitor 22uF 25V X5R 1206", "SMD"),
    "C18199181": ("hongjiacheng", "SS54B", "Schottky diode 5A 40V SMB", "SMD"),
    "C19077569": ("hongjiacheng", "SMBJ15A", "TVS diode 600W 15V unidirectional SMB", "SMD"),
    "C8598": ("Changjing", "B5819W SL", "Schottky diode 1A 40V SOD-123", "SMD"),
    "C2297": ("Hubei KENTO", "KT-0805G", "LED green 0805", "SMD"),
    "C17513": ("UNI-ROYAL", "0805W8F1001T5E", "Resistor 1k 1% 0805", "SMD"),
    "C149504": ("UNI-ROYAL", "0805W8F1003T5E", "Resistor 100k 1% 0805", "SMD"),
    "C17560": ("UNI-ROYAL", "0805W8F2202T5E", "Resistor 22k 1% 0805", "SMD"),
    "C17437": ("UNI-ROYAL", "0805W8F1200T5E", "Resistor 120R 1% 0805", "SMD"),
    "C17414": ("UNI-ROYAL", "0805W8F1002T5E", "Resistor 10k 1% 0805", "SMD"),
    "C38695": ("NXP", "TJA1051T/3/1J", "CAN transceiver with VIO pin, SOIC-8", "SMD"),
    "C2915639": ("DORABO", "DB128V-5.08-2P-GN-S", "Screw terminal 2P 5.08mm pitch", "THT"),
    "C2915641": ("DORABO", "DB128V-5.08-4P-GN-S", "Screw terminal 4P 5.08mm pitch", "THT"),
    "C7499334": ("Megastar", "ZX-PM2.54-1-16PY", "Female header 1x16 2.54mm straight", "THT"),
    "C27438": ("BOOMELE", "2.54-1*8PFemale", "Female header 1x8 2.54mm straight", "THT"),
    "C492401": ("XFCN", "PZ254V-11-02P", "Male header 1x2 2.54mm straight", "THT"),
    "C2937625": ("XFCN", "PZ254V-11-03P", "Male header 1x3 2.54mm straight", "THT"),
    "C492407": ("XFCN", "PZ254V-11-08P", "Male header 1x8 2.54mm straight", "THT"),
    "C3131": ("Xucheng", "5x20 BLX-A XC-7", "5x20mm fuse holder one-piece, 22mm pin spacing (no fuse)", "THT"),
    "C22371890": ("Recom", "R-78E5.0-1.0", "DC-DC 5V 1A SIP-3 (YLPTEC R-78E5.0-1.0 equivalent OK)", "THT"),
    "C112510": ("AISHI", "ERS1HM101F12OT", "Electrolytic 100uF 50V radial D8mm P3.5mm H<=12mm", "THT"),
    "C47891": ("CX", "GR107M050E12RR0VH4FP0", "Electrolytic 100uF 50V radial D6.3mm P2.5mm", "THT"),
}


def convertir(sufijo):
    with open(os.path.join(FAB, f"BOM_JLCPCB{sufijo}.csv"), encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    with open(os.path.join(SALIDA, f"BOM_PCBWay{sufijo}.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Item #", "Designator", "Qty", "Manufacturer", "Mfg Part #", "Description / Value",
                    "Package/Footprint", "Type", "LCSC #", "Your Instructions / Notes"])
        for n, fila in enumerate(filas, 1):
            fab, mpn, desc, tipo = PIEZAS[fila["LCSC"]]
            refs = fila["Designator"].split(",")
            nota = "Equivalent OK" if tipo == "SMD" and fab not in ("NXP",) else ""
            if fila["LCSC"] == "C38695":
                nota = "No substitute (MCP2562-E/SN also OK, same pinout)"
            w.writerow([n, ",".join(refs), len(refs), fab, mpn, f"{desc} ({fila['Comment']})", fila["Footprint"],
                        tipo, fila["LCSC"], nota])
    # el centroid va sin las correcciones de giro de JLCPCB (son de su librería): posición y giro de KiCad
    with open(os.path.join(FAB, f"CPL_KiCad{sufijo}.csv"), encoding="utf-8") as f, \
            open(os.path.join(SALIDA, f"Centroid_PCBWay{sufijo}.csv"), "w", newline="", encoding="utf-8-sig") as g:
        w = csv.writer(g)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for fila in csv.DictReader(f):
            w.writerow([fila["Designator"], fila["Mid X"], fila["Mid Y"], "T", fila["Rotation"]])
    print(f"BOM_PCBWay{sufijo}.csv: {len(filas)} líneas · Centroid_PCBWay{sufijo}.csv")


if __name__ == "__main__":
    os.makedirs(SALIDA, exist_ok=True)
    convertir("")
    convertir("_completo")
