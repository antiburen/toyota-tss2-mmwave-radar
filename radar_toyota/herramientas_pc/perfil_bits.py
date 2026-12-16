"""Perfil de bits de los mensajes del radar en un CSV de analizar_rlog.py.

Para cada identificador: tasa de cambio de cada bit entre tramas consecutivas (0-9, 'C' = cambia casi siempre,
'.' = nunca cambia) y valor fijo de los bits que nunca cambian. Además comprueba si el byte 0 de los
mensajes 0x1B4-0x1BB coincide con el de las pistas 0x180-0x187 del mismo ciclo.
Uso: python -I perfil_bits.py <csv> [ids en hex...]
"""
import collections
import sys

filas = [l.rstrip().split(",") for l in open(sys.argv[1]).readlines()[1:]]
ids = [int(x, 16) for x in sys.argv[2:]] or [0x180, 0x190, 0x1A0, 0x1A1, 0x1A2, 0x1A3, 0x1B4, 0x1B5, 0x3D0, 0x3D1, 0x450]
tramas = collections.defaultdict(list)
for t, fich, bus, ident, d in filas:
    tramas[int(ident, 16)].append((float(t), bytes.fromhex(d)))

for i in ids:
    lista = tramas.get(i, [])
    if len(lista) < 3:
        continue
    n = len(lista[0][1]) * 8
    cambios = [0] * n
    for (_, a), (_, b) in zip(lista, lista[1:]):
        x = int.from_bytes(a, "big") ^ int.from_bytes(b, "big")
        for bit in range(n):
            if x >> (n - 1 - bit) & 1:
                cambios[bit] += 1
    total = len(lista) - 1
    simb = ""
    for bit in range(n):
        f = cambios[bit] / total
        simb += "." if f == 0 else ("C" if f > 0.95 else str(min(9, int(f * 10))))
        if bit % 8 == 7:
            simb += " "
    fijo = int.from_bytes(lista[0][1], "big")
    print(f"{i:03X} ({len(lista)} tramas)  bits por byte, MSB primero:")
    print(f"     {simb}")
    print(f"     ej: {lista[len(lista) // 2][1].hex(' ').upper()}")

# ¿byte 0 de 0x1B4+k igual al de 0x180+k en el mismo ciclo?
for k in range(8):
    a = tramas.get(0x180 + k, [])
    c = tramas.get(0x1B4 + k, [])
    iguales = sum(1 for (ta, da), (tc, dc) in zip(a, c) if da[0] == dc[0])
    if a and c:
        print(f"byte0 de {0x1B4 + k:03X} == byte0 de {0x180 + k:03X}: {iguales}/{min(len(a), len(c))}")
