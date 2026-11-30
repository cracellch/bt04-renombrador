#!/usr/bin/env python3
"""Renombrar Bluetooth: cambia el nombre de modulos BT04-A / HC-06 usando un Arduino Nano
como puente USB <-> modulo (sketch bt_bridge_any). Funciona en Linux y en Windows.

El boton "Cargar puente al Nano" sube el sketch ya compilado (bt_bridge_any.hex) con
cargador_nano.py, sin necesitar el IDE de Arduino ni arduino-cli."""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont, messagebox, ttk

import serial
from serial.tools import list_ports

import cargador_nano

VERSION = '2.0.0'
WINDOWS = sys.platform.startswith('win')
AQUI = os.path.dirname(os.path.abspath(__file__))
RECURSOS = getattr(sys, '_MEIPASS', AQUI)  # dentro del .exe de PyInstaller los archivos van aqui
SKETCH = os.path.join(RECURSOS, 'bt_bridge_any')
HEX = os.path.join(SKETCH, 'bt_bridge_any.hex')
ICONO_PNG = os.path.join(RECURSOS, 'img', 'icono.png')
ICONO_ICO = os.path.join(RECURSOS, 'img', 'icono.ico')
if WINDOWS:
    CONFIG = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'),
                          'Renombrar Bluetooth', 'config.json')
else:
    CONFIG = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'),
                          'renombrar-bluetooth', 'config.json')
# Plan B si el cargador propio falla: arduino-cli (variable ARDUINO_CLI, junto a este archivo o en el PATH)
ARDUINO_CLI = [
    os.environ.get('ARDUINO_CLI', ''),
    os.path.join(AQUI, 'arduino-cli.exe' if WINDOWS else 'arduino-cli'),
    shutil.which('arduino-cli') or '',
]
# Mismo orden que rates[] del sketch: el indice es lo que se manda con 0x01
RATES = [9600, 38400, 57600, 115200, 19200, 4800, 2400, 1200]
PINES = [f'D{n}' for n in range(2, 14)] + [f'A{n}' for n in range(6)]
TIPOS = {
    'bt04': 'BT04-A / HC-06 nuevo (ZS-040)',
    'hc06': 'HC-06 clásico (sin fin de línea)',
}
MAX_NOMBRE = 20
CONFIG_INICIAL = {'puerto': '' if WINDOWS else '/dev/ttyUSB0', 'txd': 'D7', 'rxd': 'D8',
                  'velocidad': 9600, 'tipo': 'bt04', 'numerar': True, 'prefijo': 'Bot ',
                  'numero': 1, 'auto': False}
COLORES = {'nada': '#5f6368', 'ok': '#1e8e3e', 'trabajando': '#e37400', 'error': '#c5221f'}
AZUL, AZUL_OSCURO, GRIS = '#1a73e8', '#1557b0', '#a8adb3'


def pin_num(nombre):
    return int(nombre[1:]) + (14 if nombre[0] == 'A' else 0)


def validar(nombre):
    if not nombre:
        return 'Escribe un nombre.'
    if len(nombre) > MAX_NOMBRE:
        return f'Máximo {MAX_NOMBRE} caracteres.'
    if not all(32 <= ord(c) < 127 for c in nombre):
        return 'Solo letras sin acento, números, espacios y signos básicos.'
    return None


def puertos():
    """[(dispositivo, descripcion)] de los puertos serie USB. Deja fuera los puertos COM
    virtuales del Bluetooth de Windows, que no tienen VID y tardan en abrir."""
    res = []
    for p in list_ports.comports():
        if p.vid is not None or 'USB' in p.device or 'ACM' in p.device:
            desc = p.description if p.description not in (None, '', 'n/a', p.device) else ''
            res.append((p.device, desc))
    return sorted(res, key=lambda d: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', d[0])])


def explicar_error(e):
    """Convierte los errores de pyserial en algo que se entienda."""
    t = str(e)
    if WINDOWS and ('PermissionError' in t or 'Access is denied' in t or 'Acceso denegado' in t):
        return 'El puerto está ocupado. Cierra el IDE de Arduino u otro programa que lo esté usando.'
    if not WINDOWS and ('Errno 13' in t or 'Permission denied' in t):
        return ('Linux no te deja abrir el puerto. Ejecuta en una terminal:\n'
                'sudo usermod -aG dialout $USER\ny vuelve a iniciar sesión.')
    if 'FileNotFoundError' in t or 'Errno 2' in t or 'No such file' in t:
        return 'No encuentro el Nano en ese puerto. Revisa el cable USB y el puerto elegido.'
    return t


class Puente:
    """El Nano con bt_bridge_any. 0x01 <i> = velocidad, 0x02 <rx> <tx> = pines, 0x03 = niveles."""

    def __init__(self, puerto):
        self.s = serial.Serial(puerto, 115200, timeout=0.2)
        time.sleep(2.5)  # el Nano se reinicia al abrir el puerto
        self.listo = b'PUENTE_LISTO' in self.s.read(200)

    def configurar(self, txd, rxd, velocidad):
        self.pines(txd, rxd)
        self.s.write(bytes([1, RATES.index(velocidad)])); time.sleep(0.2)
        self.s.read(200)

    def pines(self, txd, rxd):
        # El RX del Nano es el TXD del modulo y viceversa
        self.s.write(bytes([2, pin_num(txd), pin_num(rxd)])); time.sleep(0.05)

    def niveles(self):
        """Pines en HIGH (D2..A5), o None si el puente es la version vieja sin 0x03."""
        self.s.reset_input_buffer()
        self.s.write(b'\x03'); time.sleep(0.3)
        m = re.search(rb'PINES:([01]{18})', self.s.read(200))
        return [PINES[i] for i, c in enumerate(m.group(1).decode()) if c == '1'] if m else None

    def cmd(self, data, espera):
        # Byte a byte: el puente pierde datos si le llegan a 115200 mientras escribe a 9600
        self.s.reset_input_buffer()
        for b in data:
            self.s.write(bytes([b])); self.s.flush(); time.sleep(0.003)
        time.sleep(espera)
        return self.s.read(500)

    def cerrar(self):
        try:
            self.s.close()
        except Exception:
            pass


class Trabajador(threading.Thread):
    """Unico hilo que toca el puerto serie. La interfaz le manda trabajos por una cola y
    el hilo le contesta con aviso(tipo, ...), que la ventana atiende en su propio hilo."""

    def __init__(self, aviso):
        super().__init__(daemon=True)
        self.aviso = aviso
        self.q = queue.Queue()
        self.p = None
        self.cfg = None
        self.presente = False
        self.cancelar = False

    def pedir(self, fn, *args):
        self.q.put((fn, args))

    def run(self):
        while True:
            try:
                fn, args = self.q.get(timeout=0.6)
            except queue.Empty:
                fn, args = (self._sondear, ()) if self.p else (None, ())
            if not fn:
                continue
            try:
                fn(*args)
            except (serial.SerialException, OSError) as e:
                self._soltar()
                self.aviso('desconectado', explicar_error(e))
            except Exception as e:
                self.aviso('log', f'Error: {e}')

    # --- trabajos ---
    def conectar(self, cfg):
        self._soltar()
        self.cfg = dict(cfg)
        if not cfg['puerto']:
            self.aviso('desconectado', 'No hay ningún Nano conectado por USB.')
            return
        self.p = Puente(cfg['puerto'])
        if not self.p.listo:
            self._soltar()
            self.aviso('sin_puente')
            return
        self.p.configurar(cfg['txd'], cfg['rxd'], cfg['velocidad'])
        self.aviso('conectado')

    def desconectar(self):
        self._soltar()
        self.aviso('desconectado', 'Desconectado.')

    def reconfigurar(self, cfg):
        self.cfg = dict(cfg)
        if self.p:
            self.p.configurar(cfg['txd'], cfg['rxd'], cfg['velocidad'])
            self.presente = False
            self.aviso('se_fue')

    def renombrar(self, nombre):
        if not (self.p and self.presente):
            self.aviso('log', 'No hay módulo conectado.')
            return
        orden = b'AT+NAME' + nombre.encode('ascii')
        if self.cfg['tipo'] == 'bt04':
            # AT+NAMExxx cambia, AT+NAME consulta. Nunca AT+NAME? (pone "?" de nombre)
            resp = self.p.cmd(orden + b'\r\n', 1.5)
            leido = self._leer_nombre()
            self.aviso('renombrado', leido == nombre, nombre, leido, resp)
        else:
            resp = self.p.cmd(orden, 1.5)
            self.aviso('renombrado', b'OK' in resp, nombre, None, resp)

    def detectar_pines(self, cfg):
        """Prueba parejas de pines hasta que el modulo conteste OK. El TXD del modulo
        en reposo esta en HIGH, asi que solo se prueban como TXD los pines en HIGH."""
        self.cancelar = False
        self.cfg = dict(cfg)
        altos = self.p.niveles()
        if altos is None:
            self.aviso('detectar_fin', None, 'El Nano tiene el puente viejo. Pulsa «Cargar puente al Nano».')
            return
        self.aviso('log', 'Pines en HIGH: ' + (', '.join(altos) or 'ninguno'))
        pares = [(cfg['txd'], cfg['rxd'])]
        pares += [(t, r) for t in altos for r in altos if t != r]  # el RXD suele tener pull-up
        pares += [(t, r) for t in altos for r in PINES if r not in altos]
        pares = list(dict.fromkeys(pares))
        velocidades = [cfg['velocidad']] + [v for v in (9600, 38400, 115200) if v != cfg['velocidad']]
        total, i = len(pares) * len(velocidades), 0
        for v in velocidades:
            self.p.configurar(*pares[0], v)
            for txd, rxd in pares:
                if self.cancelar:
                    self._restaurar()
                    self.aviso('detectar_fin', None, 'Búsqueda cancelada.')
                    return
                i += 1
                self.aviso('detectar_progreso', i, total, txd, rxd, v)
                self.p.pines(txd, rxd)
                if self._hay_modulo():
                    self.cfg.update(txd=txd, rxd=rxd, velocidad=v)
                    self.presente = False  # el siguiente sondeo avisa 'aparecio'
                    self.aviso('detectar_fin', (txd, rxd, v),
                               f'¡Encontrado! TXD en {txd}, RXD en {rxd}, {v} baudios.')
                    return
        self._restaurar()
        self.aviso('detectar_fin', None, 'No encontré el módulo en ningún pin. Revisa VCC y GND, '
                                         'y que el LED parpadee (sin emparejar).')

    def cargar_puente(self, puerto):
        self._soltar()
        if not puerto:
            self.aviso('carga_fin', False, 'No hay ningún Nano conectado por USB.')
            return
        try:
            r = cargador_nano.subir(puerto, HEX, avisar=lambda m: self.aviso('log', m),
                                    avance=lambda f: self.aviso('carga_avance', f))
            self.aviso('carga_fin', True, f'Puente cargado ({r}).')
            return
        except (cargador_nano.ErrorCarga, serial.SerialException, OSError) as e:
            error = explicar_error(e)
            self.aviso('log', f'Cargador interno: {error}')
        cli = next((c for c in ARDUINO_CLI if c and os.path.exists(c)), None)
        if not cli:
            self.aviso('carga_fin', False, error)
            return
        for cpu in ('atmega328', 'atmega328old'):  # bootloader nuevo y viejo
            self.aviso('log', f'Probando con arduino-cli (cpu={cpu})...')
            try:
                r = subprocess.run([cli, 'compile', '--upload', '-p', puerto,
                                    '-b', f'arduino:avr:nano:cpu={cpu}', SKETCH],
                                   capture_output=True, text=True, timeout=180)
            except subprocess.TimeoutExpired:
                error = 'La carga tardó demasiado.'
                continue
            if r.returncode == 0:
                self.aviso('carga_fin', True, f'Puente cargado con arduino-cli (cpu={cpu}).')
                return
            error = (r.stderr or r.stdout).strip()[-400:]
        self.aviso('carga_fin', False, error)

    # --- internos ---
    def _restaurar(self):
        self.p.configurar(self.cfg['txd'], self.cfg['rxd'], self.cfg['velocidad'])
        self.presente = False

    def _soltar(self):
        if self.p:
            self.p.cerrar()
        self.p = None
        self.presente = False

    def _hay_modulo(self):
        if self.cfg['tipo'] == 'bt04':
            return b'OK' in self.p.cmd(b'AT\r\n', 0.5)
        return b'OK' in self.p.cmd(b'AT', 1.1)  # el HC-06 clasico cierra el comando por tiempo

    def _leer_nombre(self):
        if self.cfg['tipo'] != 'bt04':
            return None  # el HC-06 clasico no deja leer el nombre
        m = re.search(rb'\+NAME[=:]([^\r\n]*)', self.p.cmd(b'AT+NAME\r\n', 1.0))
        return m.group(1).decode(errors='replace') if m else None

    def _sondear(self):
        hay = self._hay_modulo()
        if hay and not self.presente:
            self.presente = True
            self.aviso('aparecio', self._leer_nombre())
        elif not hay and self.presente:
            self.presente = False
            self.aviso('se_fue')


class Ventana:
    def __init__(self, root):
        self.root = root
        root.title('Renombrar Bluetooth')
        self._estilo()

        self.cfg = dict(CONFIG_INICIAL)
        try:
            with open(CONFIG, encoding='utf-8') as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.conectado = self.trabajando = self.detectando = False
        self.nombre_actual = None
        self.asignados = set()  # nombres puestos en esta sesion: no se re-renombran en automatico
        self.mapa_puertos = {}  # texto del combo -> dispositivo

        self.eventos = queue.Queue()
        self.t = Trabajador(lambda *a: self.eventos.put(a))
        self.t.start()

        self._construir()
        self._llenar_puertos()
        self._sugerir()
        self._estado('nada', 'Sin conectar\nElige el puerto y pulsa Conectar')
        self._actualizar_botones()
        root.protocol('WM_DELETE_WINDOW', self._cerrar)
        root.after(50, self._atender)

    # --- construccion ---
    def _estilo(self):
        est = ttk.Style(self.root)
        if not WINDOWS and 'clam' in est.theme_names():
            est.theme_use('clam')
        familias = set(tkfont.families(self.root))
        fam = next((f for f in ('Segoe UI', 'Fira Sans', 'Ubuntu', 'Cantarell', 'Noto Sans', 'DejaVu Sans')
                    if f in familias), None)
        tam = 10 if WINDOWS else 11
        for n in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont', 'TkTooltipFont'):
            f = tkfont.nametofont(n)
            f.configure(size=tam, **({'family': fam} if fam else {}))
        fam = tkfont.nametofont('TkDefaultFont').cget('family')
        self.f_titulo = tkfont.Font(family=fam, size=tam + 1, weight='bold')
        self.f_estado = tkfont.Font(family=fam, size=tam + 4, weight='bold')
        self.f_nombre = tkfont.Font(family=fam, size=tam + 5)
        self.f_boton = tkfont.Font(family=fam, size=tam + 2, weight='bold')
        if not WINDOWS:
            fondo = '#f6f7f9'
            self.root.configure(background=fondo)
            est.configure('.', background=fondo)
            est.configure('TEntry', fieldbackground='white', padding=4)
            est.configure('TCombobox', fieldbackground='white', padding=3)
            est.map('TCombobox', fieldbackground=[('readonly', 'white'), ('disabled', '#eceef1')])
            est.configure('TSpinbox', fieldbackground='white', padding=3)
            est.configure('TButton', padding=(10, 6))
            est.configure('TCheckbutton', indicatorbackground='white', indicatorforeground='white')
            est.map('TCheckbutton', indicatorbackground=[('disabled', '#eceef1'), ('selected', AZUL)],
                    indicatorforeground=[('selected', 'white')])
        est.configure('Gris.TLabel', foreground='#80868b')

    def _titulo(self, padre, txt):
        return ttk.Label(padre, text=txt, font=self.f_titulo)

    def _construir(self):
        m = ttk.Frame(self.root, padding=16)
        m.pack(fill='both', expand=True)
        m.columnconfigure(0, weight=1)
        fila = 0

        def poner(w, sticky='ew', **kw):
            nonlocal fila
            w.grid(row=fila, column=0, sticky=sticky, **kw)
            fila += 1
            return w

        # 1. Conexion
        poner(self._titulo(m, '1. Pines del Nano donde conectaste el Bluetooth'), pady=(0, 6))
        g = poner(ttk.Frame(m))
        g.columnconfigure(1, weight=1)
        self.v_puerto = tk.StringVar(value=self.cfg['puerto'])
        self.c_puerto = ttk.Combobox(g, textvariable=self.v_puerto, postcommand=self._llenar_puertos)
        self.c_puerto.bind('<<ComboboxSelected>>', lambda e: self._guardar())
        b_buscar = ttk.Button(g, text='Buscar', command=self._llenar_puertos)
        self.c_txd = self._combo(g, PINES, self.cfg['txd'])
        self.c_rxd = self._combo(g, PINES, self.cfg['rxd'])
        self.c_vel = self._combo(g, [str(r) for r in RATES], str(self.cfg['velocidad']))
        self.c_tipo = self._combo(g, list(TIPOS.values()), TIPOS.get(self.cfg['tipo'], TIPOS['bt04']))
        filas = [('Puerto USB', self.c_puerto, b_buscar), ('TXD del Bluetooth → pin', self.c_txd, None),
                 ('RXD del Bluetooth → pin', self.c_rxd, None), ('Velocidad', self.c_vel, None),
                 ('Tipo de módulo', self.c_tipo, None)]
        for i, (txt, w, extra) in enumerate(filas):
            ttk.Label(g, text=txt).grid(row=i, column=0, sticky='w', padx=(0, 12), pady=3)
            w.grid(row=i, column=1, columnspan=1 if extra else 2, sticky='ew', pady=3)
            if extra:
                extra.grid(row=i, column=2, padx=(6, 0), pady=3)
        for w in (self.c_txd, self.c_rxd, self.c_vel, self.c_tipo):
            w.bind('<<ComboboxSelected>>', self._cambio_conexion)

        b = poner(ttk.Frame(m), pady=(10, 0))
        for i in range(3):
            b.columnconfigure(i, weight=1, uniform='botones')
        self.b_conectar = ttk.Button(b, text='Conectar', command=self._conectar)
        self.b_detectar = ttk.Button(b, text='Detectar pines', command=self._detectar)
        self.b_cargar = ttk.Button(b, text='Cargar puente al Nano', command=self._cargar)
        for i, w in enumerate((self.b_conectar, self.b_detectar, self.b_cargar)):
            w.grid(row=0, column=i, sticky='ew', padx=(0 if i == 0 else 4, 0 if i == 2 else 4))

        # Estado del modulo
        self.l_estado = poner(tk.Label(m, font=self.f_estado, fg='white', padx=12, pady=16,
                                       justify='center'), pady=12)
        self.l_estado.bind('<Configure>', lambda e: self.l_estado.configure(wraplength=max(200, e.width - 30)))

        # 2. Nombre
        poner(self._titulo(m, '2. Nombre nuevo'), pady=(4, 6))
        self.v_nombre = tk.StringVar()
        corto = (self.root.register(lambda p: len(p) <= MAX_NOMBRE), '%P')
        self.e_nombre = poner(ttk.Entry(m, textvariable=self.v_nombre, font=self.f_nombre,
                                        validate='key', validatecommand=corto))
        self.e_nombre.bind('<Return>', self._renombrar)
        self.v_nombre.trace_add('write', lambda *_: self._actualizar_botones())

        n = poner(ttk.Frame(m), pady=(8, 0))
        self.v_numerar = tk.BooleanVar(value=self.cfg['numerar'])
        ttk.Checkbutton(n, text='Numerar:', variable=self.v_numerar, command=self._sugerir).pack(side='left')
        ttk.Label(n, text='prefijo').pack(side='left', padx=(8, 4))
        self.v_prefijo = tk.StringVar(value=self.cfg['prefijo'])
        self.e_prefijo = ttk.Entry(n, textvariable=self.v_prefijo, width=10)
        self.e_prefijo.pack(side='left')
        ttk.Label(n, text='número').pack(side='left', padx=(12, 4))
        self.v_numero = tk.StringVar(value=str(self.cfg['numero']))
        self.s_numero = ttk.Spinbox(n, from_=0, to=9999, textvariable=self.v_numero, width=6,
                                    command=self._sugerir)
        self.s_numero.pack(side='left')
        self.v_prefijo.trace_add('write', lambda *_: self._sugerir())
        self.v_numero.trace_add('write', lambda *_: self._sugerir())

        self.v_auto = tk.BooleanVar(value=self.cfg['auto'])
        poner(ttk.Checkbutton(m, text='Renombrar automáticamente cada módulo nuevo que conecte',
                              variable=self.v_auto, command=self._guardar), pady=(8, 0))

        self.b_renombrar = poner(tk.Button(
            m, text='Renombrar', font=self.f_boton, command=self._renombrar, bg=AZUL, fg='white',
            activebackground=AZUL_OSCURO, activeforeground='white', disabledforeground='#f1f3f4',
            relief='flat', bd=0, highlightthickness=0, padx=20, pady=10, cursor='hand2'), pady=(12, 0))

        # 3. Historial
        poner(self._titulo(m, 'Renombrados en esta sesión'), pady=(16, 6))
        h = poner(ttk.Frame(m), sticky='nsew')
        m.rowconfigure(fila - 1, weight=1)
        self.lista = tk.Listbox(h, height=6, activestyle='none', relief='solid', bd=1,
                                highlightthickness=0, selectbackground='#e8f0fe', selectforeground='black')
        sb = ttk.Scrollbar(h, orient='vertical', command=self.lista.yview)
        self.lista.configure(yscrollcommand=sb.set)
        self.lista.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')

        pie = poner(ttk.Frame(m), pady=(8, 0))
        self.b_detalles = ttk.Button(pie, text='▸ Detalles', command=self._mostrar_detalles)
        self.b_detalles.pack(side='left')
        ttk.Label(pie, text=f'v{VERSION}', style='Gris.TLabel').pack(side='right')
        self.f_log = poner(ttk.Frame(m), sticky='nsew', pady=(6, 0))
        self.log = tk.Text(self.f_log, width=30, height=7, font='TkFixedFont', wrap='char', state='disabled',
                           relief='solid', bd=1, highlightthickness=0)
        sb = ttk.Scrollbar(self.f_log, orient='vertical', command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self.f_log.grid_remove()

    def _combo(self, padre, valores, actual):
        c = ttk.Combobox(padre, values=valores, state='readonly')
        c.set(actual if actual in valores else valores[0])
        return c

    # --- utilidades de interfaz ---
    def _puerto(self):
        txt = self.v_puerto.get().strip()
        return self.mapa_puertos.get(txt, txt.split(' (')[0].strip())

    def _llenar_puertos(self):
        lista = puertos()
        actual = self._puerto()
        self.mapa_puertos = {(f'{d} ({desc})' if desc else d): d for d, desc in lista}
        self.c_puerto['values'] = list(self.mapa_puertos)
        for txt, dev in self.mapa_puertos.items():
            if dev == actual:
                self.v_puerto.set(txt)
                return
        if self.mapa_puertos:  # el guardado no esta: usa el primero que haya
            self.v_puerto.set(next(iter(self.mapa_puertos)))

    def _leer_cfg(self):
        tipo = next((k for k, v in TIPOS.items() if v == self.c_tipo.get()), 'bt04')
        try:
            numero = int(self.v_numero.get())
        except ValueError:
            numero = self.cfg['numero']
        self.cfg.update(puerto=self._puerto(), txd=self.c_txd.get(), rxd=self.c_rxd.get(),
                        velocidad=int(self.c_vel.get()), tipo=tipo, numerar=self.v_numerar.get(),
                        prefijo=self.v_prefijo.get(), numero=numero, auto=self.v_auto.get())
        return dict(self.cfg)

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
            with open(CONFIG, 'w', encoding='utf-8') as f:
                json.dump(self._leer_cfg(), f, indent=2, ensure_ascii=False)
        except OSError:
            pass

    def _sugerir(self):
        numerar = self.v_numerar.get()
        for w in (self.e_prefijo, self.s_numero):
            w.state(['!disabled'] if numerar else ['disabled'])
        if numerar:
            try:
                self.v_nombre.set(f'{self.v_prefijo.get()}{int(self.v_numero.get())}')
            except ValueError:
                return
        self._guardar()

    def _estado(self, clase, texto):
        self.l_estado.configure(text=texto, bg=COLORES[clase])

    def _anotar(self, txt):
        self.log.configure(state='normal')
        self.log.insert('end', time.strftime('%H:%M:%S ') + txt + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def _mostrar_detalles(self):
        if self.f_log.winfo_ismapped():
            self.f_log.grid_remove()
            self.b_detalles.configure(text='▸ Detalles')
        else:
            self.f_log.grid()
            self.b_detalles.configure(text='▾ Detalles')

    def _actualizar_botones(self):
        def activo(w, si):
            w.state(['!disabled'] if si else ['disabled'])
        self.b_conectar.configure(text='Desconectar' if self.conectado else 'Conectar')
        activo(self.b_conectar, not self.trabajando)
        activo(self.b_cargar, not self.trabajando)
        self.b_detectar.configure(text='Cancelar búsqueda' if self.detectando else 'Detectar pines')
        activo(self.b_detectar, self.detectando or (self.conectado and not self.trabajando))
        for w in (self.c_puerto, self.c_txd, self.c_rxd, self.c_vel, self.c_tipo):
            activo(w, not self.trabajando)
        listo = (self.conectado and self.t.presente and not self.trabajando
                 and bool(self.v_nombre.get().strip()))
        self.b_renombrar.configure(state='normal' if listo else 'disabled', bg=AZUL if listo else GRIS)

    # --- acciones ---
    def _conectar(self, *_):
        self._guardar()
        if self.conectado:
            self.t.pedir(self.t.desconectar)
            return
        self.trabajando = True
        self._estado('trabajando', 'Conectando con el Nano...')
        self._actualizar_botones()
        self.t.pedir(self.t.conectar, self._leer_cfg())

    def _cambio_conexion(self, *_):
        self._guardar()
        if self.conectado:
            self.t.pedir(self.t.reconfigurar, self._leer_cfg())

    def _detectar(self, *_):
        if self.detectando:
            self.t.cancelar = True
            return
        self.detectando = self.trabajando = True
        self._estado('trabajando', 'Buscando el Bluetooth en los pines...\nDeja el módulo conectado')
        self._actualizar_botones()
        self.t.pedir(self.t.detectar_pines, self._leer_cfg())

    def _cargar(self, *_):
        cfg = self._leer_cfg()
        self._guardar()
        self.trabajando = True
        self.conectado = False
        self._estado('trabajando', 'Subiendo el puente al Nano...')
        self._actualizar_botones()
        self.t.pedir(self.t.cargar_puente, cfg['puerto'])

    def _renombrar(self, *_):
        nombre = self.v_nombre.get().strip()
        error = validar(nombre)
        if error:
            self._estado('error', error)
            return
        if not (self.conectado and self.t.presente) or self.trabajando:
            return
        self.trabajando = True
        self._estado('trabajando', f'Poniendo el nombre «{nombre}»...')
        self._actualizar_botones()
        self.t.pedir(self.t.renombrar, nombre)

    def _cerrar(self):
        self._guardar()
        self.root.destroy()

    # --- avisos del hilo serie ---
    def _atender(self):
        try:
            while True:
                aviso = self.eventos.get_nowait()
                try:
                    self.evento(*aviso)
                except Exception as e:  # que un error no deje la ventana sin atender avisos
                    self._anotar(f'Error interno: {e}')
        except queue.Empty:
            pass
        self.root.after(50, self._atender)

    def evento(self, tipo, *a):
        if tipo == 'log':
            self._anotar(a[0])
        elif tipo == 'conectado':
            self.conectado, self.trabajando = True, False
            self._anotar(f"Conectado a {self.cfg['puerto']}.")
            self._estado('nada', 'Esperando módulo...\nConecta el Bluetooth al Nano')
        elif tipo == 'sin_puente':
            self.conectado = self.trabajando = False
            self._estado('error', 'El Nano no tiene el programa puente.\nPulsa «Cargar puente al Nano».')
            self._actualizar_botones()
            if messagebox.askyesno('Cargar puente', 'Este Nano todavía no tiene el programa puente.\n\n'
                                   '¿Lo cargo ahora? Tarda unos segundos.', parent=self.root):
                self._cargar()
        elif tipo == 'desconectado':
            self.conectado = self.trabajando = self.detectando = False
            self._anotar(a[0])
            self._estado('nada' if a[0] == 'Desconectado.' else 'error', 'Sin conectar\n' + a[0][:200])
        elif tipo == 'carga_avance':
            self._estado('trabajando', f'Subiendo el puente al Nano... {round(a[0] * 100)} %')
        elif tipo == 'carga_fin':
            ok, msg = a
            self.trabajando = False
            self._anotar(msg)
            if ok:
                self._conectar()
            else:
                lineas = msg.strip().splitlines()
                # Mensajes propios (cortos) completos; de la salida larga de arduino-cli, la ultima linea
                texto = '\n'.join(lineas) if len(lineas) <= 3 else lineas[-1]
                self._estado('error', 'No se pudo subir el puente.\n' + texto[:240])
        elif tipo == 'detectar_progreso':
            i, total, txd, rxd, v = a
            self._estado('trabajando', f'Buscando el Bluetooth... {i}/{total}\n'
                                       f'TXD {txd}, RXD {rxd}, {v} baudios')
        elif tipo == 'detectar_fin':
            hallado, msg = a
            self.detectando = self.trabajando = False
            self._anotar(msg)
            if hallado:
                self.c_txd.set(hallado[0])
                self.c_rxd.set(hallado[1])
                self.c_vel.set(str(hallado[2]))
                self._guardar()
                self._estado('ok', msg)
            else:
                self._estado('error', msg)
        elif tipo == 'aparecio':
            self.nombre_actual = a[0]
            visto = f'«{a[0]}»' if a[0] is not None else '(este tipo no deja leer el nombre)'
            self._anotar(f'Módulo conectado: {visto}')
            self._estado('ok', f'Módulo conectado\nNombre actual: {visto}')
            if self.v_auto.get() and a[0] not in self.asignados:
                self._actualizar_botones()
                self._renombrar()
        elif tipo == 'se_fue':
            self.nombre_actual = None
            self.trabajando = False
            self._estado('nada', 'Esperando módulo...\nConecta el Bluetooth al Nano')
        elif tipo == 'renombrado':
            ok, nombre, leido, resp = a
            self.trabajando = False
            self._anotar(f'AT+NAME{nombre} -> {resp!r}')
            if ok:
                self.asignados.add(nombre)
                antes = self.nombre_actual
                self.nombre_actual = nombre if leido is None else leido
                self.lista.insert(0, f'✔  {nombre}' + (f'    (antes: {antes})' if antes else ''))
                self._estado('ok', f'¡Listo! Ahora se llama «{nombre}»\nQuítalo y conecta el siguiente')
                if self.v_numerar.get():
                    try:
                        self.v_numero.set(str(int(self.v_numero.get()) + 1))
                    except ValueError:
                        pass
            else:
                self._estado('error', f'No se pudo cambiar el nombre.\nEl módulo responde: {leido or resp!r}')
        self._actualizar_botones()


def main():
    if sys.stderr is None:  # pythonw (Windows) no tiene consola: los errores van a un archivo
        try:
            os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
            sys.stderr = open(os.path.join(os.path.dirname(CONFIG), 'errores.log'), 'a', encoding='utf-8')
        except OSError:
            pass
    if WINDOWS:
        try:  # letras nitidas en pantallas con escala y el icono propio en la barra de tareas
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('cracellch.RenombrarBluetooth')
        except Exception:
            pass
    root = tk.Tk(className='renombrar-bluetooth')
    try:
        if WINDOWS and os.path.exists(ICONO_ICO):
            root.iconbitmap(default=ICONO_ICO)
        elif os.path.exists(ICONO_PNG):
            root.iconphoto(True, tk.PhotoImage(file=ICONO_PNG))
    except tk.TclError:
        pass
    Ventana(root)
    root.minsize(480, 0)
    root.mainloop()


if __name__ == '__main__':
    main()
