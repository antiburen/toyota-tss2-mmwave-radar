#!/bin/bash
# Hace que pantalla.py arranque solo al encender la Raspberry (servicio de usuario de systemd).
#   ./instalar_servicio.sh            instala, activa y arranca el servicio
#   ./instalar_servicio.sh quitar     lo para y lo quita
# Para que arranque sin iniciar sesión hace falta, una sola vez:  sudo loginctl enable-linger $USER
set -e
cd "$(dirname "$0")"
DIR="$(pwd)"
UNIDAD=radar-pantalla.service
DESTINO="$HOME/.config/systemd/user/$UNIDAD"

if [ "$1" = "quitar" ]; then
    systemctl --user disable --now "$UNIDAD" 2>/dev/null || true
    rm -f "$DESTINO"
    systemctl --user daemon-reload
    echo "Servicio quitado."
    exit 0
fi

mkdir -p "$(dirname "$DESTINO")"
cat > "$DESTINO" <<EOF
[Unit]
Description=Pantalla de radar: emula la cámara en can1 y sirve http://<raspberry>:8080

[Service]
Type=simple
WorkingDirectory=$DIR
# Espera (hasta 60 s) a que can1 esté levantado por la regla de udev
ExecStartPre=/bin/sh -c 'for i in \$\$(seq 60); do ip -br link show can1 2>/dev/null | grep -q " UP " && exit 0; sleep 1; done; echo "can1 no está UP"; exit 1'
ExecStart=/usr/bin/python3 -u $DIR/pantalla.py
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
echo "Creado $DESTINO"

systemctl --user daemon-reload
systemctl --user enable --now "$UNIDAD"
sleep 3
systemctl --user --no-pager status "$UNIDAD" | head -12

if [ "$(loginctl show-user "$USER" -p Linger --value)" != "yes" ]; then
    echo
    echo "OJO: falta un paso para que arranque sin iniciar sesión (solo una vez):"
    echo "    sudo loginctl enable-linger $USER"
fi
