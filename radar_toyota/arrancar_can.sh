#!/bin/bash
# Levanta can0 y can1 a 500 kbit/s (o a la velocidad que se pase como argumento).
#   ./arrancar_can.sh            500 kbit/s
#   ./arrancar_can.sh 250000     otra velocidad
VELOCIDAD="${1:-500000}"

for c in can0 can1; do
    if ! ip link show "$c" > /dev/null 2>&1; then
        echo "No existe $c. ¿Instalaste el HAT y reiniciaste? Mira: dmesg | grep -i mcp"
        exit 1
    fi
    sudo ip link set "$c" down 2> /dev/null
    sudo ip link set "$c" type can bitrate "$VELOCIDAD" restart-ms 100
    sudo ip link set "$c" txqueuelen 1000
    sudo ip link set "$c" up
done

for c in can0 can1; do
    echo "== $c =="
    ip -details -statistics link show "$c" | grep -E "state|bitrate|RX:|TX:|re-started" -A1 | grep -v "^--"
done
echo
echo "Si sale 'ERROR-PASSIVE' o 'BUS-OFF' en algún canal: revisa H/L (prueba a cruzarlos), la masa común y las resistencias de 120 Ω."
