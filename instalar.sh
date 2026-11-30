#!/bin/bash
# Instala "Renombrar Bluetooth" desde el codigo, solo para este usuario (cualquier distro).
# En Ubuntu / Pop!_OS / Debian / Mint es mas facil el .deb de la pagina de Releases.
set -e
ORIGEN="$(cd "$(dirname "$0")" && pwd)"
DESTINO="$HOME/.local/share/renombrar-bluetooth"

python3 -c 'import tkinter, serial' 2>/dev/null || {
    echo "Faltan dependencias de Python (tkinter y pyserial). Instala con:"
    echo "  Ubuntu/Debian:  sudo apt install python3-tk python3-serial"
    echo "  Fedora:         sudo dnf install python3-tkinter python3-pyserial"
    echo "  Arch:           sudo pacman -S tk python-pyserial"
    exit 1; }

mkdir -p "$DESTINO/bt_bridge_any" "$DESTINO/img" "$HOME/.local/share/applications" \
         "$HOME/.local/share/icons/hicolor/scalable/apps"
cp "$ORIGEN"/{renombrar_bluetooth.py,cargador_nano.py,renombrar_serie.py} "$DESTINO/"
cp "$ORIGEN"/bt_bridge_any/bt_bridge_any.{ino,hex} "$DESTINO/bt_bridge_any/"
cp "$ORIGEN/img/icono.png" "$DESTINO/img/"
cp "$ORIGEN/img/icono.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/renombrar-bluetooth.svg"
chmod +x "$DESTINO/renombrar_bluetooth.py"

sed -e "s|^Exec=.*|Exec=/usr/bin/env python3 $DESTINO/renombrar_bluetooth.py|" \
    "$ORIGEN/empaquetar/renombrar-bluetooth.desktop" > "$HOME/.local/share/applications/renombrar-bluetooth.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

groups | grep -qw dialout || echo "OJO: tu usuario no esta en el grupo dialout; si no abre el puerto: sudo usermod -aG dialout $USER"
echo "Instalado en $DESTINO. Buscalo en el menu como «Renombrar Bluetooth»."
