"""Convierte rlogs en series por ciclo del radar (pickle), con las señales del coche en ese momento.

Uso: python -I extraer_series.py <cereal> <dbc_2017> <dbc_nodsu> <salida.pkl> rlog1.zst [...]
Cada ciclo: {"seg", "t", "coche": {...}, "radar": {id: bytes}} con los mensajes del radar del bus 1
que comparten contador con 0x180 (pistas, C, 1A0-1A3) más los últimos 0x3D0-0x3D3, 0x450 y 0x123.
"""
import io
import os
import pickle
import sys

import cantools
import capnp
import zstandard

capnp.remove_import_hook()
cereal = os.path.abspath(sys.argv[1])
log = capnp.load(os.path.join(cereal, "log.capnp"), imports=[cereal])
db = cantools.database.load_file(sys.argv[2], strict=False)
db.add_dbc_file(sys.argv[3])
SALIDA = sys.argv[4]
DEC0 = {  # id en bus 0/2 -> (mensaje, {señal: nombre corto})
    0xB4: ("SPEED", {"SPEED": "vel"}),
    0x24: ("KINEMATICS", {"YAW_RATE": "guinada", "ACCEL_X": "ax", "ACCEL_Y": "ay"}),
    0x25: ("STEER_ANGLE_SENSOR", {"STEER_ANGLE": "volante"}),
    0x3BC: ("GEAR_PACKET", {"GEAR": "marcha"}),
    0x226: ("BRAKE_MODULE", {"BRAKE_PRESSED": "freno"}),
    0x343: ("ACC_CONTROL", {"ACCEL_CMD": "acc_cmd"}),
}
msgs0 = {}
for ident, (nombre, señales) in DEC0.items():
    try:
        msgs0[ident] = (db.get_message_by_name(nombre), señales)
    except KeyError:
        pass
LENTOS = {0x3D0, 0x3D1, 0x3D2, 0x3D3, 0x450, 0x123}
CICLO = set(range(0x180, 0x1BC))

ciclos = []
for ruta in sys.argv[5:]:
    seg = os.path.basename(ruta).replace(".rlog.zst", "")
    datos = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(open(ruta, "rb").read())).read()
    coche, lentos, actual, cnt_actual, t_actual = {}, {}, {}, None, None
    for ev in log.Event.read_multiple_bytes(datos):
        if ev.which() != "can":
            continue
        t = ev.logMonoTime / 1e9
        for m in ev.can:
            d = bytes(m.dat)
            if m.src in (0, 2) and m.address in msgs0:
                msg, señales = msgs0[m.address]
                try:
                    v = msg.decode(d, decode_choices=False)
                    for s, corto in señales.items():
                        coche[corto] = v[s]
                except Exception:
                    pass
            elif m.src == 1:
                if m.address in LENTOS:
                    lentos[m.address] = d
                elif m.address in CICLO:
                    if m.address == 0x180 and d[0] != cnt_actual:
                        if actual:
                            ciclos.append({"seg": seg, "t": t_actual, "coche": dict(coche),
                                           "radar": {**lentos, **actual}})
                        actual, cnt_actual, t_actual = {}, d[0], t
                    if d[0] == cnt_actual:
                        actual[m.address] = d
    print(seg, len(ciclos), flush=True)

with open(SALIDA, "wb") as f:
    pickle.dump(ciclos, f)
print("ciclos:", len(ciclos))
