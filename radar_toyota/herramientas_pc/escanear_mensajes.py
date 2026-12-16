"""Segundo escaneo de commaCarSegments: un fragmento por coche (Corolla TSS2) y resumen de los mensajes
desconocidos del radar en el bus 1, más la velocidad y la marcha del coche.

Uso: python -I escanear_mensajes.py <carpeta_cereal> <database.json> <carpeta_tmp> <salida.jsonl>
"""
import collections
import concurrent.futures
import io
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
tmp, salida = sys.argv[3], sys.argv[4]
os.makedirs(tmp, exist_ok=True)
BASE = "https://huggingface.co/datasets/commaai/commaCarSegments/resolve/main/segments/"
INTERES = {0x1A0, 0x1A1, 0x1A2, 0x1A3, 0x3D0, 0x3D1, 0x3D2, 0x3D3, 0x450, 0x123}

segmentos = {}
for clave in ("TOYOTA_COROLLA_TSS2", "TOYOTA COROLLA TSS2 2019"):
    for s in db[clave]:
        segmentos.setdefault(s.split("/")[0], s)


def revisar(seg):
    disp, ruta, num = seg.split("/")[:3]
    destino = os.path.join(tmp, f"{disp}_{ruta}_{num}.rlog.zst")
    res = {"seg": seg}
    try:
        urllib.request.urlretrieve(f"{BASE}{disp}/{ruta}/{num}/rlog.zst", destino)
        datos = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(open(destino, "rb").read())).read()
        vals = collections.defaultdict(collections.Counter)
        vel = []
        for ev in log.Event.read_multiple_bytes(datos):
            w = ev.which()
            if w == "carParams":
                cp = ev.carParams
                res["vin"] = cp.carVin[:11]
                for fw in cp.carFw:
                    if fw.address == 0x750 and fw.subAddress == 15:
                        res["radar"] = bytes(fw.fwVersion).strip(b"\x00").decode("latin1")
            elif w == "can":
                for m in ev.can:
                    d = bytes(m.dat)
                    if m.src == 1 and m.address in INTERES:
                        vals[f"{m.address:03X}"][d[1:-1].hex().upper()] += 1
                    elif m.src == 0 and m.address == 0xB4 and len(d) == 8:
                        vel.append(int.from_bytes(d[5:7], "big") * 0.01)
        res["vel_min"] = round(min(vel), 1) if vel else None
        res["vel_max"] = round(max(vel), 1) if vel else None
        res["msgs"] = {k: c.most_common(6) + [("_distintos", len(c))] for k, c in vals.items()}
    except Exception as exc:
        res["error"] = str(exc)
    finally:
        if os.path.exists(destino):
            os.remove(destino)
    return res


with open(salida, "w", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(8) as ex:
    for i, r in enumerate(ex.map(revisar, segmentos.values()), 1):
        f.write(json.dumps(r) + "\n")
        f.flush()
        if i % 50 == 0:
            print(i, flush=True)
print("fin", len(segmentos))
