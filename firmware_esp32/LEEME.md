# Firmware del ESP32-C6 (placa portadora v1)

Sustituye a la Raspberry: emula la cámara del coche en el bus privado para que el radar mida, decodifica sus pistas y las sirve en la **misma pantalla web** (`radar_toyota/pantalla.html`, embebida tal cual) por su propio wifi. Es la traducción a C de `camara.py`, `comun.py`, `pantalla.py` y la parte de códigos de avería de `diagnostico.py`.

- **Placa:** la portadora de [`placa/`](../placa/DISENO.md), con una ESP32-C6-DevKitC-1-N8 de Espressif o una **Waveshare ESP32-C6-DEV-KIT-N8** (la usada en las pruebas; mismo pinout) y dos TJA1051.
- **Estado (2026-11-19):**
  - Compila con ESP-IDF 6.1.1.
  - Las pruebas en el PC pasan contra las grabaciones de campo. Las tramas de la cámara salen idénticas a las de `camara.py` y las pistas, a las de `pantalla.py`, en las 78 323 fotos comparables.
  - **Probado en la Waveshare suelta** en modo demostración (ver «Probado en la placa»): cámara, recepción por el controlador CAN, decodificador, wifi y pantalla en el móvil.
  - **Sin probar con el radar:** faltan la placa y los transceptores. Ver «Primera prueba con el radar».

## Qué hace

| Parte | Cómo | Igual que en la Raspberry |
|---|---|---|
| Cámara emulada | Bus privado (TWAI0), 500 kbit/s: 0x128 cada 32 ms, 0x160/0x161 cada 64 ms (velocidad en la 0x161), 0x240–0x248 cada 50 ms con contador 1–7, 0x130 cada 1 s, 0x440/0x441 cada 500 ms, checksum Toyota | `camara.py`: mismas plantillas, contadores y planificador. Velocidad inicial 0 km/h |
| Pistas | Estado 0x123 y pistas A/B 0x180–0x19F; una «foto» por ciclo completo (al llegar la 0x19F), o cada 0,5 s si el radar calla | `pantalla.py` con `MIN_V_NO_VALIDA = 0`: todas las pistas a menos de 255 m, con `ok` según openpilot (VALID = 1 o puntuación > 50) |
| `/datos` | Server-Sent Events, un JSON por ciclo (20 Hz): `t, ciclo, vivo, velocidad, estado, prefallo, invalidez, pistas[i, x, y, v, a, p, n, ok, r, ang]` y, además, `bateria` | El mismo JSON; los números se escriben como `json.dumps(round(x, n))` de Python |
| `/velocidad?v=5` | Cambia la velocidad emulada (0–200 km/h) | Igual |
| `/dtc` | Diagnóstico UDS de solo lectura por el bus del coche (TWAI1): 3E 00, software (F181) y códigos de avería (19 02 FF), en JSON | `diagnostico.py` (0x750/0x758, subdirección 0x0F) |
| `/estado` | Estado del firmware: buses (tramas, errores, bus off), wifi, batería, memoria | — |
| Wifi | Punto de acceso propio («radar», 192.168.4.1) y, si se configura, también el hotspot del móvil. `radar.local` por mDNS | En la Pi el punto de acceso no funcionó; aquí van los dos a la vez |
| Batería | ADC en GPIO3 (divisor 100 k / 22 k después de D1, más 0,4 V del diodo); campo `bateria` en el JSON y chip en la pantalla, en rojo por debajo de 11,5 V | La Raspberry no la manda y la pantalla esconde el chip |
| Motor | **Lo primero al arrancar: EN del TMC2209 (GPIO15) a 1**, driver desactivado. Ya lo hace el bootloader, a los pocos ms del reset. El control del motor y del servo queda para después; los pines están en `main/pines.h` | — |

## Ficheros

| Fichero | Qué es |
|---|---|
| `components/protocolo_radar/` | **La lógica del protocolo en C portable, sin nada de ESP-IDF**: `camara_emulada.c` (tramas y planificador), `decodificador_radar.c` (estado, pistas y JSON) y `uds_radar.c` (ISO-TP y códigos de avería). Es lo que se prueba en el PC |
| `main/main.c` | Arranque y resumen cada 10 s por el puerto serie |
| `main/bus_can.c` | Los dos TWAI (driver `esp_twai`): cámara, recepción, diagnóstico y recuperación del bus |
| `main/datos_radar.c` | Decodificador compartido entre tareas, velocidad y foto de `/datos` |
| `main/servidor_web.c`, `main/red_wifi.c` | Servidor web y wifi (punto de acceso, móvil, mDNS, NTP) |
| `main/bateria.c`, `main/motor.c`, `main/pines.h` | Batería, seguridad del motor y pines de la placa |
| `main/demo.c`, `main/demo_radar.bin` | Modo demostración: 40 s grabados en el campo (ver abajo) |
| `bootloader_components/motor_seguro/` | Gancho del bootloader que desactiva el driver del motor nada más arrancar |
| `main/Kconfig.projbuild` | Opciones del menú «Radar TSS2» de `idf.py menuconfig` |
| `sdkconfig.defaults`, `particiones.csv` | Configuración de partida (8 MB de flash, 3 MB para el programa, FreeRTOS a 1 kHz) |
| `secretos.defaults.ejemplo` | Ejemplo de las contraseñas del wifi (el de verdad, `secretos.defaults`, no va a git) |
| `pruebas_pc/` | Pruebas en el PC: `probar.py` y `herramienta_pc.c` |
| `herramientas/hacer_demo.py` | Saca de un candump la grabación del modo demostración |

## Compilar y flashear

### Lo que hay que instalar (una vez)

Probado con: ESP-IDF 6.1.1 en `C:\esp\esp-idf`, sus herramientas en `%USERPROFILE%\.espressif` y w64devkit (gcc para las pruebas) en `%LOCALAPPDATA%\Programs\w64devkit`. En otro PC con Windows, Python 3 y Git, desde **PowerShell** (el instalador de ESP-IDF no admite Git Bash):

```powershell
git clone -b v6.1.1 --depth 1 --recursive --shallow-submodules https://github.com/espressif/esp-idf.git C:\esp\esp-idf
$env:IDF_PATH = 'C:\esp\esp-idf'
python C:\esp\esp-idf\tools\idf_tools.py install --targets=esp32c6
python C:\esp\esp-idf\tools\idf_tools.py install-python-env --features=core
```

- **Error `CERTIFICATE_VERIFY_FAILED`** al descargar (pasó en este PC): antes, `$env:SSL_CERT_FILE = 'C:\Program Files\Git\mingw64\etc\ssl\certs\ca-bundle.crt'`, el almacén de certificados de Git. También hace falta al compilar la primera vez, porque se descarga el componente mDNS.
- Ocupa unos 2,5 GB.

### Contraseñas del wifi

Copia `secretos.defaults.ejemplo` como `secretos.defaults` y pon:
- la contraseña del wifi propio (8 caracteres o más);
- si quieres, el nombre y la contraseña del hotspot del móvil.

`secretos.defaults` y `sdkconfig` no van a git (`.gitignore`). Los `.defaults` solo se aplican al crear `sdkconfig`: si cambias las contraseñas, borra `sdkconfig` y vuelve a compilar, o cámbialas con `idf.py menuconfig`, menú «Radar TSS2 → Wifi».

**Sin contraseña, el wifi propio sale abierto** (lo avisa por el puerto serie).

### Compilar

En PowerShell:

```powershell
$env:SSL_CERT_FILE = 'C:\Program Files\Git\mingw64\etc\ssl\certs\ca-bundle.crt'   # solo si da el error de certificados
. C:\esp\esp-idf\export.ps1
cd <carpeta del repositorio>\firmware_esp32
idf.py build
```

### Flashear

La Waveshare tiene **un solo USB-C** con un hub dentro y salen dos puertos:
- **COM3** (CH343): el puerto serie del ESP32 (UART0, donde salen los mensajes);
- **COM4**: el USB nativo del C6.

Se flashea por cualquiera de los dos. Con la DevKitC-1 de Espressif, el USB-C marcado «UART».

```powershell
idf.py -p COM3 flash monitor     # Ctrl+] para salir del monitor
```

El monitor enseña al arrancar la dirección de la pantalla y, cada 10 s, un resumen: ciclos del radar por segundo, pistas, batería, tramas por segundo y errores de cada bus.

### Modo demostración (sin radar ni transceptores)

Para probar el wifi y la pantalla con el ESP32 suelto. Reproduce en bucle 40 s de la sesión del trípode (2026-11-06, 12:17:27, personas andando por los lados). Las tramas salen por el bus privado en **bucle interno** (TX y RX en el mismo pin, sin esperar ACK) y vuelven por el mismo camino que las del radar: interrupción, cola y decodificador. Así se prueba todo menos el transceptor. La cámara se sigue emulando y el resumen enseña cuántas tramas de cada mensaje le vuelven por segundo, para comprobar los periodos en el chip.

Se compila en su propia carpeta, sin tocar la compilación normal:

```powershell
idf.py -B build_demo -D SDKCONFIG=build_demo/sdkconfig -D DEMO=1 build
idf.py -B build_demo -p COM3 flash monitor
```

**No usar con el radar conectado.** La grabación se cambia con `python -I herramientas/hacer_demo.py CANDUMP.log.gz HH:MM:SS HH:MM:SS`.

## Usarlo

1. Conéctate al wifi **«radar»** desde el móvil o el PC.
2. Abre **http://192.168.4.1/** o **http://radar.local/**. Es la misma pantalla de la Raspberry; si tiene batería, además sale el chip «batería».
3. Con el hotspot del móvil configurado, el ESP32 está también en esa red. Su IP sale en el monitor, y `radar.local` funciona si el navegador resuelve mDNS.
   - Ojo: al conectarse al móvil, el wifi propio pasa al canal del móvil (la radio es una). Quien esté conectado a «radar» puede perder la conexión un momento.

**Si en el móvil no carga:**
- **Navegador:** en el móvil de las pruebas (Android) cargaba con **Edge** y no con **Chrome**: con Chrome la petición ni siquiera llega al ESP32 (se ve en el monitor, que apunta cada página pedida con la IP de quien la pide). Lo más probable es la opción de Chrome «Usar siempre conexiones seguras» (Ajustes → Privacidad y seguridad), que intenta https; sin confirmar. Seguramente era también lo que impedía abrir la pantalla de la Raspberry desde el móvil.
- **Red:** si Android avisa de que «radar» no tiene Internet, hay que elegir seguir conectado.
- **Otras causas:** una VPN o los datos móviles pueden llevarse el tráfico.

Rutas, como en `pantalla.py`:
- **`/datos`:** el flujo de datos. Admite hasta 4 navegadores a la vez (`CONFIG_RADAR_MAX_CLIENTES_SSE`).
- **`/velocidad?v=5`:** cambia la velocidad emulada.

Y dos más:
- **`/dtc`:** diagnóstico por el bus del coche. Tarda hasta 3 s. Devuelve, por ejemplo, `{"responde":true,"software":"8821F3301200","dtc":[{"codigo":"U010487","estado":40,"texto":"confirmado","explicacion":"Sin comunicación con la cámara…"}],"error_dtc":null}`.
- **`/estado`:** buses, wifi, batería y memoria. Sirve para ver si hay tramas perdidas o el bus está en error.

### Opciones (`idf.py menuconfig` → «Radar TSS2»)

| Opción | Por defecto | Para qué |
|---|---|---|
| Wifi propio: nombre, contraseña y canal | `radar`, sin contraseña, 6 | Mejor en `secretos.defaults` |
| Hotspot del móvil: nombre y contraseña | ninguno | |
| Nombre mDNS, puerto web | `radar`, 80 | `http://radar.local/` |
| Velocidad emulada al arrancar | 0 km/h | Radar quieto, la que da más pistas |
| Bus del coche solo escuchando | no | En el banco el radar necesita que alguien confirme (ACK) sus tramas del bus del coche, como hacía can0 de la Raspberry. En un coche de verdad, sí: entonces `/dtc` no funciona |
| Modo demostración | no | Ver arriba |
| Batería: caída del diodo, ajuste, mínimo | 400 mV, 1000, 3000 mV | Ver «Batería» |

## Pruebas en el PC

```bash
python -I firmware_esp32/pruebas_pc/probar.py            # todo, ~40 s
python -I firmware_esp32/pruebas_pc/probar.py --rapido   # sin las grabaciones largas
```

Compila `herramienta_pc.c` con gcc (lo busca en el PATH o en la carpeta de w64devkit) junto con la biblioteca `protocolo_radar` tal cual va al ESP32. Importa `camara.py` y `comun.py` de la Raspberry sin modificarlos. Resultado del 2026-11-19: **72 comprobaciones, todas bien.**

| Prueba | Contra qué | Resultado |
|---|---|---|
| Tramas de la cámara | `camara.py`: 20 seguidas de cada uno de los 15 mensajes y la 0x161 a 16 velocidades (empates de redondeo y límites incluidos) | Idénticas |
| Planificador | El bucle de `camara.py` con un reloj simulado, 10 s | Las mismas 2489 tramas en los mismos milisegundos |
| Bus real | Las tramas de cámara que mandó la Raspberry en el campo (candump de las 11:54, 400 000 líneas) | Todas salen del emulador; contadores 1–7 seguidos, salvo un hueco de 250–300 ms del candump con el salto que toca; periodos medianos 32/50/64/500/1000 ms |
| Números del JSON | `json.dumps(round(x, n))` de Python, 76 429 valores | Idénticos: redondeo del valor binario exacto, empates al par |
| Decodificador | El candump de cada sesión pasado por el decodificador en C, con la foto sacada **en el mismo instante** que cada línea de las grabaciones `.sse` de `pantalla.py`: 104152 (solo válidas), 115427 (solo válidas), 122650 (no válidas a ≥ 0,8 m/s) y 123433 (todas, con `ok`) | **78 323 fotos y 274 427 pistas idénticas campo a campo**, más vivo, estado, prefallo, invalidez y el contador de ciclos |
| Diagnóstico UDS | Un radar simulado que contesta lo del 2026-11-06 (respuesta larga en 4 tramas, «respuesta pendiente», trama fuera de orden, sin respuesta) y `comun.py` | Software 8821F3301200 y los 3 códigos con los textos de `diagnostico.py` |

**Qué no se compara:**
- **Huecos del candump (91 fotos):** momentos en los que el candump de la Raspberry no grabó todas las tramas de un ciclo, que `pantalla.py` sí recibió. Se detectan con el contador de ciclo del byte 0 de cada trama del radar.
- **El principio y el final (952 fotos):** el primer segundo del candump (aún sin 0x123 ni 0x161) y lo que el `.sse` siguió grabando después de parar el candump.
- **La velocidad emulada (4 fotos):** sale distinta justo al cambiarla, porque la 0x161 sale hasta 64 ms después.

## Probado en la placa (Waveshare ESP32-C6-DEV-KIT-N8, sin transceptores, 2026-11-19)

**Modo demostración**, por el puerto serie:
- **Decodificador:** 20,0 ciclos/s y 7–12 pistas por foto, con la grabación pasando de verdad por el controlador CAN (bucle interno).
- **Bus privado:** unas 897 tramas/s enviadas y otras tantas recibidas, ninguna perdida ni fallida en 6 minutos.
- **Periodos de la cámara medidos en el chip:**
  - 0x128: 31,2/s (cada 32 ms);
  - 0x160/0x161: 15,6/s (64 ms);
  - 0x240–0x248: 20,0/s (50 ms);
  - 0x130: 1,0/s;
  - 0x440/0x441: 2,0/s.
- **Batería:** sin divisor, el pin lee 0,2–0,3 V, así que no se manda.
- **Memoria libre:** 237 KB.
- **Autoprueba web:** el ESP32 se pide a sí mismo, por 127.0.0.1, la página (200, 21 642 bytes), `/velocidad`, `/estado` y `/datos` (41 eventos en 2 s).
- **Móvil, conectado al wifi «radar»:** con Edge carga la pantalla y `/datos`. Con Chrome no llegaba ninguna petición (ver «Usarlo»).

**Firmware normal, sin transceptor:**
- **GPIO20 leía 0:** el RX del bus privado estaba siempre en dominante, porque el driver no pone el pad en función GPIO. El controlador creía el bus ocupado y no transmitía nunca. **Corregido** en `bus_can.c`, que configura los RX como entrada GPIO con pull-up antes de crear los nodos. Con el radar habría pasado lo mismo.
- **Sin eco en el RX:** el bus privado acaba en bus off. Se pide la recuperación cada segundo, con aviso las 3 primeras veces y luego cada 60.
- **Cola de transmisión llena:** se cuenta («sin sitio») sin llenar el monitor de errores del driver.

## Pines (placa portadora v1)

| GPIO | Función | | GPIO | Función |
|---|---|---|---|---|
| 21 / 20 | CAN privado TX / RX (TWAI0) | | 15 | EN del TMC2209 (1 = desactivado) |
| 19 / 18 | CAN del coche TX / RX (TWAI1) | | 23 / 22 | DIR / STEP del motor |
| 3 | Batería (ADC1_CH3) | | 10 / 11 | PDN_UART del TMC2209 (RX directo / TX por 1 k) |
| 0 | Servo (PWM) | | 1 | Fin de carrera (pull-up externo) |
| 2, 4, 5, 6, 7 | Expansión (J11) | | 8, 9, 12, 13, 16, 17 | No usar: LED RGB, BOOT, USB y UART0 |

## Detalles

- **Bus privado:**
  - Reintenta las tramas sin límite, como SocketCAN. La cámara pierde el arbitraje contra las ráfagas del radar (sus ids son más bajos), así que con «un solo intento» se perderían tramas.
  - Si el bus se apaga por errores (bus off), pide la recuperación cada segundo.
  - Si la cola de envío se llena (radar apagado: nadie confirma), las tramas se cuentan como «sin sitio» en `/estado` y no se mandan.
- **Pines RX:** se configuran como entrada GPIO con pull-up antes de crear los nodos TWAI (ver «Probado en la placa»).
- **Bus del coche:** participa en el bus (confirma las tramas del radar), pero solo transmite cuando se pide `/dtc`. Con 15 reintentos por trama.
- **`t` de `/datos`:**
  - La edad de las pistas (0,5 s) y `vivo` (1 s) se miden con el reloj monótono del ESP32.
  - Lo que se escribe en `t` es la hora real si hay NTP (conectado al móvil con datos) o, si no, los segundos desde el arranque. La pantalla solo usa diferencias de `t`, así que le da igual.
- **Bloques de pistas:** como en `comun.py`, se decodifican también los ids del TSS-P (0x210–0x22F), que este radar no manda.
- **Punto de muestreo del CAN:** 80 % (el que pone el driver a 500 kbit/s); el MCP2515 de la Raspberry usaba 87,5 %. En un bus corto da igual.
- **Batería:**
  - Mide después de D1 y F1: se suma `CONFIG_RADAR_BATERIA_CAIDA_DIODO_MV` (400 mV).
  - Para calibrar con un polímetro: AJUSTE = 1000 × (real − caída) / (leída − caída), en `CONFIG_RADAR_BATERIA_AJUSTE_PERMIL`. `/estado` da también los mV del pin.
  - Por debajo de 3 V no se manda el campo: es que no hay batería y va por USB.
- **Seguridad del motor:**
  - El gancho del bootloader pone EN a 1 unos ms después del reset; `main.c` lo repite antes de nada.
  - Sigue habiendo unos ms al aire durante el bootloader de la ROM: en la v2 de la placa, pull-up de 4,7 k (ver `placa/DISENO.md`).

## Primera prueba con el radar

Cuando llegue la placa:
1. Sin radar ni batería, solo con el USB:
   - flashear y mirar el monitor: el wifi «radar», la pantalla con «sin señal del radar» y la batería sin medir;
   - comprobar con el polímetro GPIO15 a 3,3 V (driver desactivado).
2. Con la batería y sin el radar:
   - la batería en la pantalla, que se calibra con el polímetro (ver «Detalles»);
   - en el monitor y en `/estado`, el bus privado con nadie que confirme. Debería quedar en «pasivo», con 128 errores de transmisión, sin bus off y con «sin sitio» subiendo. Si sale bus off, es que el RX no ve el eco del transceptor: revisar U2 y sus 5 V.
3. Con el radar (puentes JP1 y JP3 cerrados, terminaciones como en `placa/DISENO.md`):
   - en el monitor, unos 20 ciclos/s y pistas;
   - en la pantalla, «radar: OK»;
   - en `/estado`, sin tramas perdidas;
   - en `/dtc`, sin U010487 activo.
4. Prueba larga, como con la Raspberry: estado, pistas y `/dtc` cada cierto tiempo.

## Pendiente

- **Probarlo con el radar** (ver arriba).
- **El giro:** control del TMC2209 (STEP/DIR y UART de un hilo, que devuelve el eco de lo que se manda) y del servo, cuando se decida el hardware.
- **LED RGB del DevKit (GPIO8)** como indicador de estado sin móvil (radar vivo, sin señal, bus en error).
- **Aviso de códigos de avería en la pantalla** (`/dtc` ya existe; «Próximos pasos» 2 del LEEME de la Raspberry).
