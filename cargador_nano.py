"""Sube un programa (.hex) a un Arduino Nano por su bootloader, sin arduino-cli ni avrdude.

Habla el protocolo STK500 v1, el mismo que usa "avrdude -c arduino". Prueba los dos
bootloaders que traen los Nano:
  - nuevo (Optiboot) a 115200 baudios
  - viejo (ATmegaBOOT) a 57600 baudios

Uso desde la terminal:  python3 cargador_nano.py /dev/ttyUSB0 bt_bridge_any/bt_bridge_any.hex"""
import sys
import time

import serial

PAGINA = 128     # bytes por pagina de flash del ATmega328P
LIMITE = 30720   # flash libre para el programa con el bootloader viejo (el mas grande)
BOOTLOADERS = ((115200, 'nuevo'), (57600, 'viejo'))
FIRMAS = {b'\x1e\x95\x0f': 'ATmega328P', b'\x1e\x95\x14': 'ATmega328', b'\x1e\x95\x16': 'ATmega328PB'}

# Bytes del protocolo STK500 v1
INSYNC, OK, EOP = b'\x14', b'\x10', b'\x20'
GET_SYNC, ENTER_PROG, LEAVE_PROG = 0x30, 0x50, 0x51
LOAD_ADDRESS, PROG_PAGE, READ_PAGE, READ_SIGN = 0x55, 0x64, 0x74, 0x75


class ErrorCarga(Exception):
    pass


def leer_hex(ruta):
    """Lee un archivo Intel HEX y devuelve la flash (bytes) desde la direccion 0."""
    mem, base = {}, 0
    with open(ruta) as f:
        for n, linea in enumerate(f, 1):
            linea = linea.strip()
            if not linea:
                continue
            try:
                raw = bytes.fromhex(linea[1:]) if linea[0] == ':' else b''
            except ValueError:
                raw = b''
            if len(raw) < 5 or len(raw) != raw[0] + 5 or sum(raw) & 0xFF:
                raise ErrorCarga(f'{ruta}: la línea {n} no es Intel HEX válido.')
            direccion, tipo, datos = (raw[1] << 8) | raw[2], raw[3], raw[4:4 + raw[0]]
            if tipo == 0:
                for i, b in enumerate(datos):
                    mem[base + direccion + i] = b
            elif tipo == 1:
                break
            elif tipo == 2:
                base = int.from_bytes(datos, 'big') << 4
            elif tipo == 4:
                base = int.from_bytes(datos, 'big') << 16
    if not mem:
        raise ErrorCarga(f'{ruta} está vacío.')
    flash = bytearray(b'\xff' * (max(mem) + 1))
    for a, b in mem.items():
        flash[a] = b
    return bytes(flash)


class _Stk500:
    def __init__(self, s):
        self.s = s

    def _leer(self, n):
        datos = self.s.read(n)
        if len(datos) != n:
            raise ErrorCarga('El Nano dejó de responder a media carga.')
        return datos

    def orden(self, datos, n=0):
        """Manda una orden y devuelve los n bytes de respuesta (entre INSYNC y OK)."""
        self.s.write(bytes(datos) + EOP)
        if self._leer(1) != INSYNC:
            raise ErrorCarga(f'El bootloader no entendió la orden 0x{datos[0]:02x}.')
        respuesta = self._leer(n)
        if self._leer(1) != OK:
            raise ErrorCarga(f'El bootloader falló en la orden 0x{datos[0]:02x}.')
        return respuesta


def _reiniciar(s):
    """Pulso en DTR/RTS: el condensador del Nano lo convierte en reset y arranca el bootloader."""
    try:
        s.dtr = False
        s.rts = False
        time.sleep(0.25)
        s.dtr = True
        s.rts = True
    except (OSError, serial.SerialException):
        pass  # puerto sin lineas de control (p. ej. uno virtual): se intenta igual
    time.sleep(0.05)
    s.reset_input_buffer()


def _sincronizar(s, intentos=8):
    for _ in range(intentos):
        s.reset_input_buffer()
        s.write(bytes([GET_SYNC]) + EOP)
        if s.read(2) == INSYNC + OK:
            time.sleep(0.02)
            s.reset_input_buffer()  # descarta respuestas de intentos anteriores
            return True
    return False


def subir(puerto, ruta_hex, avisar=lambda texto: None, avance=lambda fraccion: None):
    """Sube ruta_hex al Nano en `puerto`. Devuelve un texto con lo que encontro.
    avisar(texto) recibe mensajes y avance(0..1) el progreso. Lanza ErrorCarga si falla."""
    flash = leer_hex(ruta_hex)
    if len(flash) > LIMITE:
        raise ErrorCarga(f'El programa ocupa {len(flash)} bytes y no cabe en el Nano.')
    flash += b'\xff' * (-len(flash) % PAGINA)
    paginas = [(a, flash[a:a + PAGINA]) for a in range(0, len(flash), PAGINA)]
    total = 2 * len(paginas)  # escribir + verificar

    for baudios, nombre in BOOTLOADERS:
        avisar(f'Buscando el bootloader {nombre} ({baudios} baudios)...')
        with serial.Serial(puerto, baudios, timeout=0.25) as s:
            _reiniciar(s)
            if not _sincronizar(s):
                continue
            s.timeout = 1.0
            b = _Stk500(s)
            firma = b.orden([READ_SIGN], 3)
            if not firma.startswith(b'\x1e\x95'):
                raise ErrorCarga(f'La placa no tiene un ATmega328 (firma {firma.hex()}).')
            chip = FIRMAS.get(firma, firma.hex())
            avisar(f'Encontrado: bootloader {nombre}, {chip}. Escribiendo {len(flash)} bytes...')
            b.orden([ENTER_PROG])
            hecho = 0
            for direccion, datos in paginas:
                palabra = direccion // 2  # LOAD_ADDRESS va en palabras de 16 bits
                b.orden([LOAD_ADDRESS, palabra & 0xFF, palabra >> 8])
                b.orden([PROG_PAGE, PAGINA >> 8, PAGINA & 0xFF, ord('F')] + list(datos))
                hecho += 1
                avance(hecho / total)
            for direccion, datos in paginas:
                palabra = direccion // 2
                b.orden([LOAD_ADDRESS, palabra & 0xFF, palabra >> 8])
                if b.orden([READ_PAGE, PAGINA >> 8, PAGINA & 0xFF, ord('F')], PAGINA) != datos:
                    raise ErrorCarga(f'La verificación falló en la dirección 0x{direccion:04x}.')
                hecho += 1
                avance(hecho / total)
            b.orden([LEAVE_PROG])
            return f'bootloader {nombre}, {chip}, {len(flash)} bytes verificados'

    raise ErrorCarga('El Nano no contestó con ningún bootloader. Revisa el cable USB '
                     'y que ningún otro programa (como el IDE de Arduino) esté usando el puerto.')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__.split('\n\n')[-1])
    try:
        print('Listo:', subir(sys.argv[1], sys.argv[2], avisar=print))
    except (ErrorCarga, serial.SerialException) as e:
        sys.exit(f'Error: {e}')
