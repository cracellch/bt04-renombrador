#!/bin/bash
# Arma dist/renombrar-bluetooth_<version>_all.deb (Ubuntu, Pop!_OS, Debian, Mint...).
# Uso: ./empaquetar/construir_deb.sh
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$RAIZ/renombrar_bluetooth.py")"
PKG=renombrar-bluetooth
DEST="$RAIZ/build/deb/${PKG}_${VERSION}_all"
APP="$DEST/usr/share/$PKG"

rm -rf "$DEST"; mkdir -p "$DEST/DEBIAN" "$APP/bt_bridge_any" "$APP/img" "$DEST/usr/bin" \
    "$DEST/usr/share/applications" "$DEST/usr/share/icons/hicolor/scalable/apps" \
    "$DEST/usr/share/icons/hicolor/256x256/apps" "$DEST/usr/lib/udev/rules.d" "$DEST/usr/share/doc/$PKG"

install -m 644 "$RAIZ"/{renombrar_bluetooth.py,cargador_nano.py,renombrar_serie.py} "$APP/"
install -m 644 "$RAIZ"/bt_bridge_any/bt_bridge_any.{ino,hex} "$APP/bt_bridge_any/"
install -m 644 "$RAIZ/img/icono.png" "$APP/img/"
install -m 644 "$RAIZ/img/icono.svg" "$DEST/usr/share/icons/hicolor/scalable/apps/$PKG.svg"
install -m 644 "$RAIZ/img/icono.png" "$DEST/usr/share/icons/hicolor/256x256/apps/$PKG.png"
install -m 644 "$RAIZ/empaquetar/$PKG.desktop" "$DEST/usr/share/applications/"
install -m 644 "$RAIZ/empaquetar/70-$PKG.rules" "$DEST/usr/lib/udev/rules.d/"
install -m 644 "$RAIZ/LICENSE" "$DEST/usr/share/doc/$PKG/copyright"

cat > "$DEST/usr/bin/$PKG" <<'SH'
#!/bin/sh
exec /usr/bin/python3 /usr/share/renombrar-bluetooth/renombrar_bluetooth.py "$@"
SH
cat > "$DEST/usr/bin/$PKG-serie" <<'SH'
#!/bin/sh
# Renombrado en serie desde la terminal. El contador va en la carpeta actual (siguiente.txt).
exec /usr/bin/python3 /usr/share/renombrar-bluetooth/renombrar_serie.py "$@"
SH
chmod 755 "$DEST/usr/bin/$PKG" "$DEST/usr/bin/$PKG-serie"

cat > "$DEST/DEBIAN/control" <<CTL
Package: $PKG
Version: $VERSION
Architecture: all
Maintainer: cracellch <https://github.com/cracellch>
Depends: python3 (>= 3.8), python3-serial, python3-tk
Section: electronics
Priority: optional
Homepage: https://github.com/cracellch/bt04-renombrador
Installed-Size: $(du -sk "$DEST/usr" | cut -f1)
Description: Cambia el nombre de modulos Bluetooth BT04-A / HC-06
 Usa un Arduino Nano como puente USB para renombrar modulos BT04-A y HC-06,
 uno tras otro ("Bot 1", "Bot 2", ...). Carga el programa puente al Nano
 por su cuenta, sin necesitar el IDE de Arduino.
CTL
cat > "$DEST/DEBIAN/postinst" <<'SH'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
    udevadm control --reload-rules 2>/dev/null || true
    udevadm trigger --subsystem-match=tty --action=change 2>/dev/null || true
    update-desktop-database -q /usr/share/applications 2>/dev/null || true
    gtk-update-icon-cache -q -t /usr/share/icons/hicolor 2>/dev/null || true
fi
SH
cat > "$DEST/DEBIAN/postrm" <<'SH'
#!/bin/sh
set -e
udevadm control --reload-rules 2>/dev/null || true
update-desktop-database -q /usr/share/applications 2>/dev/null || true
SH
chmod 755 "$DEST/DEBIAN/postinst" "$DEST/DEBIAN/postrm"

mkdir -p "$RAIZ/dist"
dpkg-deb --root-owner-group -Zxz --build "$DEST" "$RAIZ/dist/${PKG}_${VERSION}_all.deb"
