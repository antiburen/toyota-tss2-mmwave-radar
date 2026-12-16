"""Del diseño a los ficheros de JLCPCB (con el Python de KiCad).

  python fabricar.py preparar   -> radar_portadora_rutear.dsn (clases de pista para Freerouting)
  python fabricar.py importar   -> importa radar_portadora_rutear.ses, añade planos de masa y guarda
                                   radar_portadora_ruteada.kicad_pcb
  python fabricar.py exportar   -> fabricacion/: Gerber + taladros (zip), BOM y CPL para el montaje SMD

Flujo: generar_placa.py -> preparar -> Freerouting (dsn -> ses) -> importar -> exportar
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile

import pcbnew as P

import huellas_jlc

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(AQUI, "radar_portadora")
RUTEADA = BASE + "_ruteada.kicad_pcb"
KICAD_CLI = (os.environ.get("KICAD_CLI") or shutil.which("kicad-cli")
             or os.path.expandvars("%LOCALAPPDATA%/Programs/KiCad/10.0/bin/kicad-cli.exe"))
SALIDA = os.path.join(AQUI, "fabricacion")

# Clases de pista (µm): nombre, ancho, separación, redes
CLASES = [
    ("potencia", 1000, 300, ["VIN_BAT", "VIN_F", "VBAT", "RADAR_12V", "GND", "+5V", "5V_DEVKIT"]),
    ("motor", 800, 300, ["M_1A", "M_1B", "M_2A", "M_2B"]),
    ("can", 400, 250, ["PRIV_H", "PRIV_L", "CAR_H", "CAR_L", "PRIV_TERM", "CAR_TERM1", "CAR_TERM2"]),
]
ANCHO_RESTO, SEP_RESTO = 250, 200
VIAS_GRUESAS = {"VBAT", "VIN_F", "VIN_BAT", "RADAR_12V", "+5V", "5V_DEVKIT", "GND"}


def preparar():
    board = P.LoadBoard(BASE + ".kicad_pcb")
    dsn = BASE + "_rutear.dsn"
    P.ExportSpecctraDSN(board, dsn)
    texto = open(dsn, encoding="utf-8").read()
    m = re.search(r"\(class kicad_default (.*?)\(circuit", texto, re.S)
    todas = m.group(1).split()
    especiales = {n for _, _, _, redes in CLASES for n in redes}
    resto = [n for n in todas if n not in especiales]

    def clase(nombre, redes, ancho, sep):
        return (f"    (class {nombre} {' '.join(redes)}\n"
                f"      (circuit\n        (use_via \"Via[0-1]_600:300_um\")\n      )\n"
                f"      (rule\n        (width {ancho})\n        (clearance {sep})\n      )\n    )\n")

    bloque = re.search(r"    \(class kicad_default .*?\n    \)\n", texto, re.S)
    nuevas = clase("kicad_default", resto, ANCHO_RESTO, SEP_RESTO)
    for nombre, ancho, sep, redes in CLASES:
        presentes = [n for n in redes if n in todas]
        if presentes:
            nuevas += clase(nombre, presentes, ancho, sep)
    texto = texto[:bloque.start()] + nuevas + texto[bloque.end():]
    open(dsn, "w", encoding="utf-8").write(texto)
    print(f"{dsn}: {len(todas)} redes; clases: " + ", ".join(f"{n} {a/1000:.2f} mm" for n, a, _, _ in CLASES))


def plano_masa(board, capa):
    red = board.FindNet("GND")
    zona = P.ZONE(board)
    zona.SetLayer(capa)
    zona.SetNetCode(red.GetNetCode())
    zona.SetLocalClearance(P.FromMM(0.4))
    zona.SetMinThickness(P.FromMM(0.25))
    zona.SetPadConnection(P.ZONE_CONNECTION_THT_THERMAL)   # SMD macizo, agujero pasante con alivio térmico
    zona.SetThermalReliefGap(P.FromMM(0.5))
    zona.SetThermalReliefSpokeWidth(P.FromMM(0.6))
    caja = board.GetBoardEdgesBoundingBox()
    ol = zona.Outline()
    ol.NewOutline()
    for x, y in ((caja.GetLeft(), caja.GetTop()), (caja.GetRight(), caja.GetTop()),
                 (caja.GetRight(), caja.GetBottom()), (caja.GetLeft(), caja.GetBottom())):
        ol.Append(x, y)
    board.Add(zona)


def importar():
    board = P.LoadBoard(BASE + ".kicad_pcb")
    ses = BASE + "_rutear.ses"
    if not P.ImportSpecctraSES(board, ses):
        sys.exit(f"No se pudo importar {ses}")
    # Freerouting estrecha a 0,187 mm algunas señales entre pines: JLCPCB fabrica desde 0,127 mm
    board.GetDesignSettings().m_TrackMinWidth = P.FromMM(0.15)
    # vías de las redes de potencia más gruesas (hasta ~2 A por VBAT)
    for via in [t for t in board.GetTracks() if t.Type() == P.PCB_VIA_T]:
        if via.GetNetname() in VIAS_GRUESAS:
            via.SetWidth(P.FromMM(0.9))
            via.SetDrill(P.FromMM(0.45))
    # masas de las tiras pequeñas: unión maciza al plano (las pistas vecinas tapan radios del alivio térmico)
    for fp in board.GetFootprints():
        if fp.GetReference() in ("J9", "J10"):
            for pad in fp.Pads():
                if pad.GetNetname() == "GND":
                    pad.SetLocalZoneConnection(P.ZONE_CONNECTION_FULL)
    for capa in (P.F_Cu, P.B_Cu):
        plano_masa(board, capa)
    P.ZONE_FILLER(board).Fill(board.Zones())
    P.SaveBoard(RUTEADA, board)
    pistas = [t for t in board.GetTracks() if t.Type() == P.PCB_TRACE_T]
    vias = [t for t in board.GetTracks() if t.Type() == P.PCB_VIA_T]
    print(f"{RUTEADA}: {len(pistas)} pistas, {len(vias)} vías, planos de masa en las dos caras")


def exportar():
    os.makedirs(SALIDA, exist_ok=True)
    gerber = os.path.join(SALIDA, "gerber")
    os.makedirs(gerber, exist_ok=True)
    capas = "F.Cu,B.Cu,F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
    subprocess.run([KICAD_CLI, "pcb", "export", "gerbers", "--layers", capas, "--subtract-soldermask",
                    "-o", gerber, RUTEADA], check=True)
    subprocess.run([KICAD_CLI, "pcb", "export", "drill", "--format", "excellon", "--drill-origin", "absolute",
                    "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2", "-o", gerber + os.sep,
                    RUTEADA], check=True)
    zip_ruta = os.path.join(SALIDA, "radar_portadora_gerber.zip")
    with zipfile.ZipFile(zip_ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gerber)):
            z.write(os.path.join(gerber, f), f)

    print(zip_ruta)
    # BOM y CPL: solo SMD (montaje mixto) y, aparte, con las de agujero pasante también (para comparar precio)
    board = P.LoadBoard(RUTEADA)
    bom_cpl(board, {}, "")
    bom_cpl(board, LCSC_AGUJERO_PASANTE, "_completo")


# Agujero pasante que también puede soldar JLCPCB (variante «_completo»): ref -> LCSC.
# Todas son «extendidas» (no hay básicas de agujero pasante); comprobado en jlcpcb.com el 2026-11-03.
# Fuera de la lista (se ponen a mano): los fusibles de vidrio y los puentes de las tiras JP.
LCSC_AGUJERO_PASANTE = {
    "J1": "C2915639", "J4": "C2915639",    # borna 2 polos 5,08 mm (Dorabo DB128V)
    "J5": "C2915641", "J8": "C2915641",    # borna 4 polos 5,08 mm
    "J2": "C7499334", "J3": "C7499334",    # tira hembra 1x16 2,54 mm (ESP32-C6-DevKitC-1)
    "J6": "C27438", "J7": "C27438",        # tira hembra 1x8 2,54 mm (TMC2209)
    "JP1": "C492401", "JP2": "C492401", "JP3": "C492401", "JP4": "C492401", "JP5": "C492401",  # macho 1x2
    "J9": "C2937625", "J10": "C2937625",   # macho 1x3
    "J11": "C492407",                      # macho 1x8
    "F1": "C3131", "F2": "C3131",          # portafusibles 5x20 BLX-A (patas a 22 mm)
    "U1": "C22371890",                     # R-78E5.0-1.0 de YLPTEC (el Recom C3033024 está agotado)
    "C8": "C112510",                       # 100 µF 50 V Ø8 paso 3,5
    "C11": "C47891",                       # 100 µF 50 V Ø6,3 paso 2,5
}


# Piezas cuya huella de JLCPCB numera los pines distinto que la de KiCad: pin de KiCad -> pin de JLCPCB.
# LED C2297: en KiCad el 1 es el cátodo; en la de JLCPCB el cátodo (lado del chaflán y del triángulo) es el 2.
PINES_JLC = {"C2297": {"1": "2", "2": "1"}}


def colocacion_jlc(fp, lcsc):
    """(x, y, giro) en mm de la placa para el CPL: centro y giro de la huella de JLCPCB que hacen coincidir sus pines
    con los de KiCad (huellas_jlc.py). Si no se puede (sin red, sin pines en común o no encajan), el origen de KiCad
    más el campo RotJLC, como antes, avisando."""
    mapa = PINES_JLC.get(lcsc, {})
    pines = {mapa.get(p.GetNumber(), p.GetNumber()): (P.ToMM(p.GetPosition().x), P.ToMM(p.GetPosition().y))
             for p in fp.Pads() if p.GetNumber()}
    try:
        r = huellas_jlc.colocar(pines, lcsc)
    except Exception as e:  # noqa: BLE001 (red, formato): se avisa y se sigue con lo de antes
        r = None
        print(f"  {fp.GetReference()}: no se pudo leer la huella de JLCPCB {lcsc} ({e})")
    if r is not None and r[3] <= huellas_jlc.TOLERANCIA_MM:
        return r[0], r[1], r[2]
    if r is not None:
        print(f"  {fp.GetReference()}: la huella de JLCPCB {lcsc} no encaja ({r[3]:.2f} mm): se usa el origen de KiCad")
    rot_jlc = float(fp.GetFieldText("RotJLC") or 0) if fp.HasField("RotJLC") else 0.0
    pos = fp.GetPosition()
    return P.ToMM(pos.x), P.ToMM(pos.y), fp.GetOrientationDegrees() + rot_jlc


def ascii_jlc(texto):
    """Sin acentos ni símbolos: JLCPCB no lee bien el UTF-8 del BOM («lógica» salía «l贸gica»)."""
    texto = unicodedata.normalize("NFKD", texto.replace("µ", "u").replace("·", "-"))
    return texto.encode("ascii", "ignore").decode()


def bom_cpl(board, extra, sufijo):
    origen = board.GetBoardEdgesBoundingBox()
    grupos, cpl, nativo = {}, [], []
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        if fp.GetFieldText("Montaje") == "JLC":
            lcsc = fp.GetFieldText("LCSC")
        elif ref in extra:
            lcsc = extra[ref]
        else:
            continue
        # una línea por pieza (LCSC + huella): si no, JLCPCB avisa de líneas repetidas para la misma pieza
        clave = (fp.GetFPID().GetLibItemName().wx_str(), lcsc)
        grupos.setdefault(clave, []).append((ref, fp.GetValue()))
        x, y, giro = colocacion_jlc(fp, lcsc)
        cpl.append([ref, f"{x - P.ToMM(origen.GetLeft()):.3f}mm", f"{P.ToMM(origen.GetBottom()) - y:.3f}mm", "Top",
                    f"{giro % 360:.0f}"])
        pos = fp.GetPosition()   # sin correcciones de JLCPCB, como el .pos de KiCad (para PCBWay)
        nativo.append([ref, f"{P.ToMM(pos.x - origen.GetLeft()):.3f}mm", f"{P.ToMM(origen.GetBottom() - pos.y):.3f}mm",
                       "Top", f"{fp.GetOrientationDegrees() % 360:.0f}"])
    with open(os.path.join(SALIDA, f"BOM_JLCPCB{sufijo}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC"])
        for (huella, lcsc), piezas in grupos.items():
            valores = list(dict.fromkeys(v for _, v in piezas))     # sin repetir, en orden
            w.writerow([ascii_jlc(" / ".join(valores)), ",".join(r for r, _ in piezas), huella, lcsc])
    with open(os.path.join(SALIDA, f"CPL_JLCPCB{sufijo}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(cpl)
    with open(os.path.join(SALIDA, f"CPL_KiCad{sufijo}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(nativo)
    print(f"BOM_JLCPCB{sufijo}: {sum(len(r) for r in grupos.values())} piezas en {len(grupos)} líneas · "
          f"CPL: {len(cpl)} posiciones")


if __name__ == "__main__":
    {"preparar": preparar, "importar": importar, "exportar": exportar}[sys.argv[1]]()
