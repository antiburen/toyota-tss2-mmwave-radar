"""Colocación para JLCPCB a partir de sus propias huellas (librería EasyEDA/LCSC).

JLCPCB coloca cada pieza con la huella de su librería: el punto Mid X/Y del CPL es el origen de ESA huella y el giro
se aplica a ESA huella tal como está dibujada. Muchas veces no coinciden con KiCad: en las tiras de pines KiCad pone el
origen en el pin 1 y la tira en vertical, y la de JLCPCB lo tiene en el centro y en horizontal (se veía todo descolocado
en la vista previa del montaje completo, 2026-11-06). Aquí se baja la huella de JLCPCB, se compara pin a pin con la de
KiCad y se saca el centro y el giro que las hacen coincidir.

Las huellas bajadas se guardan en fabricacion/huellas_jlc/LCSC.json para no volver a pedirlas.
"""
import json
import math
import os
import re
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(AQUI, "fabricacion", "huellas_jlc")
URL = "https://easyeda.com/api/products/{}/svgs"
UNIDAD = 0.254          # EasyEDA dibuja en unidades de 10 mil
TOLERANCIA_MM = 0.25    # error máximo pin a pin para dar el ajuste por bueno


def huella(lcsc):
    """Origen y pines de la huella de JLCPCB, en mm con el eje y hacia abajo: {"origen": [x, y], "pines": {n: [x, y]}}."""
    ruta = os.path.join(CACHE, lcsc + ".json")
    if os.path.exists(ruta):
        return json.load(open(ruta, encoding="utf-8"))
    pet = urllib.request.Request(URL.format(lcsc), headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    datos = json.load(urllib.request.urlopen(pet, timeout=30))
    svg = next(r["svg"] for r in datos["result"] if r.get("docType") == 4)   # 4 = huella (2 = símbolo)
    origen = [float(v) * UNIDAD for v in re.search(r'c_origin="([^"]+)"', svg).group(1).split(",")]
    pines = {}
    for m in re.finditer(r'<g c_partid="part_pad"[^>]*>', svg):
        g = m.group(0)
        num = re.search(r'number="([^"]*)"', g).group(1)
        x, y = (float(v) * UNIDAD for v in re.search(r'c_origin="([^"]+)"', g).group(1).split(","))
        pines.setdefault(num, [x, y])
    resultado = {"origen": origen, "pines": pines}
    os.makedirs(CACHE, exist_ok=True)
    json.dump(resultado, open(ruta, "w", encoding="utf-8"), indent=1)
    return resultado


def colocar(pines_kicad, lcsc):
    """Centro y giro para el CPL.

    pines_kicad: {número: (x, y)} en mm, coordenadas de la placa (y hacia abajo).
    Devuelve (x, y, giro, error_mm, pines_comparados) con x, y en coordenadas de la placa (y hacia abajo) y el giro en
    grados en el sentido del CPL de JLCPCB (antihorario visto desde arriba), o None si no hay pines en común.
    """
    h = huella(lcsc)
    comunes = [n for n in pines_kicad if n in h["pines"]]
    if not comunes:
        return None
    ox, oy = h["origen"]
    # todo con el eje y hacia arriba para que el giro antihorario sea el habitual
    jlc = {n: (h["pines"][n][0] - ox, -(h["pines"][n][1] - oy)) for n in comunes}
    kic = {n: (pines_kicad[n][0], -pines_kicad[n][1]) for n in comunes}
    mejor = None
    for giro in (0, 90, 180, 270):
        c, s = round(math.cos(math.radians(giro))), round(math.sin(math.radians(giro)))
        rot = {n: (c * x - s * y, s * x + c * y) for n, (x, y) in jlc.items()}
        # origen de la huella de JLCPCB = media de (pin en KiCad - pin girado)
        px = sum(kic[n][0] - rot[n][0] for n in comunes) / len(comunes)
        py = sum(kic[n][1] - rot[n][1] for n in comunes) / len(comunes)
        error = max(math.hypot(kic[n][0] - rot[n][0] - px, kic[n][1] - rot[n][1] - py) for n in comunes)
        if mejor is None or error < mejor[3]:
            mejor = (px, -py, giro, error, len(comunes))
    return mejor
