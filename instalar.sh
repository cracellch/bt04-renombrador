#!/bin/bash
# Instala "Renombrar Bluetooth" para este usuario: copia la app y el sketch puente
# a ~/.local/share/renombrar-bluetooth y agrega el icono al menu de aplicaciones.
set -e
ORIGEN="$(cd "$(dirname "$0")" && pwd)"
DESTINO="$HOME/.local/share/renombrar-bluetooth"

python3 -c 'import gi; gi.require_version("Gtk", "3.0"); import serial' 2>/dev/null || {
    echo "Faltan dependencias. Instala con: sudo apt install python3-gi python3-serial"; exit 1; }

mkdir -p "$DESTINO/bt_bridge_any" "$HOME/.local/share/applications"
cp "$ORIGEN/renombrar_bluetooth.py" "$DESTINO/"
cp "$ORIGEN/bt_bridge_any/bt_bridge_any.ino" "$DESTINO/bt_bridge_any/"
chmod +x "$DESTINO/renombrar_bluetooth.py"

cat > "$HOME/.local/share/applications/renombrar-bluetooth.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Renombrar Bluetooth
Comment=Cambia el nombre de modulos BT04 / HC-06 con un Arduino Nano
Exec=/usr/bin/python3 $DESTINO/renombrar_bluetooth.py
Path=$DESTINO
Icon=bluetooth
Terminal=false
Categories=Utility;Electronics;
EOF
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

groups | grep -qw dialout || echo "OJO: tu usuario no esta en el grupo dialout; si no abre el puerto: sudo usermod -aG dialout $USER"
echo "Instalado en $DESTINO. Buscalo en el menu como «Renombrar Bluetooth»."
