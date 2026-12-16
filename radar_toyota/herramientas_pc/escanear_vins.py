"""Baja un fragmento por dispositivo de los Corolla TSS2 de commaCarSegments y anota VIN y firmwares.

Uso: python -I escanear_vins.py <carpeta_cereal> <database.json> <carpeta_descargas> <salida.tsv>
Conserva el rlog solo si el VIN parece europeo (SB1, NMT, VNK, J con radar 8821F3301200...); borra el resto.
"""
import concurrent.futures
import json
import os
import sys
import urllib.request

import capnp
import zstandard

capnp.remove_import_hook()
cereal = os.path.abspath(sys.argv[1])
log = capnp.load(os.path.join(cereal, "log.capnp"), imports=[cereal])
db = json.load(open(sys.argv[2]))
carpeta = sys.argv[3]
salida = sys.argv[4]
os.makedirs(carpeta, exist_ok=True)
BASE = "https://huggingface.co/datasets/commaai/commaCarSegments/resolve/main/segments/"
EUROPA = ("SB1", "NMT", "VNK", "TMB", "SJN")

segmentos = {}
for clave in ("TOYOTA_COROLLA_TSS2", "TOYOTA COROLLA TSS2 2019"):
    for s in db[clave]:
        segmentos.setdefault(s.split("/")[0], s)


def revisar(seg):
    disp, ruta, num = seg.split("/")[:3]
    url = f"{BASE}{disp}/{ruta}/{num}/rlog.zst"
    destino = os.path.join(carpeta, f"{disp}_{ruta}_{num}.rlog.zst")
    try:
        urllib.request.urlretrieve(url, destino)
        datos = zstandard.ZstdDecompressor().stream_reader(open(destino, "rb")).read()
        vin = radar = camara = modelo = ""
        for ev in log.Event.read_multiple_bytes(datos):
            if ev.which() == "carParams":
                cp = ev.carParams
                vin, modelo = cp.carVin, cp.carFingerprint
                for fw in cp.carFw:
                    if fw.address == 0x750 and fw.subAddress == 15:
                        radar = bytes(fw.fwVersion).strip(b"\x00").decode("latin1")
                    if fw.address == 0x750 and fw.subAddress == 109:
                        camara = bytes(fw.fwVersion).replace(b"\x00", b" ").decode("latin1").strip()
                break
        europeo = vin.startswith(EUROPA)
        if not europeo:
            os.remove(destino)
        return f"{seg}\t{vin}\t{modelo}\t{radar}\t{camara}\t{'EUROPA' if europeo else ''}"
    except Exception as exc:
        if os.path.exists(destino):
            os.remove(destino)
        return f"{seg}\tERROR {exc}"


with open(salida, "w", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(8) as ex:
    for i, linea in enumerate(ex.map(revisar, segmentos.values()), 1):
        f.write(linea + "\n")
        f.flush()
        if "EUROPA" in linea or i % 25 == 0:
            print(i, linea, flush=True)
print("fin", len(segmentos))
