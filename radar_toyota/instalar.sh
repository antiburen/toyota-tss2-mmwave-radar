#!/bin/bash
# Prepara la Raspberry para el Waveshare 2-CH CAN HAT.
#   ./instalar.sh          para el "2-CH CAN HAT" (el normal, interrupciones en GPIO 23 y 25)
#   ./instalar.sh plus     para el "2-CH CAN HAT+" (el que lleva "+" en la placa)
# Deja can0 y can1 configurados para levantarse solos a 500 kbit/s en cada arranque.
# Después hay que reiniciar.
set -e

VARIANTE="${1:-normal}"
VELOCIDAD=500000

# Pide la contraseña de sudo una sola vez, al principio.
sudo -v

echo "== Instalando paquetes =="
sudo apt-get update
sudo apt-get install -y can-utils python3-can python3-pip
# python3-cantools no existe en todas las versiones de Debian; si no está, va por pip (solo para este usuario).
sudo apt-get install -y python3-cantools 2>/dev/null || true
if ! python3 -c "import cantools" 2>/dev/null; then
    echo "python3-cantools no está en apt; instalando cantools con pip"
    pip3 install --user --break-system-packages cantools
fi
python3 -c "import can, cantools; print('python-can', can.__version__, '· cantools', cantools.__version__)"

if [ -f /boot/firmware/config.txt ]; then
    CONFIG=/boot/firmware/config.txt
else
    CONFIG=/boot/config.txt
fi
echo "== Configurando $CONFIG =="

if grep -q "mcp2515" "$CONFIG"; then
    echo "Ya hay una línea mcp2515 en $CONFIG; no la toco. Revísala a mano si algo falla:"
    grep -n "mcp2515\|spi" "$CONFIG"
else
    sudo cp "$CONFIG" "$CONFIG.antes_del_radar"
    # El [all] asegura que lo nuestro se aplica aunque el fichero acabe en una sección [pi5], [cm4]...
    if [ "$VARIANTE" = "plus" ]; then
        sudo tee -a "$CONFIG" > /dev/null <<'EOF'

[all]
# Waveshare 2-CH CAN HAT+ (radar)
dtparam=spi=on
dtoverlay=i2c0
dtoverlay=spi1-3cs
dtoverlay=mcp2515,spi1-1,oscillator=16000000,interrupt=22
dtoverlay=mcp2515,spi1-2,oscillator=16000000,interrupt=13
EOF
    else
        sudo tee -a "$CONFIG" > /dev/null <<'EOF'

[all]
# Waveshare 2-CH CAN HAT (radar)
dtparam=spi=on
dtoverlay=mcp2515-can1,oscillator=16000000,interrupt=25
dtoverlay=mcp2515-can0,oscillator=16000000,interrupt=23
EOF
    fi
    echo "Añadido. Copia de seguridad en $CONFIG.antes_del_radar"
fi

echo "== Levantar can0 y can1 en cada arranque =="
# Regla de udev: en cuanto aparece can0 o can1, se configura a $VELOCIDAD y se pone en marcha.
# Así los scripts funcionan sin sudo. Para otra velocidad, ./arrancar_can.sh <velocidad>.
IP=$(command -v ip)
sudo tee /etc/udev/rules.d/80-radar-can.rules > /dev/null <<EOF
# Radar en banco: levanta can0 y can1 a $VELOCIDAD bit/s en cuanto aparecen.
ACTION=="add", SUBSYSTEM=="net", KERNEL=="can[01]", RUN+="$IP link set %k type can bitrate $VELOCIDAD restart-ms 100", RUN+="$IP link set %k txqueuelen 1000", RUN+="$IP link set %k up"
EOF
echo "Creada /etc/udev/rules.d/80-radar-can.rules"

chmod +x arrancar_can.sh escuchar.py diagnostico.py despertar.py 2>/dev/null || true
echo
echo "Listo. Reinicia con: sudo reboot"
echo "Después comprueba con: dmesg | grep -i -E 'mcp|can'   (debe decir 'successfully initialized' dos veces)"
echo "y con: ip -br link | grep can   (can0 y can1 deben salir UP)"
