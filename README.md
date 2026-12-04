# Renombrador de módulos Bluetooth BT04-A / HC-06

Cambia el nombre de módulos Bluetooth **BT04-A** (y HC-06) usando un **Arduino Nano** como puente. Pensado para preparar muchos robots a la vez: conectas un módulo, se renombra solo ("Bot 1", "Bot 2", …), lo quitas y conectas el siguiente.

Funciona en **Windows** y **Linux**.

📖 **[Guía paso a paso: cómo se usa](COMO-USAR.md)** · ⬇️ **[Descargar](https://github.com/cracellch/bt04-renombrador/releases/latest)**

<p align="center"><img src="img/ventana.png" alt="Ventana de Renombrar Bluetooth" width="420"></p>

Con él preparé más de 20 módulos para robots educativos: cada alumno encuentra *su* robot en la lista de Bluetooth, en vez de diez módulos llamados igual.

---

## Descargar e instalar

Descarga el instalador de tu sistema en **[Releases](https://github.com/cracellch/bt04-renombrador/releases/latest)**. No necesitas instalar Python ni el IDE de Arduino: el programa ya trae todo, incluso el programa puente para el Nano.

### Windows 10 / 11

1. Descarga `RenombrarBluetooth-<versión>-Windows-Setup.exe` y ábrelo.
2. Si Windows muestra «Windows protegió tu PC», pulsa **Más información → Ejecutar de todas formas** (pasa con programas que no están firmados).
3. Sigue el asistente. Se instala solo para tu usuario, sin pedir permisos de administrador, y queda en el menú Inicio como **Renombrar Bluetooth**.

Casi todos los Nano clones usan el chip **CH340**. Windows suele instalar su driver solo; si al conectar el Nano no aparece ningún puerto COM, instala `CH341SER.EXE` desde la página del fabricante, [WCH](https://www.wch-ic.com/downloads/CH341SER_EXE.html).

Para desinstalarlo: *Configuración → Aplicaciones → Renombrar Bluetooth → Desinstalar*.

### Linux (Ubuntu, Pop!_OS, Debian, Mint…)

Descarga `renombrar-bluetooth_<versión>_all.deb` e instálalo con doble clic o con:

```bash
sudo apt install ./renombrar-bluetooth_*_all.deb
```

Aparece **Renombrar Bluetooth** en el menú de aplicaciones. El paquete agrega una regla de udev para que puedas abrir el puerto del Nano sin estar en el grupo `dialout`. Desconecta y vuelve a conectar el Nano después de instalar.

> En Ubuntu 22.04 y derivados, el paquete `brltty` (lector braille) a veces "se roba" los Nano con CH340 y el puerto `/dev/ttyUSB0` desaparece al conectarlo. Si no usas lector braille: `sudo apt remove brltty`.

**Otras distribuciones:** instala `tkinter` y `pyserial` con tu gestor de paquetes, clona el repositorio y ejecuta `./instalar.sh`.

---

## Lo que nadie te dice del BT04-A

Estos detalles del firmware **BT04-A V2.0.2** me costó encontrarlos. Si tu módulo "no responde" o terminó llamándose `?`, probablemente es por esto:

| Detalle | Qué pasa |
|---|---|
| **`AT+NAME?` cambia el nombre, no lo consulta** | En la mayoría de los módulos `AT+NAME?` pregunta el nombre. En el BT04-A **pone `?` como nombre**. Lo mismo `AT+NAME=x`: el nombre queda `=x`. |
| Consultar el nombre | `AT+NAME` (sin nada más) responde `+NAME=…`. |
| Cambiar el nombre | `AT+NAMEMiRobot` (pegado, sin `=`). Admite espacios: `AT+NAMEBot 3`. Máximo 20 caracteres. |
| Fin de línea | Los comandos llevan `\r\n` y van a **9600 baudios**. (El HC-06 clásico es al revés: sin fin de línea, y cierra el comando por tiempo). |
| Módulos "ZS-040" | Algunos módulos de 4 pines con "ZS-040" atrás parecen HC-06, pero traen este mismo firmware BT04. |
| Se pierden letras | Si el puente recibe del USB a 115200 mientras escribe al módulo a 9600 con `SoftwareSerial`, se pierden bytes. Los programas envían **un byte cada 3 ms**. |
| No uses D0/D1 | Si conectas el módulo a los pines del USB, ya no puedes cargar programas al Nano (`avrdude: resp=0xfe`). Usa otros pines con `SoftwareSerial`. |
| El LED debe parpadear | Los comandos AT solo funcionan si el módulo **no** está emparejado con nada. |

---

## Qué necesitas

- Arduino Nano (CH340 o FTDI, con bootloader nuevo o viejo, da igual).
- El módulo BT04-A o HC-06 que quieres renombrar.
- Una computadora con Windows 10/11 o Linux.

### Conexiones

| Módulo Bluetooth | Arduino Nano |
|---|---|
| VCC | 5V |
| GND | GND |
| TXD | D7 |
| RXD | D8 |

¿No sabes en qué pines quedó? La app tiene **Detectar pines**: lee qué pines están en HIGH (el TXD del módulo en reposo siempre lo está) y prueba combinaciones hasta que el módulo contesta.

---

## Uso

1. Conecta el Nano por USB, elige su puerto y pulsa **Cargar puente al Nano** (solo la primera vez por Nano). Si conectas un Nano sin el puente, la app te ofrece cargarlo.
2. Pulsa **Conectar** y conecta el módulo. El recuadro se pone verde y muestra su nombre actual.
3. Escribe el nombre o usa **Numerar** (prefijo + número) y pulsa **Renombrar**. El programa lee el nombre de vuelta para confirmar el cambio.
4. Con **Renombrar automáticamente**, cada módulo nuevo que conectes se renombra solo con el siguiente número.

La configuración se guarda en `~/.config/renombrar-bluetooth/config.json` (Linux) o en `%APPDATA%\Renombrar Bluetooth\config.json` (Windows).

### Desde la terminal (en serie)

Con el puente ya cargado. Si instalaste el `.deb`, el comando es `renombrar-bluetooth-serie`. Desde el código, `python3 renombrar_serie.py`:

```bash
renombrar-bluetooth-serie                                        # Bot 1 … Bot 9
renombrar-bluetooth-serie --prefijo RSUMO --ceros 4 --hasta 12   # RSUMO0001 … RSUMO0012
renombrar-bluetooth-serie --txd D9 --rxd D10 --puerto /dev/ttyACM0   # en Windows: --puerto COM5
```

Si no le das `--puerto`, usa el primer puerto USB que encuentre. Se queda esperando módulos. Salta los que ya tienen un nombre de la serie y guarda el número siguiente en `siguiente.txt`, así que puedes cortar con Ctrl+C y seguir después.

---

## Cómo funciona

```mermaid
flowchart LR
    PC["PC<br/>renombrar_bluetooth.py"] -- "USB 115200" --> NANO["Arduino Nano<br/>bt_bridge_any"]
    NANO -- "SoftwareSerial 9600<br/>(pines elegibles)" --> BT["BT04-A / HC-06"]
```

El sketch [`bt_bridge_any`](bt_bridge_any/bt_bridge_any.ino) reenvía todo entre el USB y el módulo. Además entiende tres órdenes de control de la PC:

| Bytes | Acción |
|---|---|
| `0x01 i` | Cambia la velocidad del módulo (9600, 38400, 57600, 115200, 19200, 4800, 2400, 1200). |
| `0x02 rx tx` | Cambia los pines (D2–D13, A0–A5 = 14–19) sin volver a cargar el sketch. |
| `0x03` | Responde `PINES:` + el nivel de D2…A5, para encontrar dónde está el TXD. |

El sketch va ya compilado en [`bt_bridge_any.hex`](bt_bridge_any/bt_bridge_any.hex). [`cargador_nano.py`](cargador_nano.py) lo sube al Nano hablando directamente con su bootloader (protocolo STK500, el mismo de `avrdude`): prueba el bootloader nuevo a 115200 y el viejo a 57600, escribe y verifica página por página. Por eso no hace falta `arduino-cli` (si lo tienes instalado, la app lo usa como plan B).

La interfaz es Tkinter, así que es la misma en Windows y Linux. Un solo hilo usa el puerto serie y le avisa a la ventana por una cola, así la ventana nunca se congela mientras espera al módulo.

---

## Armar los instaladores

Todo se arma desde Linux:

```bash
./empaquetar/construir_deb.sh        # dist/renombrar-bluetooth_<versión>_all.deb
sudo apt install nsis
./empaquetar/construir_windows.sh    # dist/RenombrarBluetooth-<versión>-Windows-Setup.exe
```

El instalador de Windows lleva su propio Python 3.12 (de [python-build-standalone](https://github.com/astral-sh/python-build-standalone)) con Tkinter y pyserial; las descargas se verifican con su SHA-256. La versión sale de `VERSION` en `renombrar_bluetooth.py`.

Si cambias el sketch, recompila el `.hex` con `./empaquetar/compilar_puente.sh` (usa `arduino-cli` o, si no está, `avr-gcc` con el paquete `arduino-core-avr`).

Al subir una etiqueta `v*` a GitHub, la acción [Instaladores](.github/workflows/instaladores.yml) arma los dos instaladores, los prueba (instala, abre y desinstala en un Windows real; instala y abre en Ubuntu) y los publica en Releases.

---

## Cómo se hizo

Lo desarrollé con **Claude Code (IA)** como asistente de programación. Yo hice las pruebas con los módulos reales, encontré los comportamientos raros del firmware y definí cómo tenía que funcionar para renombrar un salón completo. La IA me ayudó a escribir el código.

## Licencia

[MIT](LICENSE). Úsalo, cámbialo y compártelo.
