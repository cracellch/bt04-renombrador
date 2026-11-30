#!/usr/bin/env python3
"""Renombra en serie modulos BT04-A (firmware V2.0.2) a "Bot 1", "Bot 2", ... desde la terminal.
Necesita el sketch bt_bridge_any en el Nano (ver README).

Se queda corriendo: cada vez que conectas un modulo nuevo lo renombra con el siguiente
numero y espera a que lo quites antes de buscar el otro. El numero siguiente se guarda
en siguiente.txt, asi que puedes cortar con Ctrl+C y seguir despues.

Ejemplos:
  python3 renombrar_serie.py                          # Bot 1 .. Bot 9, TXD en D7, RXD en D8
  python3 renombrar_serie.py --prefijo RSUMO --ceros 4 --hasta 12   # RSUMO0001 .. RSUMO0012
  python3 renombrar_serie.py --txd D9 --rxd D10 --puerto /dev/ttyACM0   (en Windows: --puerto COM5)"""
import argparse, os, sys, time
import serial
from serial.tools import list_ports

AQUI = os.path.dirname(os.path.abspath(__file__))
# El contador va junto al script; si esa carpeta no se puede escribir (instalado), en la carpeta actual
CONTADOR = os.path.join(AQUI if os.access(AQUI, os.W_OK) else os.getcwd(), 'siguiente.txt')


def pin_num(nombre):
    # D2..D13 -> 2..13, A0..A5 -> 14..19 (numeracion de Arduino)
    return int(nombre[1:]) + (14 if nombre[0].upper() == 'A' else 0)


ap = argparse.ArgumentParser(description='Renombra en serie modulos Bluetooth BT04-A.')
ap.add_argument('--puerto', help='puerto del Nano; si no se da, usa el primer puerto USB que encuentre')
ap.add_argument('--prefijo', default='Bot ', help='texto antes del numero (por omision "Bot ")')
ap.add_argument('--ceros', type=int, default=0, help='rellenar el numero con ceros, p. ej. 4 -> 0001')
ap.add_argument('--inicio', type=int, help='numero inicial (si no, sigue el de siguiente.txt o 1)')
ap.add_argument('--hasta', type=int, default=9, help='ultimo numero a poner')
ap.add_argument('--txd', default='D7', help='pin del Nano donde va el TXD del modulo')
ap.add_argument('--rxd', default='D8', help='pin del Nano donde va el RXD del modulo')
args = ap.parse_args()
if not args.puerto:
    usb = sorted(p.device for p in list_ports.comports() if p.vid is not None)
    if not usb:
        sys.exit('No encuentro ningun Nano por USB. Conectalo o usa --puerto.')
    args.puerto = usb[0]
    print(f'Usando el puerto {args.puerto}', flush=True)

if args.inicio is not None:
    open(CONTADOR, 'w').write(f'{args.inicio}\n')
elif not os.path.exists(CONTADOR):
    open(CONTADOR, 'w').write('1\n')

s = None


def abrir():
    """Abre el puerto (esperando si el Nano esta desconectado) y configura el puente."""
    global s
    while True:
        try:
            s = serial.Serial(args.puerto, 115200, timeout=0.2)
            time.sleep(2.5)  # el Nano se reinicia al abrir el puerto
            if b'PUENTE_LISTO' in s.read(200):
                s.write(bytes([2, pin_num(args.txd), pin_num(args.rxd)])); time.sleep(0.3)
                s.write(bytes([1, 0])); time.sleep(0.3); s.read(100)  # 9600 baudios
                return
            sys.exit('El Nano no responde con el sketch puente (bt_bridge_any). Subelo primero.')
        except serial.SerialException:
            time.sleep(1)


def cmd(data, wait=1.2):
    # Byte a byte: el puente pierde datos si le llegan a 115200 mientras escribe a 9600
    try:
        s.reset_input_buffer()
        for b in data:
            s.write(bytes([b])); s.flush(); time.sleep(0.003)
        time.sleep(wait)
        return s.read(500)
    except (serial.SerialException, OSError):
        print('  (Nano desconectado, esperando...)', flush=True)
        abrir()
        return b''


def hay_modulo():
    return b'OK' in cmd(b'AT\r\n', wait=0.6)


def esperar_que_lo_quiten():
    while hay_modulo():
        time.sleep(0.5)
    print('  Modulo retirado.', flush=True)


abrir()
print(f'Puente listo. TXD del modulo en {args.txd}, RXD en {args.rxd}.', flush=True)
while True:
    n = int(open(CONTADOR).read().strip())
    if n > args.hasta:
        print(f'\nTERMINADO: ya se renombraron hasta el numero {args.hasta}.', flush=True)
        break
    nombre = f'{args.prefijo}{n:0{args.ceros}d}'
    if len(nombre) > 20:
        sys.exit(f'"{nombre}" tiene mas de 20 caracteres.')
    print(f'\nConecta el modulo para "{nombre}"...', flush=True)
    while not hay_modulo():
        time.sleep(0.3)

    # AT+NAME consulta; AT+NAMExxx cambia. Nunca usar AT+NAME? (pone "?" de nombre).
    actual = cmd(b'AT+NAME\r\n').decode(errors='replace').strip()
    print(f'  Encontrado. Nombre actual: {actual}', flush=True)
    if actual.startswith('+NAME=' + args.prefijo):
        # Ya renombrado (p. ej. el anterior sigue puesto o se reconecto el Nano): no tocarlo
        print('  Ya tiene un nombre de esta serie, lo salto. Quitalo y pon uno nuevo.', flush=True)
        esperar_que_lo_quiten()
        continue
    resp = cmd(b'AT+NAME' + nombre.encode('ascii') + b'\r\n', wait=1.5).decode(errors='replace').strip()
    verif = cmd(b'AT+NAME\r\n').decode(errors='replace').strip()
    if f'={nombre}' in verif:
        open(CONTADOR, 'w').write(f'{n + 1}\n')
        print(f'  LISTO: ahora se llama "{nombre}". Quitalo y pon el siguiente.', flush=True)
    else:
        print(f'  FALLO: respondio {resp!r} / {verif!r}. Quitalo y vuelve a ponerlo.', flush=True)
    esperar_que_lo_quiten()
