"""Pistas A del radar (0x180–0x18F) sacadas del candump, INCLUIDAS las que pantalla.py descarta (VALID=0 y puntuación ≤ 50).
Solo las que se mueven (|v| ≥ VMIN, por defecto 0,5 m/s) y están a menos de DIST m.
Uso: pistas_crudas.py log HH:MM:SS HH:MM:SS [DIST] [DBC] [VMIN]"""
import math, sys, time
import cantools
ruta, a, b = sys.argv[1:4]
dist = float(sys.argv[4]) if len(sys.argv) > 4 else 60
VMIN = float(sys.argv[6]) if len(sys.argv) > 6 else 0.5
db = cantools.database.load_file(sys.argv[5] if len(sys.argv) > 5 else "radar_tss2.dbc")
ini = fin = None
ult = {}
for l in open(ruta):
    try:
        ts, canal, trama = l.split()
        ide, d = trama.split("#")
        ide = int(ide, 16)
    except ValueError:
        continue
    if canal != "can1" or not 0x180 <= ide <= 0x18F:
        continue
    t = float(ts[1:-1])
    if ini is None:
        dia = time.strftime("%Y-%m-%d", time.localtime(t))
        ini, fin = (time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S")) for h in (a, b))
    if t < ini:
        continue
    if t > fin:
        break
    s = db.decode_message(ide, bytes.fromhex(d))
    if s["LONG_DIST"] >= dist or abs(s["REL_SPEED"]) < VMIN:
        continue
    seg = int(t)
    if ult.get(ide) == seg:
        continue
    ult[ide] = seg
    y = -s["LAT_DIST"]                      # + = izquierda, como en pantalla.py
    print(time.strftime("%H:%M:%S", time.localtime(t)), f"pista {ide - 0x180:2d} VALID {s['VALID']}  x{s['LONG_DIST']:5.1f} "
          f"y{y:+5.1f} ang{math.degrees(math.atan2(y, s['LONG_DIST'])):+4.0f}°  v{s['REL_SPEED']:+.1f}")
