#!/bin/bash
# Añade el hotspot del móvil como red wifi conocida de la Raspberry, con MÁS prioridad que el wifi de casa (10 frente a 0):
# si el hotspot del móvil está encendido al conectarse, lo elige; si no, usa el wifi de casa.
#   sudo ./configurar_wifi_movil.sh          pide nombre y contraseña, crea la conexión y la prueba
#   sudo ./configurar_wifi_movil.sh quitar   la borra
#   sudo ./configurar_wifi_movil.sh ajustar  a una conexión ya creada: reintentos sin límite y registro persistente
# Requisitos del hotspot del móvil: banda de 2,4 GHz (la Pi 3B no ve 5 GHz) y seguridad WPA2
# (o WPA2/WPA3 mixto; la Pi 3B no puede con WPA3 solo).
# La prueba cambia el wifi un momento: hazlo con la Raspberry conectada también por cable.
set -e
[ "$(id -u)" -eq 0 ] || { echo "Ejecútalo con sudo: sudo ./configurar_wifi_movil.sh"; exit 1; }
CON=movil

if [ "$1" = "quitar" ]; then
    nmcli connection delete "$CON" && echo "Conexión $CON borrada."
    exit 0
fi

# Por defecto NetworkManager deja de intentarlo tras 4 fallos y espera 5 minutos; con 0 no se rinde nunca.
# Raspberry Pi OS guarda el registro solo en RAM (40-rpi-volatile-storage.conf): se pierde al apagar y no deja
# ver por qué no conectó en el campo. Este ajuste lo guarda en la tarjeta (máximo 50 MB).
ajustar() {
    nmcli connection modify "$CON" connection.autoconnect-retries 0
    mkdir -p /etc/systemd/journald.conf.d
    # SyncIntervalSec=30s: en el campo se apaga quitando la batería; por defecto escribe cada 5 min y se perdería
    # justo lo que pasa al arrancar
    printf '[Journal]\nStorage=persistent\nSystemMaxUse=50M\nSyncIntervalSec=30s\n' \
        > /etc/systemd/journald.conf.d/90-radar-persistente.conf
    systemctl restart systemd-journald
    journalctl --flush   # pasa lo que había en RAM a la tarjeta (si no, no empieza a guardar hasta reiniciar)
    echo "Conexión «$CON»: reintentos sin límite. Registro persistente activado (journalctl -b -1 = arranque anterior)."
}

if [ "$1" = "ajustar" ]; then
    ajustar
    exit 0
fi

echo "1) Enciende el hotspot del móvil (2,4 GHz, WPA2) y déjalo encendido."
read -r -p "   Pulsa Enter cuando esté encendido... " _
nmcli device wifi rescan 2> /dev/null || true
sleep 6
echo
echo "Redes que ve la Raspberry:"
nmcli -f SSID,CHAN,SECURITY,SIGNAL device wifi list | head -20
echo
read -r -p "2) Nombre (SSID) del hotspot del móvil, tal cual: " SSID
[ -n "$SSID" ] || { echo "Nombre vacío."; exit 1; }
LINEA="$(nmcli -t -f SSID,CHAN,SECURITY device wifi list | grep -F "$SSID:" | head -1 || true)"
if [ -z "$LINEA" ]; then
    echo "AVISO: no veo «$SSID». ¿Está encendido y en 2,4 GHz? Se crea igualmente, pero la prueba fallará."
else
    SEG="${LINEA##*:}"
    echo "La veo: seguridad «$SEG»."
    if echo "$SEG" | grep -q "WPA3" && ! echo "$SEG" | grep -q "WPA2"; then
        echo "AVISO: está en WPA3 solo y la Pi 3B no puede conectarse así. Ponla en WPA2 (o WPA2/WPA3)."
    fi
fi

while true; do
    read -r -s -p "3) Contraseña del hotspot del móvil: " P1; echo
    read -r -s -p "   Repítela: " P2; echo
    if [ "$P1" = "$P2" ] && [ "${#P1}" -ge 8 ]; then break; fi
    echo "   No coinciden o tiene menos de 8 caracteres. Otra vez."
done

nmcli connection delete "$CON" > /dev/null 2>&1 || true
nmcli connection add type wifi ifname wlan0 con-name "$CON" ssid "$SSID" \
    wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$P1" \
    connection.autoconnect yes connection.autoconnect-priority 10 > /dev/null
unset P1 P2
echo "Conexión «$CON» creada (prioridad 10: por delante del wifi de casa)."
ajustar

echo
echo "4) Probando la conexión con el móvil..."
ANTERIOR="$(nmcli -t -f NAME,DEVICE connection show --active | awk -F: '$2 == "wlan0" {print $1}')"
RESULTADO=1
for intento in 1 2 3; do
    if nmcli --wait 40 connection up "$CON" > /dev/null 2>&1; then
        IP="$(ip -4 -br addr show wlan0 | awk '{print $3}')"
        IP="${IP%/*}"
        echo "   OK: conectada al móvil con la IP $IP"
        echo "   Desde el móvil: http://$IP:8080  (o http://radar.local:8080)"
        RESULTADO=0
        break
    fi
    echo "   Intento $intento sin éxito"
    sleep 3
done
[ "$RESULTADO" -eq 0 ] || echo "   No se pudo: revisa la contraseña, la banda (2,4 GHz) y la seguridad (WPA2)."

if [ -n "$ANTERIOR" ] && [ "$ANTERIOR" != "$CON" ]; then
    echo
    echo "5) Vuelvo a «$ANTERIOR»..."
    for intento in 1 2 3; do
        nmcli --wait 40 connection up "$ANTERIOR" > /dev/null 2>&1 && { echo "   De vuelta en «$ANTERIOR»."; break; }
        echo "   Intento $intento sin éxito"
        sleep 3
    done
fi
exit "$RESULTADO"
