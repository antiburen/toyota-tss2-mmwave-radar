#!/bin/bash
# Hotspot wifi de reserva para la Raspberry (NetworkManager).
# Al arrancar, si en 45 s no se conecta a un wifi conocido, crea su propia red "RADAR"
# (pantalla en http://10.42.0.1:8080). Además se puede cambiar a mano con radar-wifi.
#   sudo ./instalar_hotspot.sh          instala (pide la contraseña del hotspot)
#   sudo ./instalar_hotspot.sh quitar   lo quita
set -e
[ "$(id -u)" -eq 0 ] || { echo "Ejecútalo con sudo: sudo ./instalar_hotspot.sh"; exit 1; }
cd "$(dirname "$0")"
SSID="${SSID:-RADAR}"
CON=radar-hotspot

if [ "$1" = "quitar" ]; then
    systemctl disable radar-hotspot.service 2>/dev/null || true
    rm -f /etc/systemd/system/radar-hotspot.service /usr/local/bin/radar-wifi
    nmcli connection delete "$CON" 2>/dev/null || true
    systemctl daemon-reload
    echo "Hotspot quitado."
    exit 0
fi

echo "== Comprobaciones"
dpkg -s dnsmasq-base > /dev/null 2>&1 || apt-get install -y dnsmasq-base   # lo usa NetworkManager para el DHCP
PAIS="$(raspi-config nonint get_wifi_country 2>/dev/null || true)"
echo "País del wifi: ${PAIS:-sin configurar}"
[ -n "$PAIS" ] || echo "AVISO: sin país configurado el hotspot puede no arrancar. Ponlo con: sudo raspi-config nonint do_wifi_country ES"

echo "== Contraseña del hotspot $SSID"
while true; do
    read -r -s -p "Contraseña (mínimo 8 caracteres): " P1; echo
    read -r -s -p "Repítela: " P2; echo
    if [ "$P1" = "$P2" ] && [ "${#P1}" -ge 8 ]; then break; fi
    echo "No coinciden o es demasiado corta. Otra vez."
done

echo "== Creando la conexión $CON (no se activa todavía)"
nmcli connection delete "$CON" > /dev/null 2>&1 || true
nmcli connection add type wifi ifname wlan0 con-name "$CON" autoconnect no ssid "$SSID" \
    802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 802-11-wireless.powersave 2 \
    ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled \
    wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn wifi-sec.pairwise ccmp wifi-sec.group ccmp \
    wifi-sec.pmf disable wifi-sec.psk "$P1" > /dev/null
unset P1 P2

echo "== Instalando radar-wifi y el arranque automático"
install -m 755 radar-wifi /usr/local/bin/radar-wifi
cat > /etc/systemd/system/radar-hotspot.service <<'EOF'
[Unit]
Description=Hotspot wifi de reserva del radar (si no hay wifi conocido al arrancar)
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/radar-wifi auto 45

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable radar-hotspot.service

echo
echo "Listo. Ahora no cambia nada: sigues en el wifi de casa."
echo "  - Al arrancar sin wifi conocido: red \"$SSID\", pantalla en http://10.42.0.1:8080"
echo "  - Probarlo 2 minutos y volver solo:  sudo radar-wifi probar 120"
echo "  - A mano:  sudo radar-wifi hotspot  /  sudo radar-wifi cliente  /  sudo radar-wifi estado"
