Cambia el nombre de módulos Bluetooth **BT04-A** y **HC-06** usando un **Arduino Nano** como puente. Ideal para preparar muchos robots seguidos: "Bot 1", "Bot 2", "Bot 3"…

No necesitas instalar Python ni el IDE de Arduino: el instalador trae todo.

## Descargar

| Sistema | Archivo | Cómo instalar |
|---|---|---|
| **Windows 10 / 11** | `RenombrarBluetooth-2.0.0-Windows-Setup.exe` | Ábrelo y sigue el asistente. Si aparece «Windows protegió tu PC», pulsa *Más información → Ejecutar de todas formas* (no está firmado). |
| **Ubuntu / Pop!_OS / Debian / Mint** | `renombrar-bluetooth_2.0.0_all.deb` | `sudo apt install ./renombrar-bluetooth_2.0.0_all.deb` |

## Cómo se usa (resumen)

1. Conecta el módulo al Nano: **VCC → 5V**, **GND → GND**, **TXD → D7**, **RXD → D8**. El LED del módulo debe parpadear (sin emparejar).
2. Conecta el Nano por USB, abre **Renombrar Bluetooth**, elige el puerto y pulsa **Cargar puente al Nano** (solo la primera vez por Nano).
3. Pulsa **Conectar**. Al conectar el módulo, el recuadro se pone verde y muestra su nombre actual.
4. Escribe el nombre nuevo y pulsa **Renombrar**.
5. Para muchos módulos: marca **Numerar** (prefijo + número) y **Renombrar automáticamente**, y ve cambiando de módulo.

📖 Guía completa, con solución de problemas: **[Cómo usar Renombrar Bluetooth](https://github.com/cracellch/bt04-renombrador/blob/main/COMO-USAR.md)**

## Novedades de la 2.0.0

- Instaladores para Windows y Linux; la misma app en los dos sistemas.
- **Cargar puente al Nano** ya no necesita `arduino-cli`: habla directo con el bootloader del Nano (nuevo o viejo) y verifica lo escrito.
- En Linux ya no hace falta estar en el grupo `dialout`.
- Si conectas un Nano sin el puente, la app ofrece cargarlo.
- Icono nuevo y acceso en el menú Inicio / menú de aplicaciones.
