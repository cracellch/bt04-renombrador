#!/usr/bin/env python3
"""Renombrar Bluetooth: interfaz para cambiar el nombre de modulos BT04-A / HC-06.
Usa un Arduino Nano con el sketch bt_bridge_any como puente USB <-> modulo.
El boton "Cargar puente" sube ese sketch al Nano si todavia no lo tiene."""
import json, os, queue, re, shutil, subprocess, threading, time
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk
import serial
from serial.tools import list_ports

AQUI = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.expanduser('~/.config/renombrar-bluetooth/config.json')
SKETCH = os.path.join(AQUI, 'bt_bridge_any')
# Donde buscar arduino-cli: variable ARDUINO_CLI, junto a este archivo o en el PATH
ARDUINO_CLI = [
    os.environ.get('ARDUINO_CLI', ''),
    os.path.join(AQUI, 'arduino-cli'),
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
CONFIG_INICIAL = {'puerto': '/dev/ttyUSB0', 'txd': 'D7', 'rxd': 'D8', 'velocidad': 9600,
                  'tipo': 'bt04', 'numerar': True, 'prefijo': 'Bot ', 'numero': 2, 'auto': False}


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


class Puente:
    """El Nano con bt_bridge_any. 0x01 <i> = velocidad, 0x02 <rx> <tx> = pines."""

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
    """Unico hilo que toca el puerto serie. La interfaz le manda trabajos por una cola
    y el hilo le avisa de vuelta con aviso(tipo, ...) en el hilo de GTK."""

    def __init__(self, aviso):
        super().__init__(daemon=True)
        self.aviso = lambda *a: GLib.idle_add(lambda: aviso(*a) and False)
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
                self.aviso('desconectado', f'Se perdió el Nano ({e}).')
            except Exception as e:
                self.aviso('log', f'Error: {e}')

    # --- trabajos ---
    def conectar(self, cfg):
        self._soltar()
        self.cfg = dict(cfg)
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
        cli = next((c for c in ARDUINO_CLI if c and os.path.exists(c)), None)
        if not cli:
            self.aviso('carga_fin', False, 'No encontré arduino-cli.')
            return
        error = ''
        for cpu in ('atmega328', 'atmega328old'):  # bootloader nuevo y viejo
            if not os.path.exists(puerto):
                self.aviso('carga_fin', False, f'No encuentro el Nano en {puerto}. Conéctalo por USB.')
                return
            self.aviso('log', f'Subiendo puente (cpu={cpu})...')
            try:
                r = subprocess.run([cli, 'compile', '--upload', '-p', puerto,
                                    '-b', f'arduino:avr:nano:cpu={cpu}', SKETCH],
                                   capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired:
                error = 'La carga tardó demasiado.'
                continue
            if r.returncode == 0:
                self.aviso('carga_fin', True, f'Puente cargado (cpu={cpu}).')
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


CSS = b"""
.estado { font-size: 20px; font-weight: bold; padding: 16px; border-radius: 10px; color: #fff; }
.estado-nada { background: #5f6368; }
.estado-ok { background: #1e8e3e; }
.estado-trabajando { background: #e37400; }
.estado-error { background: #c5221f; }
.nombre { font-size: 22px; }
.titulo { font-weight: bold; font-size: 15px; }
.renombrar { font-size: 17px; font-weight: bold; padding: 8px 22px; }
"""


class Ventana(Gtk.Window):
    def __init__(self):
        super().__init__(title='Renombrar Bluetooth')
        self.set_default_size(560, 720)
        self.set_border_width(16)
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.cfg = dict(CONFIG_INICIAL)
        try:
            self.cfg.update(json.load(open(CONFIG)))
        except (OSError, ValueError):
            pass
        self.conectado = False
        self.trabajando = False
        self.detectando = False
        self.callar_combos = False  # True mientras la app cambia los combos por su cuenta
        self.nombre_actual = None
        self.asignados = set()  # nombres puestos en esta sesion: no se re-renombran en automatico

        self.t = Trabajador(self.evento)
        self.t.start()

        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add(caja)

        # 1. Conexion
        caja.pack_start(self._titulo('1. Pines del Nano donde conectaste el Bluetooth'), False, False, 0)
        g = Gtk.Grid(column_spacing=10, row_spacing=8)
        caja.pack_start(g, False, False, 0)
        self.c_puerto = Gtk.ComboBoxText(hexpand=True)
        b_refrescar = Gtk.Button.new_from_icon_name('view-refresh-symbolic', Gtk.IconSize.BUTTON)
        b_refrescar.set_tooltip_text('Buscar puertos')
        b_refrescar.connect('clicked', lambda *_: self._llenar_puertos())
        self.c_txd = self._combo(PINES, self.cfg['txd'])
        self.c_rxd = self._combo(PINES, self.cfg['rxd'])
        self.c_vel = self._combo([str(r) for r in RATES], str(self.cfg['velocidad']))
        self.c_tipo = Gtk.ComboBoxText()
        for k, v in TIPOS.items():
            self.c_tipo.append(k, v)
        self.c_tipo.set_active_id(self.cfg['tipo'])
        filas = [('Puerto USB', self.c_puerto, b_refrescar), ('TXD del Bluetooth → pin', self.c_txd, None),
                 ('RXD del Bluetooth → pin', self.c_rxd, None), ('Velocidad', self.c_vel, None),
                 ('Tipo de módulo', self.c_tipo, None)]
        for i, (txt, w, extra) in enumerate(filas):
            g.attach(Gtk.Label(label=txt, xalign=0), 0, i, 1, 1)
            g.attach(w, 1, i, 1 if extra else 2, 1)
            if extra:
                g.attach(extra, 2, i, 1, 1)
        for w in (self.c_txd, self.c_rxd, self.c_vel, self.c_tipo):
            w.connect('changed', self._cambio_conexion)

        fila = Gtk.Box(spacing=8)
        self.b_conectar = Gtk.Button(label='Conectar')
        self.b_conectar.connect('clicked', self._conectar)
        self.b_cargar = Gtk.Button(label='Cargar puente al Nano')
        self.b_cargar.set_tooltip_text('Sube el sketch bt_bridge_any (solo la primera vez por Nano)')
        self.b_cargar.connect('clicked', self._cargar)
        self.b_detectar = Gtk.Button(label='Detectar pines')
        self.b_detectar.set_tooltip_text('Prueba los pines del Nano hasta encontrar dónde contesta el Bluetooth')
        self.b_detectar.connect('clicked', self._detectar)
        fila.pack_start(self.b_conectar, True, True, 0)
        fila.pack_start(self.b_detectar, True, True, 0)
        fila.pack_start(self.b_cargar, True, True, 0)
        caja.pack_start(fila, False, False, 0)

        # Estado del modulo
        self.l_estado = Gtk.Label(label='Sin conectar', wrap=True, justify=Gtk.Justification.CENTER)
        self.l_estado.get_style_context().add_class('estado')
        caja.pack_start(self.l_estado, False, False, 4)

        # 2. Nombre
        caja.pack_start(self._titulo('2. Nombre nuevo'), False, False, 0)
        self.e_nombre = Gtk.Entry(max_length=MAX_NOMBRE, placeholder_text='Ej. Bot 3')
        self.e_nombre.get_style_context().add_class('nombre')
        self.e_nombre.connect('activate', self._renombrar)
        self.e_nombre.connect('changed', lambda *_: self._actualizar_botones())
        caja.pack_start(self.e_nombre, False, False, 0)

        fila = Gtk.Box(spacing=8)
        self.ch_numerar = Gtk.CheckButton(label='Numerar:', active=self.cfg['numerar'])
        self.e_prefijo = Gtk.Entry(text=self.cfg['prefijo'], width_chars=10, max_length=MAX_NOMBRE)
        self.s_numero = Gtk.SpinButton.new_with_range(0, 9999, 1)
        self.s_numero.set_value(self.cfg['numero'])
        fila.pack_start(self.ch_numerar, False, False, 0)
        fila.pack_start(Gtk.Label(label='prefijo'), False, False, 0)
        fila.pack_start(self.e_prefijo, False, False, 0)
        fila.pack_start(Gtk.Label(label='número'), False, False, 0)
        fila.pack_start(self.s_numero, False, False, 0)
        caja.pack_start(fila, False, False, 0)
        for w, sig in ((self.ch_numerar, 'toggled'), (self.e_prefijo, 'changed'),
                       (self.s_numero, 'value-changed')):
            w.connect(sig, lambda *_: self._sugerir())

        self.ch_auto = Gtk.CheckButton(label='Renombrar automáticamente cada módulo nuevo que conecte',
                                       active=self.cfg['auto'])
        self.ch_auto.connect('toggled', lambda *_: self._guardar())
        caja.pack_start(self.ch_auto, False, False, 0)

        self.b_renombrar = Gtk.Button(label='Renombrar')
        self.b_renombrar.get_style_context().add_class('suggested-action')
        self.b_renombrar.get_style_context().add_class('renombrar')
        self.b_renombrar.connect('clicked', self._renombrar)
        caja.pack_start(self.b_renombrar, False, False, 0)

        # 3. Historial
        caja.pack_start(self._titulo('Renombrados en esta sesión'), False, False, 0)
        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        sc = Gtk.ScrolledWindow(min_content_height=120)
        sc.add(self.lista)
        caja.pack_start(sc, True, True, 0)

        exp = Gtk.Expander(label='Detalles')
        self.log = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        sc = Gtk.ScrolledWindow(min_content_height=90)
        sc.add(self.log)
        exp.add(sc)
        caja.pack_start(exp, False, False, 0)

        self._llenar_puertos()
        self._sugerir()
        self._estado('nada', 'Sin conectar\nElige el puerto y pulsa Conectar')
        self.connect('destroy', lambda *_: (self._guardar(), Gtk.main_quit()))

    # --- utilidades de interfaz ---
    def _titulo(self, txt):
        l = Gtk.Label(label=txt, xalign=0)
        l.get_style_context().add_class('titulo')
        return l

    def _combo(self, valores, actual):
        c = Gtk.ComboBoxText()
        for v in valores:
            c.append(v, v)
        c.set_active_id(actual)
        return c

    def _llenar_puertos(self):
        puertos = sorted(p.device for p in list_ports.comports()
                         if 'USB' in p.device or 'ACM' in p.device)
        actual = self.c_puerto.get_active_id() or self.cfg['puerto']
        self.c_puerto.remove_all()
        for p in puertos:
            self.c_puerto.append(p, p)
        if not self.c_puerto.set_active_id(actual) and puertos:
            self.c_puerto.set_active(0)

    def _leer_cfg(self):
        self.cfg.update(puerto=self.c_puerto.get_active_id() or self.cfg['puerto'],
                        txd=self.c_txd.get_active_id(), rxd=self.c_rxd.get_active_id(),
                        velocidad=int(self.c_vel.get_active_id()), tipo=self.c_tipo.get_active_id(),
                        numerar=self.ch_numerar.get_active(), prefijo=self.e_prefijo.get_text(),
                        numero=int(self.s_numero.get_value()), auto=self.ch_auto.get_active())
        return self.cfg

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
            json.dump(self._leer_cfg(), open(CONFIG, 'w'), indent=2)
        except OSError:
            pass

    def _sugerir(self):
        numerar = self.ch_numerar.get_active()
        self.e_prefijo.set_sensitive(numerar)
        self.s_numero.set_sensitive(numerar)
        if numerar:
            self.e_nombre.set_text(f'{self.e_prefijo.get_text()}{int(self.s_numero.get_value())}')
        self._guardar()

    def _estado(self, clase, texto):
        ctx = self.l_estado.get_style_context()
        for c in ('nada', 'ok', 'trabajando', 'error'):
            ctx.remove_class(f'estado-{c}')
        ctx.add_class(f'estado-{clase}')
        self.l_estado.set_text(texto)

    def _anotar(self, txt):
        buf = self.log.get_buffer()
        buf.insert(buf.get_end_iter(), time.strftime('%H:%M:%S ') + txt + '\n')
        self.log.scroll_to_iter(buf.get_end_iter(), 0, False, 0, 0)

    def _actualizar_botones(self):
        self.b_conectar.set_label('Desconectar' if self.conectado else 'Conectar')
        self.b_conectar.set_sensitive(not self.trabajando)
        self.b_cargar.set_sensitive(not self.trabajando)
        self.b_detectar.set_label('Cancelar búsqueda' if self.detectando else 'Detectar pines')
        self.b_detectar.set_sensitive(self.detectando or (self.conectado and not self.trabajando))
        for w in (self.c_puerto, self.c_txd, self.c_rxd, self.c_vel, self.c_tipo):
            w.set_sensitive(not self.trabajando)
        listo = self.conectado and self.t.presente and not self.trabajando
        self.b_renombrar.set_sensitive(listo and bool(self.e_nombre.get_text().strip()))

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
        if self.callar_combos:
            return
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
        self._guardar()
        self.trabajando = True
        self.conectado = False
        self._estado('trabajando', 'Subiendo el puente al Nano...\n(tarda unos 20 s)')
        self._actualizar_botones()
        self.t.pedir(self.t.cargar_puente, self._leer_cfg()['puerto'])

    def _renombrar(self, *_):
        nombre = self.e_nombre.get_text().strip()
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

    # --- avisos del hilo serie ---
    def evento(self, tipo, *a):
        if tipo == 'log':
            self._anotar(a[0])
        elif tipo == 'conectado':
            self.conectado, self.trabajando = True, False
            self._anotar(f"Conectado a {self.cfg['puerto']}.")
            self._estado('nada', 'Esperando módulo...\nConecta el Bluetooth al Nano')
        elif tipo == 'sin_puente':
            self.conectado, self.trabajando = False, False
            self._estado('error', 'El Nano no tiene el puente.\nPulsa «Cargar puente al Nano».')
        elif tipo == 'desconectado':
            self.conectado = self.trabajando = self.detectando = False
            self._anotar(a[0])
            self._estado('nada' if a[0] == 'Desconectado.' else 'error', 'Sin conectar\n' + a[0][:120])
        elif tipo == 'carga_fin':
            ok, msg = a
            self.trabajando = False
            self._anotar(msg)
            if ok:
                self._conectar()
            else:
                self._estado('error', 'No se pudo subir el puente.\n' + msg.splitlines()[-1][:120]
                             if msg else 'No se pudo subir el puente.')
        elif tipo == 'detectar_progreso':
            i, total, txd, rxd, v = a
            self._estado('trabajando', f'Buscando el Bluetooth... {i}/{total}\n'
                                       f'TXD {txd}, RXD {rxd}, {v} baudios')
        elif tipo == 'detectar_fin':
            hallado, msg = a
            self.detectando = self.trabajando = False
            self._anotar(msg)
            if hallado:
                self.callar_combos = True
                self.c_txd.set_active_id(hallado[0])
                self.c_rxd.set_active_id(hallado[1])
                self.c_vel.set_active_id(str(hallado[2]))
                self.callar_combos = False
                self._guardar()
                self._estado('ok', msg)
            else:
                self._estado('error', msg)
        elif tipo == 'aparecio':
            self.nombre_actual = a[0]
            visto = f'«{a[0]}»' if a[0] is not None else '(este tipo no deja leer el nombre)'
            self._anotar(f'Módulo conectado: {visto}')
            self._estado('ok', f'Módulo conectado\nNombre actual: {visto}')
            if self.ch_auto.get_active() and a[0] not in self.asignados:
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
                fila = Gtk.Label(label=f'✔  {nombre}' + (f'   (antes: {antes})' if antes else ''),
                                 xalign=0, margin=6)
                self.lista.prepend(fila)
                fila.show()
                self._estado('ok', f'¡Listo! Ahora se llama «{nombre}»\nQuítalo y conecta el siguiente')
                if self.ch_numerar.get_active():
                    self.s_numero.set_value(self.s_numero.get_value() + 1)
            else:
                self._estado('error', f'No se pudo cambiar el nombre.\nEl módulo responde: {leido or resp!r}')
        self._actualizar_botones()


if __name__ == '__main__':
    Ventana().show_all()
    Gtk.main()
