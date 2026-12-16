#!/bin/bash
# Reproduce en can1 los mensajes de la cámara del Corolla británico y muestra el radar en directo.
# Ctrl+C para parar (también para la reproducción).
cd "$(dirname "$0")"
FICHERO="${1:-camara_corolla_uk.log}"
canplayer -I "$FICHERO" -l i &
PID=$!
trap 'kill $PID 2>/dev/null' EXIT
python3 escuchar.py --max-ids 3
