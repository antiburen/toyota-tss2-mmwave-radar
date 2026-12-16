"""Convierte un tramo de candump (can1) en una grabación .sse.gz como la de pantalla.py, con TODAS las pistas
(válidas y no válidas, "ok" según el criterio de openpilot). Sin cantools: decodificación a mano según radar_tss2.dbc.
Uso: candump_a_sse.py log.gz HH:MM:SS HH:MM:SS salida.sse.gz   (horas del día de la grabación)
La velocidad emulada no está en el candump: sale siempre 0."""
import gzip, json, math, sys, time
ruta, a, b, salida = sys.argv[1:5]
def s(v, bits): return v - (1 << bits) if v >= 1 << (bits - 1) else v
with gzip.open(ruta, "rt") as f:                 # el día sale de la primera trama
    dia = time.strftime("%Y-%m-%d", time.localtime(float(f.readline().split()[0][1:-1])))
def hms(h): return time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S"))
ini, fin = hms(a), hms(b)
ult = {}
ciclo = 0
n = 0
with gzip.open(salida, "wt") as out:
    for l in gzip.open(ruta, "rt"):
        try:
            ts, canal, trama = l.split(); ide, d = trama.split("#"); ide = int(ide, 16)
        except ValueError:
            continue
        if canal != "can1" or not 0x180 <= ide <= 0x19F:
            continue
        t = float(ts[1:-1])
        if t < ini - 1:
            continue
        if t > fin:
            break
        ult[ide] = (t, bytes.fromhex(d))
        if ide != 0x19F or t < ini:
            continue
        ciclo += 1
        pistas = []
        for i in range(16):
            ea = ult.get(0x180 + i)
            if ea is None or t - ea[0] > 0.5:
                continue
            da = ea[1]
            x = ((da[1] << 7) | (da[2] >> 1)) * 0.01
            if x >= 255:
                continue
            y = -s((da[3] << 3) | (da[4] >> 5), 11) * 0.04
            v = s((da[5] << 4) | (da[6] >> 4), 12) * 0.025
            nueva = (da[4] >> 4) & 1
            valid = da[6] & 1
            eb = ult.get(0x190 + i)
            punt, acel = 0, None
            if eb is not None and t - eb[0] <= 0.5:
                punt = eb[1][2]; acel = s(eb[1][1] >> 1, 7)
            ok = valid == 1 or (punt > 50 and x < 255)
            pistas.append({"i": i, "x": round(x, 2), "y": round(y, 2), "v": round(v, 2),
                           "a": None if acel is None else round(acel, 2), "p": punt, "n": nueva, "ok": ok,
                           "r": round(math.hypot(x, y), 2), "ang": round(math.degrees(math.atan2(y, x)), 1)})
        dd = {"t": t, "ciclo": ciclo, "vivo": True, "velocidad": 0.0, "estado": "OK", "prefallo": "ok",
              "invalidez": 0, "pistas": pistas}
        out.write("data: " + json.dumps(dd, separators=(",", ":")) + "\n\n")
        n += 1
print(n, "ciclos")
