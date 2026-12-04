# Cómo usar Renombrar Bluetooth

Guía paso a paso para cambiar el nombre de módulos Bluetooth **BT04-A** y **HC-06** con un **Arduino Nano**, uno o muchos seguidos.

<p align="center"><img src="img/ventana.png" alt="Ventana de Renombrar Bluetooth" width="380"></p>

**Contenido:** [1. Instalar](#1-instalar) · [2. Conectar el módulo](#2-conectar-el-módulo-al-nano) · [3. Cargar el puente](#3-la-primera-vez-cargar-el-puente-al-nano) · [4. Renombrar uno](#4-renombrar-un-módulo) · [5. Renombrar muchos](#5-renombrar-muchos-seguidos-un-salón-completo) · [6. Detectar pines](#6-si-no-sabes-en-qué-pines-quedó) · [7. HC-06 clásico](#7-módulos-hc-06-clásicos) · [8. Problemas comunes](#8-problemas-comunes)

---

## 1. Instalar

Descarga el instalador en **[Releases](https://github.com/cracellch/bt04-renombrador/releases/latest)**.

**Windows 10 / 11**
1. Abre `RenombrarBluetooth-<versión>-Windows-Setup.exe`.
2. Si aparece «Windows protegió tu PC», pulsa **Más información → Ejecutar de todas formas** (el instalador no está firmado).
3. Sigue el asistente. Al final puedes marcar «Crear un acceso directo en el escritorio».
4. Ábrelo desde el menú Inicio: **Renombrar Bluetooth**.

**Linux (Ubuntu, Pop!_OS, Debian, Mint)**
```bash
sudo apt install ./renombrar-bluetooth_<versión>_all.deb
```
Ábrelo desde el menú de aplicaciones: **Renombrar Bluetooth**. Si ya tenías el Nano conectado, desconéctalo y vuelve a conectarlo una vez después de instalar.

No hace falta instalar Python ni el IDE de Arduino.

---

## 2. Conectar el módulo al Nano

| Módulo Bluetooth | Arduino Nano |
|---|---|
| VCC | 5V |
| GND | GND |
| TXD | D7 |
| RXD | D8 |

- Puedes usar otros pines (D2 a D13, A0 a A5). Solo **no uses D0 ni D1**, porque son los del USB.
- El LED del módulo debe **parpadear**. Si está fijo, el módulo está emparejado con algún celular o computadora: desempareja o apaga el Bluetooth de ese aparato. Emparejado no acepta cambios de nombre.
- Conecta el Nano a la computadora con un cable USB **de datos**. Algunos cables solo cargan y la computadora no ve el Nano.

---

## 3. La primera vez: cargar el puente al Nano

El Nano necesita un programa pequeño (el "puente") que pasa los mensajes entre la computadora y el módulo. Se carga **una sola vez por Nano**:

1. Conecta el Nano por USB y abre la app.
2. En **Puerto USB** elige el Nano. En Windows se llama `COMx`, por ejemplo `COM5 (USB-SERIAL CH340)`. En Linux, `/dev/ttyUSB0` o `/dev/ttyACM0`. Si no aparece, pulsa **Buscar**.
3. Pulsa **Cargar puente al Nano**. Tarda unos segundos y muestra el avance en porcentaje.

Cuando termina, la app se conecta sola. Si pulsas **Conectar** con un Nano que no tiene el puente, la app te pregunta si quieres cargarlo.

---

## 4. Renombrar un módulo

1. Elige el puerto, revisa que los pines coincidan con tu cableado (**TXD → D7**, **RXD → D8**) y pulsa **Conectar**.
2. Conecta el módulo. El recuadro se pone **verde** y muestra su nombre actual, por ejemplo `«BT04-A»`.
3. En **Nombre nuevo** escribe el nombre. Máximo 20 caracteres; letras sin acento, números, espacios y signos básicos.
4. Pulsa **Renombrar** (o Enter).

La app lee el nombre de vuelta para confirmar el cambio: verás «¡Listo! Ahora se llama…» y el módulo queda en la lista **Renombrados en esta sesión**.

---

## 5. Renombrar muchos seguidos (un salón completo)

1. Marca **Numerar** y escribe el **prefijo** y el **número** inicial, por ejemplo prefijo `Bot ` y número `1`. El nombre se arma solo: `Bot 1`.
2. Marca **Renombrar automáticamente cada módulo nuevo que conecte**.
3. Pulsa **Conectar**.
4. Conecta el primer módulo: se renombra solo a `Bot 1`. Cuando diga «Quítalo y conecta el siguiente», cambia de módulo. El siguiente queda como `Bot 2`, y así sigue.

Consejos:
- **Etiqueta cada módulo** (o el robot) con su número en cuanto se renombre, para no confundirlos.
- El número siguiente se guarda: si cierras la app, al abrirla continúa donde te quedaste.
- Un módulo que ya renombraste en esta sesión no se vuelve a renombrar si lo conectas otra vez.
- ¿Quieres números con ceros a la izquierda (`RSUMO0001`, `RSUMO0002`…)? Usa el modo de terminal con `--ceros 4` (ver el [README](README.md#desde-la-terminal-en-serie)).

---

## 6. Si no sabes en qué pines quedó

Con la app conectada y el módulo conectado al Nano, pulsa **Detectar pines**. La app prueba combinaciones de pines y velocidades hasta que el módulo contesta, y deja elegidos los correctos. Puedes cancelar la búsqueda con el mismo botón.

---

## 7. Módulos HC-06 clásicos

En **Tipo de módulo** elige **HC-06 clásico (sin fin de línea)**. Ese firmware no deja leer el nombre actual, así que la app confirma el cambio con la respuesta `OK` del módulo en lugar de leer el nombre.

Los módulos de 4 pines con la leyenda **ZS-040** atrás suelen traer el mismo firmware que el BT04-A: déjalos en **BT04-A / HC-06 nuevo**.

---

## 8. Problemas comunes

| Lo que ves | Qué hacer |
|---|---|
| No aparece ningún puerto (Windows) | Instala el driver del chip CH340 (`CH341SER.EXE`, de [WCH](https://www.wch-ic.com/downloads/CH341SER_EXE.html)) y prueba otro cable USB. |
| No aparece ningún puerto (Linux) | En Ubuntu 22.04 y derivados, quita el lector braille que "se roba" el CH340: `sudo apt remove brltty`. Desconecta y vuelve a conectar el Nano. |
| «El puerto está ocupado» | Cierra el IDE de Arduino, su Monitor Serie o cualquier programa que use el Nano. |
| «Linux no te deja abrir el puerto» | Si instalaste desde el código y no con el `.deb`: `sudo usermod -aG dialout $USER` y vuelve a iniciar sesión. |
| «El Nano no tiene el programa puente» | Pulsa **Cargar puente al Nano** (paso 3). |
| «No se pudo subir el puente» | Cierra otros programas que usen el puerto, prueba otro cable o puerto USB y vuelve a intentar. |
| Se queda en «Esperando módulo…» | Revisa VCC y GND, que el LED del módulo parpadee y que TXD/RXD estén en los pines elegidos. Si no estás seguro, usa **Detectar pines**. |
| «No se pudo cambiar el nombre» | El módulo puede estar emparejado (LED fijo): desempareja y vuelve a intentar. Revisa también **Tipo de módulo**. |
| El celular sigue mostrando el nombre viejo | Los celulares guardan el nombre de los dispositivos que ya vieron. Apaga y prende el Bluetooth del celular, o "olvida" el dispositivo y búscalo otra vez. |
| La app se cierra sola en Windows | Revisa el archivo `%APPDATA%\Renombrar Bluetooth\errores.log` y abre un *issue* en GitHub con su contenido. |

---

¿Algo no funciona o tienes una idea? Abre un [issue](https://github.com/cracellch/bt04-renombrador/issues).
