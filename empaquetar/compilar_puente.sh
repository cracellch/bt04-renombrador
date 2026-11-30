#!/bin/bash
# Compila bt_bridge_any.ino a bt_bridge_any/bt_bridge_any.hex (Arduino Nano, ATmega328P).
# La app sube ese .hex al Nano por su cuenta, asi que solo hace falta recompilar
# si cambias el sketch.
#
# Usa arduino-cli si esta instalado (con el core arduino:avr). Si no, usa avr-gcc y el
# core de Arduino de Debian/Ubuntu:  sudo apt install gcc-avr avr-libc arduino-core-avr
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
SKETCH="$RAIZ/bt_bridge_any"
SALIDA="$SKETCH/bt_bridge_any.hex"

if command -v arduino-cli >/dev/null && arduino-cli core list 2>/dev/null | grep -q '^arduino:avr'; then
    TMP="$(mktemp -d)"
    arduino-cli compile -b arduino:avr:nano:cpu=atmega328 --output-dir "$TMP" "$SKETCH"
    cp "$TMP/bt_bridge_any.ino.hex" "$SALIDA"
    rm -rf "$TMP"
    echo "Listo (arduino-cli): $SALIDA"
    exit 0
fi

AVR=/usr/share/arduino/hardware/arduino/avr
[ -d "$AVR/cores/arduino" ] || { echo "Falta arduino-cli o el paquete arduino-core-avr."; exit 1; }
command -v avr-gcc >/dev/null || { echo "Falta avr-gcc: sudo apt install gcc-avr avr-libc"; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
# Mismas opciones que el IDE de Arduino para "Arduino Nano" (platform.txt de arduino:avr)
DEF="-mmcu=atmega328p -DF_CPU=16000000L -DARDUINO=10819 -DARDUINO_AVR_NANO -DARDUINO_ARCH_AVR"
INC="-I$AVR/cores/arduino -I$AVR/variants/eightanaloginputs -I$AVR/libraries/SoftwareSerial/src"
CFLAGS="-c -g -Os -w -std=gnu11 -ffunction-sections -fdata-sections -flto -fno-fat-lto-objects"
CXXFLAGS="-c -g -Os -w -std=gnu++11 -fpermissive -fno-exceptions -ffunction-sections -fdata-sections -fno-threadsafe-statics -Wno-error=narrowing -flto"

{ echo '#include <Arduino.h>'; cat "$SKETCH/bt_bridge_any.ino"; } > "$TMP/sketch.cpp"
OBJS=()
compilar() {  # $1 = fuente
    local o="$TMP/$(basename "$1").o"
    case "$1" in
        *.c)   avr-gcc $CFLAGS $DEF $INC "$1" -o "$o" ;;
        *.cpp) avr-g++ $CXXFLAGS $DEF $INC "$1" -o "$o" ;;
        *.S)   avr-gcc -c -g -x assembler-with-cpp -flto $DEF $INC "$1" -o "$o" ;;
    esac
    OBJS+=("$o")
}
compilar "$TMP/sketch.cpp"
compilar "$AVR/libraries/SoftwareSerial/src/SoftwareSerial.cpp"
for f in "$AVR"/cores/arduino/*.{c,cpp,S}; do compilar "$f"; done

avr-gcc -w -Os -g -flto -fuse-linker-plugin -Wl,--gc-sections -mmcu=atmega328p \
    -o "$TMP/bt_bridge_any.elf" "${OBJS[@]}" -lm
avr-objcopy -O ihex -R .eeprom "$TMP/bt_bridge_any.elf" "$SALIDA"
avr-size "$TMP/bt_bridge_any.elf"
echo "Listo (avr-gcc): $SALIDA"
