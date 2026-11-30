#!/bin/bash
# Arma dist/RenombrarBluetooth-<version>-Windows-Setup.exe desde Linux (sin Windows ni Wine).
# El instalador lleva su propio Python 3.12 (python-build-standalone, con Tkinter) y pyserial,
# asi que en Windows no hay que instalar nada mas.
# Necesita: makensis (sudo apt install nsis), curl, unzip y python3 con pip.
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$RAIZ/renombrar_bluetooth.py")"

PY_VER=3.12.7; PBS=20241016
PY_ARCH="cpython-${PY_VER}+${PBS}-x86_64-pc-windows-msvc-install_only.tar.gz"
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PBS}/${PY_ARCH}"
PY_SHA=f05531bff16fa77b53be0776587b97b466070e768e6d5920894de988bdcd547a
SERIAL_WHL=pyserial-3.5-py2.py3-none-any.whl
SERIAL_SHA=c4451db6ba391ca6ca299fb3ec7bae67a5c55dde170964c7a14ceefec02f2cf0

CACHE="$RAIZ/build/cache"; ORIGEN="$RAIZ/build/windows/Renombrar Bluetooth"
mkdir -p "$CACHE" "$RAIZ/dist"
command -v makensis >/dev/null || { echo "Falta makensis: sudo apt install nsis"; exit 1; }

bajar() {  # $1 = archivo en cache, $2 = sha256, $3 = comando para bajarlo
    if [ ! -f "$CACHE/$1" ] || ! echo "$2  $CACHE/$1" | sha256sum -c --quiet 2>/dev/null; then
        echo "Descargando $1..."; eval "$3"
    fi
    echo "$2  $CACHE/$1" | sha256sum -c --quiet || { echo "El hash de $1 no coincide."; exit 1; }
}
bajar "$PY_ARCH" "$PY_SHA" 'curl -fsSL -o "$CACHE/$PY_ARCH" "$PY_URL"'
bajar "$SERIAL_WHL" "$SERIAL_SHA" \
    'python3 -m pip download -q --no-deps --only-binary=:all: -d "$CACHE" pyserial==3.5'

# 1. Python para Windows, sin lo que la app no usa (simbolos de depuracion, pruebas, IDLE...)
rm -rf "$RAIZ/build/windows"; mkdir -p "$ORIGEN"
tar xzf "$CACHE/$PY_ARCH" -C "$ORIGEN"
P="$ORIGEN/python"
find "$P" -name '*.pdb' -delete
rm -rf "$P"/{include,libs,Scripts} "$P"/Lib/{test,idlelib,turtledemo,ensurepip,lib2to3,pydoc_data} \
       "$P"/Lib/site-packages/pip* "$P"/Lib/tkinter/test "$P"/tcl/tk8.6/demos "$P"/tcl/tix* "$P"/DLLs/_test*.pyd
unzip -q "$CACHE/$SERIAL_WHL" 'serial/*' -d "$P/Lib/site-packages"

# 2. La app
mkdir -p "$ORIGEN/app/bt_bridge_any" "$ORIGEN/app/img"
cp "$RAIZ"/{renombrar_bluetooth.py,cargador_nano.py,renombrar_serie.py} "$ORIGEN/app/"
cp "$RAIZ"/bt_bridge_any/bt_bridge_any.{ino,hex} "$ORIGEN/app/bt_bridge_any/"
cp "$RAIZ"/img/icono.{png,ico} "$ORIGEN/app/img/"

# 3. Lanzador "Renombrar Bluetooth.exe" e instalador
cd "$RAIZ/empaquetar"
makensis -V2 -DVERSION="$VERSION" -DSALIDA="$ORIGEN/Renombrar Bluetooth.exe" lanzador.nsi
SETUP="$RAIZ/dist/RenombrarBluetooth-${VERSION}-Windows-Setup.exe"
makensis -V2 -DVERSION="$VERSION" -DORIGEN="$ORIGEN" -DSALIDA="$SETUP" instalador.nsi
echo "Listo: $SETUP ($(du -h "$SETUP" | cut -f1))"
