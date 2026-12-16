# Radar Toyota TSS2 (Denso 88210-33120) en banco

Scripts para la Raspberry Pi con el Waveshare 2-CH CAN HAT.

| Fichero | Qué hace |
|---|---|
| `instalar.sh` | Instala los paquetes, configura el HAT y deja can0 y can1 levantándose solos a 500 kbit/s en cada arranque (`./instalar.sh`, o `./instalar.sh plus` si tu placa es la «2-CH CAN HAT+»; la tuya es la normal) |
| `arrancar_can.sh` | Vuelve a levantar can0 y can1 a mano, por ejemplo a otra velocidad (necesita sudo) |
| `escuchar.py` | Solo escucha: guarda todas las tramas y muestra identificadores, estado del radar y pistas |
| `diagnostico.py` | Diagnóstico UDS de solo lectura: versiones, VIN guardado y códigos de avería |
| `pantalla.py` + `pantalla.html` | **Lo principal: emula la cámara y muestra el radar en el navegador** en `http://radar.local:8080` (vista de sector, pistas, tabla y velocidad emulada) |
| `instalar_servicio.sh` | Hace que la pantalla arranque sola al encender (servicio `radar-pantalla`) |
| `configurar_wifi_movil.sh` | Añade el hotspot del móvil como red wifi prioritaria (ver «Wifi») |
| `instalar_hotspot.sh` + `radar-wifi` | Hotspot propio: **descartado**, no funciona en la Pi 3B (ver «Wifi») |
| `camara.py` | Emulador de la cámara delantera en can1 (sin pantalla): `python3 camara.py --velocidad 0` |
| `probar_camara.py` | Prueba el emulador a varias velocidades y mira estado, pistas, velocidad leída y DTC |
| `vivo.sh` | Método anterior: reproduce la grabación de la cámara (`camara_corolla_uk.log`) y abre `escuchar.py` |
| `camara_corolla_uk.log` | 60 s de mensajes de la cámara de un Corolla británico (formato `canplayer`, para can1) |
| `reproducir_y_vigilar2.py` | Reproduce un fichero de cámara y vigila estado, pistas, Data List y códigos de avería |
| `pistas_por_segundo.py` | Resume segundo a segundo las pistas de un registro de `escuchar.py` |
| `despertar.py` | Primeros experimentos (velocidad y plantilla TSS-P). No despiertan este radar: ver «Despertar el radar» |
| `esquema_electrico.svg` | Dibujo del esquema eléctrico (la referencia es la sección «Esquema eléctrico») |
| `radar_tss2_extra.dbc` | Provisional: mensajes del radar que no están en opendbc (pistas C, radio de curva, contador, calibración) |
| `herramientas_pc/` | Para el PC: leer grabaciones de openpilot, buscar coches en commaCarSegments y analizar mensajes (ver más abajo) |

Todo lo que se graba queda en la carpeta `registros/`.

## Pantalla de radar

```
python3 pantalla.py               # y abre http://radar.local:8080 (o la IP de la Raspberry) en el PC o el móvil
python3 pantalla.py --velocidad 0 --puerto 8080
```

Emula la cámara (radar quieto, 0 km/h) y enseña lo que ve el radar en una vista de sector: el radar abajo mirando hacia arriba, anillos de distancia, ángulos cada 15° (I = izquierda, D = derecha), un barrido decorativo y cada pista con su estela. A la derecha (o debajo, en el móvil) están el alcance (5–80 m), la apertura dibujada (±30/45/60°), los botones de etiquetas, estelas y barrido, el selector «Fuera de su carril», la velocidad que se le dice al radar, la tabla de pistas (distancia real, ángulo, delante, lateral, «v. rel.», «v. real» y puntuación) y una leyenda. Se para con Ctrl+C.

- **Válidas y no válidas.** El radar informa de todo lo que ve en unos ±45°, pero solo marca como válido lo que está en su carril (±1,5 m del eje). Punto relleno = válida; círculo hueco (○ en la tabla) = no válida, aunque sea una persona o un coche. «Fuera de su carril» elige qué no válidas enseñar: ninguna, las que se mueven a más de 1,5, 0,8 o 0,3 m/s, o todas (las quietas incluyen matorrales y rebotes).
- **Velocidad real.** El radar solo mide la velocidad radial (Doppler, «v. rel.»): quien cruza de lado justo delante da v ≈ 0. La página calcula la real («v. real») por cómo se desplaza cada pista: regresión lineal de su posición en los últimos 3 s, aceptada solo si es un movimiento uniforme claro (tarda 1–2 s en salir). El filtro de no válidas usa la mayor de las dos.
- **Probar cambios sin la Raspberry:** `python herramientas_pc/reproducir_sse.py pantalla.html GRABACION.sse.gz [--puerto 8099] [--desde HH:MM:SS] [--hasta HH:MM:SS]` sirve la página y reproduce una grabación de `/datos` a su ritmo, en http://localhost:8099. Para ver a alguien cruzando de lado (sale violeta): `registros/campo_20261106/campo_20261106_cruce_todas.sse.gz --desde 10:47:56 --hasta 10:48:14`, que tiene todas las pistas, válidas o no, sacadas del candump.
- **Colores:** verde = quieto, ámbar = se acerca, cian = se aleja, **violeta = cruza** (se mueve, pero no hacia ni desde el radar). Las que se mueven llevan una **rayita** hacia donde van.
- **Batería:** con la placa del ESP32 ([`../firmware_esp32/`](../firmware_esp32/LEEME.md)) sale un chip con la tensión de la batería, en rojo por debajo de 11,5 V. Con la Raspberry no sale, porque no la mide (el campo `bateria` del JSON es opcional).

### Arranque automático

`./instalar_servicio.sh` la deja como servicio de usuario de systemd (`radar-pantalla`): arranca sola al encender, espera a que can1 esté levantado y se reinicia si falla. Para que arranque sin iniciar sesión hace falta, una sola vez, `sudo loginctl enable-linger alvaro`.

```
systemctl --user status radar-pantalla      # ¿está en marcha?
systemctl --user stop radar-pantalla        # pararla (sin sudo)
systemctl --user start radar-pantalla       # volver a arrancarla
systemctl --user disable radar-pantalla     # que no arranque al encender
journalctl --user -u radar-pantalla -f      # ver sus mensajes
./instalar_servicio.sh quitar               # quitar el servicio
```

**Mientras el servicio está en marcha, la cámara ya se está emulando.** `escuchar.py` y `diagnostico.py` se pueden usar a la vez, pero antes de `camara.py`, `probar_camara.py`, `vivo.sh` o `despertar.py` hay que pararlo (`systemctl --user stop radar-pantalla`): si no, habría dos cámaras hablando a la vez.

- `/datos` da los mismos datos en JSON (Server-Sent Events, 20 Hz), por si otro programa los quiere usar.
- `/velocidad?v=5` cambia la velocidad emulada.
- La distancia real es √(delante² + lateral²) y el ángulo, atan(lateral / delante).

## Wifi: hotspot del móvil

La Raspberry conoce dos redes wifi y elige por prioridad **cada vez que se conecta** (al arrancar o si pierde la red):

| Conexión | Red (SSID) | Prioridad |
|---|---|---|
| `movil` | el hotspot del móvil (2,4 GHz, WPA2) | **10: primero** |
| la red de casa | wifi de casa | 0 |

- Fuera de casa: enciende el hotspot del móvil y después la Raspberry; se conecta sola. La pantalla está en **http://radar.local:8080** o en la IP que le dé el móvil: la ves en la lista de dispositivos conectados al hotspot.
- Si la Raspberry ya está en el wifi de casa y enciendes después el hotspot, **no cambia sola**: la prioridad solo cuenta al conectarse. Reiníciala o desconecta el wifi de casa.
- Con el hotspot del móvil, la Raspberry usa los datos del móvil para lo que necesite (hora, etc.).
- Por cable (eth0) sigue accesible siempre que esté enchufada.
- Se configuró con `sudo ./configurar_wifi_movil.sh` (pide nombre y contraseña y prueba la conexión; hazlo con el cable puesto). Para borrarla: `sudo ./configurar_wifi_movil.sh quitar`.
- Si la red de casa es en malla, algún nodo puede fallar al negociar la clave: si tarda en conectar, NetworkManager lo reintenta solo.
- `sudo ./configurar_wifi_movil.sh ajustar` (ya incluido al crear la conexión): la conexión `movil` reintenta sin límite (por defecto NetworkManager se rinde 5 minutos tras 4 fallos) y el registro del sistema se guarda en la tarjeta (Raspberry Pi OS lo tiene solo en RAM y se pierde al apagar). Tras una prueba fallida en el campo: `journalctl -b -1 -u NetworkManager` enseña qué pasó en el arranque anterior.

**Si fuera de casa no se conecta al hotspot del móvil** (2026-11-05: falló fuera y en casa sí conectó; sin registro de ese arranque):
1. **Banda del hotspot fijada en 2,4 GHz** en el móvil, no en «automático» ni 5 GHz: la Pi 3B solo ve 2,4 GHz. En casa el móvil emitía en el canal 5 de 2,4 GHz, pero fuera puede elegir otra banda.
2. **Alimentación**: con la batería portátil hubo dos bajadas de tensión justo al arrancar el wifi y al conectar (`vcgencmd get_throttled` = 0x50000; `journalctl -k | grep -i voltage`). Usa un cable USB corto y grueso y una salida de al menos 2,4 A.
3. Orden: hotspot encendido primero, luego la Raspberry, y esperar 1–2 minutos. Desactiva en el móvil el apagado automático del hotspot cuando no hay nadie conectado.

### Hotspot propio de la Raspberry (descartado)

**No funciona en esta Raspberry y está desinstalado.** Se probó (2026-11-03) con `instalar_hotspot.sh` y `radar-wifi`, que crean con NetworkManager una red «RADAR» de reserva:
- El chip wifi/bluetooth de la Pi 3B (CYW43438, driver `brcmfmac`, firmware 7.45.98, kernel 6.18) monta el punto de acceso con errores (`brcmf_vif_set_mgmt_ie: vndr ie set error -52`) y **ningún móvil llega a asociarse**: ni conexión ni intento de clave en el registro.
- Al forzarlo dos veces el chip se quedó colgado y **dejó sin wifi y sin bluetooth** a la Raspberry hasta reiniciarla (comparten chip).
- Al arrancar, el wifi de casa tarda ~56 s en conectar: un hotspot «de reserva» con 45 s de espera se habría activado aunque hubiera wifi.

Se quitó con `sudo ./instalar_hotspot.sh quitar` (servicio, `radar-wifi` y conexión). Los scripts se quedan en la carpeta solo como referencia. Alternativas para no depender de un wifi externo:
- **El hotspot del móvil** como segunda red conocida de la Raspberry: en el campo se activa el del móvil y se abre http://radar.local:8080.
- **Un adaptador wifi USB** con buen modo punto de acceso (MediaTek, driver mt76): red propia por USB y wifi de casa por el chip interno a la vez.
- Más adelante, una **unidad de campo con ESP32** (CAN integrado y punto de acceso fiable) que solo necesita el bus privado.

## Despertar el radar

```
python3 camara.py                 # emula la cámara a 0 km/h (lo usa pantalla.py)
./vivo.sh                         # método anterior: reproduce la grabación
```

El radar **no mide nada si no oye a la cámara delantera** por el bus privado (can1): se queda en «sin puntos» con el código U010487 activo. Ni la velocidad (por cualquiera de los dos buses) ni la plantilla TSS-P lo despiertan.

Lo que funciona es mandarle por can1 los mensajes de una cámara real. Los 15 identificadores de la cámara son:

| ID | Frecuencia | Notas |
|---|---|---|
| 0x128 | 31 Hz | Variable; checksum Toyota en el último byte |
| 0x130 | 1 Hz | Casi siempre ceros + checksum |
| 0x160, 0x161 | 15,6 Hz | Variables; checksum Toyota |
| 0x240–0x247 | 20 Hz | Fijos salvo un contador en los 3 bits altos del byte 0 |
| 0x248 | 20 Hz | Contador y bits de estado |
| 0x440, 0x441 | 2 Hz | Fijos: `FF 01 63 3D 00 00 00 EC` y `7F FF 7F FF 00 00 00 49` |

**La cámara tiene que ser del mismo mercado que el radar.** Con la de un Corolla Altis (Asia) el radar arranca un segundo y se bloquea con U030557 activo (información del vehículo distinta) y el indicador 1015 encendido. Con la de un Corolla británico (VIN SB1…, radar con el mismo firmware 8821F3301200) funciona: estado OK, pistas válidas y sin U030557. Ese U030557 de la prueba con el Altis queda como histórico (0x20); el radar no cambió nada de lo que tiene guardado.

### Cómo genera `camara.py` los mensajes

Las plantillas son tramas reales de la cámara británica, con el coche yendo recto y sin acelerar (comprobado byte a byte). Lo que se sabe de cada mensaje, por correlación con el bus del coche de las grabaciones:
- **0x161**: bytes 1–2 = **velocidad del coche (valor / 256 − 30 km/h)**, el mismo formato que el DID 1018 del radar (r = 1,000); byte 3 sigue al volante (r = 0,99; 0 = recto); bytes 4–5 `00 08`.
- **0x128**: bits 0–8 aceleración longitudinal (~0,033 m/s² por unidad, r = 0,95); bits 11–26 aceleración lateral (r = 0,95).
- **0x160**: no sigue a nada del coche; se manda fijo (`00 00 08 84 01 31 9C`).
- **0x240–0x247**: contador 1–7 en los 3 bits altos del byte 0, resto fijo, sin checksum. **0x248**: igual, con `0x0C` en los bits bajos del byte 0.
- **0x128, 0x130, 0x160, 0x161, 0x440, 0x441**: checksum Toyota en el último byte.

Resultado (`probar_camara.py`): a 0, 1, 5, 10 y 30 km/h el radar lee exactamente esa velocidad, está en «OK» y da pistas, sin U010487 ni U030557 activos. **A 0 km/h da más pistas** (admite los objetos quietos); con velocidad filtra parte de lo que está quieto. Como el radar está quieto de verdad, el valor por defecto es 0 km/h.

La reproducción de la grabación (`vivo.sh`) tiene dos pegas que el emulador no tiene: el radar cree que va a unos 117 km/h (autovía), y cada 60 s la grabación vuelve a empezar y los contadores dan un salto.

Datos del radar por UDS (can0, petición 0x750 / respuesta 0x758, subdirección 0x0F), Data List en los DID 1001–1018:
- 1016: tensión de alimentación (valor × 0,1 V).
- 1017: probablemente temperatura.
- 1018: velocidad que recibe (valor / 256 − 30 km/h).
- 1013: error de comunicación con la cámara (bit alto del segundo byte); 1015: se enciende con una cámara de otro mercado.
- 0100, 0200, 1000 y 1100 son mapas de bits de los DID disponibles.

### Mensajes del radar que no están en el DBC de opendbc

Analizados con 45 minutos de conducción de los 11 Corolla europeos de commaCarSegments (53 964 ciclos del radar, cada uno con la velocidad, guiñada, aceleraciones, volante, marcha, freno y orden de la cámara de ese instante), un fragmento de cada uno de los 254 Corolla TSS2 del conjunto, y el registro del banco. En todos los mensajes del radar el byte 0 es un contador de ciclo común y el último byte es el checksum Toyota. Lo descifrado está en **`radar_tss2_extra.dbc`** (provisional; comentarios dentro).

| Mensaje | Qué es | Seguridad |
|---|---|---|
| **0x1B4–0x1BB** (TRACK_C_0–7) | Tercer mensaje de las pistas 0–7: su contador coincide siempre (1200/1200) con el de 0x180–0x187 | Seguro |
| ↳ LONG_DIST_C (bits 9–23, 0,01 m) | Distancia hacia delante, casi igual a la de la pista A (mediana 3 cm de diferencia; igual en el 67 % a ±5 cm) | Seguro |
| ↳ LAT_DIST_C (bits 43–55, con signo, 0,01 m) | Lateral como el de la pista A (r = 0,994, positivo = derecha) pero ±0,4–0,8 m distinto y de media 0,23 m más cerca del eje. No es error de ángulo (no crece con la distancia) ni coordenadas de trayectoria (r = 0,13 con la curvatura): parece **otro punto del mismo objeto** (¿el borde más cercano?) | Probable |
| ↳ ANGLE_C (byte 3, con signo) | Ángulo del objeto, ~0,55–0,66° por unidad (r = 0,86–0,91) | Probable |
| ↳ FLAGS_C (byte 4) y bits 7–6 del byte 5 | Indicadores: los bits 0–2 y 3–5 se comportan como dos campos de 3 bits; mucho más activos con el coche parado (byte 4 ≠ 0 en el 67 % de las muestras frente al 13–42 % en marcha, según el tipo de objeto). En campo, 0/0/0 con personas y bits 6–7 = 1 o 2 en la verja: ¿objetos quietos que reflejan mucho? | Sin descifrar |
| **0x1A0** (RADAR_INFO) | Bytes 3–4: **contador de ciclos de 13 bits** (sube exactamente 1 cada 50 ms: 53 918 de 53 964). Bytes 1–2: **probable radio de curva de la carretera estimado por el radar** (m, signo contrario a la guiñada, r = 0,57 en curvatura; `7FFF` = sin estimación el 82 % del tiempo; ±12 700 = recta). Byte 5: estado 0/1/2 | Contador seguro; radio probable |
| **0x1A1** (RADAR_CALIB) | Fijo dentro de un trayecto, distinto en cada coche, cambia poco entre trayectos y no sigue a la guiñada ni al volante. El byte 1 (con signo) va de −29 a +8 según el coche, centrado cerca de 0. **Probable autocalibración del eje** (la Data List tiene «On-Line Calibration Angle»); el byte 3 parece dos medios bytes (1/F y 0/1/F) y el byte 6 un valor pequeño con signo. En campo, el byte 2 cambió al girar el radar (20 → 14–27) y saltó a 72 al inclinarlo 3–5° hacia arriba | Probable |
| **0x1A2** | Tres pares de bytes (A, B), iguales los tres en el 35 % de los ciclos. `00 FE` ×3 = sin dato (sobre todo parado). A es un número pequeño con signo de 7 bits; B baja con la velocidad (r = −0,43). No sigue a la guiñada ni al volante | Sin descifrar |
| **0x1A3** | Normalmente `01 FC 00 01 FC 00`. Se activa en el 8,5 % de los ciclos, **solo entre 10 y 60 km/h** (en 133 de 254 coches; esos trayectos tienen 58 km/h de máxima media frente a 92 en los que no se activa). Dos mitades independientes de 3 bytes. **No corresponde a ninguna pista cercana** (r ≤ 0,33): ¿peatones o ciclistas (el sistema solo los detecta hasta 80 km/h)? | Sin descifrar |
| **0x3D0–0x3D3** | Casi siempre `80` en los 6 bytes; activos el 13–34 % del tiempo con valores agrupados por mensaje (3D0: D5–EC; 3D1: D5–DC, más en autovía; 3D2: 10–21, más a baja velocidad; 3D3: 27–31). No siguen a la guiñada ni al volante. En campo **solo se activaron al girar el radar unos grados**: 3D0–3D1 hacia un lado, 3D2–3D3 hacia el otro. ¿Aviso de que el eje se ha movido? | Sin descifrar |
| **0x450** | `7F 00 00 7F 40 00 00 9A` en el banco y en los 254 coches, con los 6 firmwares de radar distintos: **constante, no lleva información** | Seguro |

Lo que queda sin descifrar (FLAGS_C, 0x1A2, 0x1A3, 0x3D0–0x3D3) no se puede sacar de las grabaciones porque no hay nada con qué compararlo. Para la prueba en espacio abierto:
- Un **poste fino** y un **objeto ancho** (una mesa, una chapa grande) a posiciones medidas: dirá si LAT_DIST_C es el borde del objeto.
- **Una persona andando y otra quieta** frente a un objeto metálico: por si 0x1A3 o FLAGS_C distinguen personas.
- **Tapar el radar** con la mano, un trapo o una chapa: por si 0x3D0–0x3D3 es detección de bloqueo.

Primera prueba de campo (2026-11-06, ver «Pruebas de campo»):
- **0x1A2, 0x1A3 y 0x3D0–0x3D3 se quedaron en reposo toda la sesión**, con una persona andando, otra quieta y el radar tapado con la mano 15 s.
- **FLAGS_C:** los bits 6–7 del byte 4 valieron 1 o 2 en la persona quieta y 0 en los fantasmas y en un objeto lejano. Hipótesis de entonces: ¿tipo de objeto («persona»)?

**Corrección (sesión del trípode, el mismo día a mediodía):** la hipótesis «bits 6–7 de FLAGS_C = persona» **no se sostiene**. Emparejando cada pista C con el objeto por distancia **y** ángulo (`registros/campo_20261106/flags_c.py`): persona andando o quieta → FLAGS_C 0/0/0 en el 95–100 % de las tramas; la verja de 73 m → bits 6–7 = 1 o 2 en el 65 %; el coche no tuvo ninguna pista C emparejada. Por la mañana se emparejó solo por distancia y seguramente se cogió otro eco. FLAGS_C sigue sin descifrar; parece más relacionado con objetos quietos que reflejan mucho. En esa sesión, en cambio, **0x3D0–0x3D3 se activaron al girar el radar** y el byte 2 de 0x1A1 cambió al girarlo e inclinarlo (ver la tabla).

### De dónde salen los mensajes de la cámara

De [commaCarSegments](https://huggingface.co/datasets/commaai/commaCarSegments), grabaciones públicas de coches con openpilot: su bus 1 es el bus privado radar–cámara. El fichero sale del dispositivo `7277bddf4748e615`, ruta `000004fd--65a81ee983`, fragmento 9 (VIN SB1Z93BE…, cámara 8646F1201100 / 8646G26011A0). En `herramientas_pc/`:
- `escanear_vins.py`: baja un fragmento por coche y anota VIN y firmwares (`vins_corolla.tsv` es el resultado para los Corolla TSS2).
- `analizar_rlog.py`: saca el bus 1 de una grabación a CSV y separa lo que manda el radar de lo que manda la cámara.

Necesitan `pycapnp` y `zstandard`, y el esquema de openpilot (`log.capnp`, `custom.capnp`, `deprecated.capnp` e `include/c++.capnp` de `openpilot/cereal`, más `car.capnp` de `opendbc/car`).

## Esquema eléctrico

![Esquema eléctrico del montaje de banco](esquema_electrico.svg)

Dibujo: [`esquema_electrico.svg`](esquema_electrico.svg). Esta sección es la referencia: si algo no cuadra con el dibujo, manda esta.

### Componentes

| Componente | Detalle |
|---|---|
| Radar | Denso 88210-33120 (Toyota Corolla E21 2019 híbrido, TSS2, firmware 8821F3301200). Conector A1 de 8 vías; el del mazo es la ref. 90980-12520 (Sumitomo serie TS 025 sellada, terminales hembra de 0,64 mm; se venden aparte: terminal Sumitomo 8100-3455 para cable de 0,3–0,5 mm², junta de cable 7165-1312 para 0,35–0,5 mm²; el del radar es el 90980-12519 con terminales macho 8100-3617) |
| Raspberry Pi | 3B, alimentada por **su propio cargador USB de 5 V** |
| HAT CAN | Waveshare 2-CH CAN HAT (el normal, sin «+»): 2 × MCP2515 a 16 MHz por SPI0, transceptores **aislados** con borne G propio en cada canal, jumper 120R por canal |
| Fuente | De banco, 12 V, **solo para el radar**, con **fusible de 1 A** en el positivo (el radar funciona entre 10 y 16 V) |
| Resistencia | 120 Ω, 1/4 W: terminación del bus del coche |

### Numeración del conector del radar

**Numeración del proyecto**: conector del radar mirado de frente, con la pestaña de enganche arriba. Entre paréntesis, la oficial del manual (lado del sensor), que es la misma leída en espejo:

![Pinout del conector del radar, con las dos numeraciones, señales, códigos Toyota y colores del mazo](../docs/radar_connector_pinout.svg)

```
Proyecto:        1  2  3  4        Oficial:   4  3  2  1
                 5  6  7  8                   8  7  6  5
```

### Lista de cables

| Cable | Desde (radar) | Señal | Hasta | Color en el mazo del coche |
|---|---|---|---|---|
| 1 | pin 5 (8) | IGB, +12 V | + de la fuente, **a través del fusible de 1 A** | R (rojo) |
| 2 | pin 4 (1) | SGND, masa | − de la fuente | W-B (blanco-negro) |
| 3 | pin 4 (1) | masa | **G de CAN0** | |
| 4 | pin 4 (1) | masa | **G de CAN1** | |
| 5 | pin 2 (3) | CA2H, bus del coche H | CAN0 H | W (blanco) |
| 6 | pin 3 (2) | CA2L, bus del coche L | CAN0 L | B (negro) |
| 7 | pin 8 (5) | CA1P, bus privado H | CAN1 H | LG (verde claro) |
| 8 | pin 7 (6) | CA1N, bus privado L | CAN1 L | V (violeta) |
| R | entre los cables 5 y 6 | 120 Ω de terminación | **en paralelo** (de H a L), nunca en serie | |

- **Sin conectar**: pin 1 (4), unido a masa por dentro del radar (da 0 Ω con el 4), y pin 6 (7), sin uso.
- **Masa común**: el pin 4 une el − de la fuente con los G de los dos canales. Sin esa masa los canales aislados del HAT no se entienden con el radar.
- Los colores son los del mazo original (esquema EWD de Toyota): sirven si usas un trozo de mazo del coche.
- La Raspberry no recibe los 12 V: va con su cargador USB.
- Si un canal no recibe nada o da errores, prueba a intercambiar su H y su L.

### Raspberry ↔ HAT

| Canal del HAT | Chip | SPI | Interrupción | Interfaz | Velocidad | Bus del radar |
|---|---|---|---|---|---|---|
| CAN0 | MCP2515, 16 MHz | spi0.0 (CE0) | GPIO 23 | can0 | 500 kbit/s | CAN 2: bus del coche (pines 2–3) |
| CAN1 | MCP2515, 16 MHz | spi0.1 (CE1) | GPIO 25 | can1 | 500 kbit/s | CAN 1: bus privado con la cámara (pines 8–7) |

Configurado por `instalar.sh` en `/boot/firmware/config.txt` (`dtparam=spi=on`, `dtoverlay=mcp2515-can0,oscillator=16000000,interrupt=23` y `mcp2515-can1,…,interrupt=25`), y la regla de udev `/etc/udev/rules.d/80-radar-can.rules` levanta los dos canales a 500 kbit/s al arrancar. Comprobado que can0 corresponde a spi0.0 y can1 a spi0.1, y que el radar emite sus pistas por can1 y responde al diagnóstico por can0.

### Terminaciones

Cada bus necesita 120 Ω en cada extremo: entre H y L tienen que salir unos **60 Ω** con todo montado y apagado.

| Bus | Extremo de la Raspberry | Extremo del radar | Total |
|---|---|---|---|
| Del coche (can0) | jumper 120R del HAT | **resistencia externa de 120 Ω** (el radar no termina este bus: 27,7 kΩ medidos entre 2 y 3) | 60 Ω |
| Privado (can1) | jumper 120R del HAT | 120 Ω **internos** del radar (medidos entre 7 y 8) | 60 Ω |

Si sale 120 Ω falta una terminación; si salen unos 40 Ω, sobra una.

### Qué viaja por cada bus

- **can0 (bus del coche)**: el radar manda 0x4FF (~1 Hz). Diagnóstico UDS: la Raspberry pide por 0x750 y el radar responde por 0x758, con subdirección 0x0F.
- **can1 (bus privado)**: la Raspberry emula la cámara (0x128, 0x130, 0x160, 0x161, 0x240–0x248, 0x440, 0x441); el radar manda 0x123 (estado), 0x180–0x19F (pistas A y B), 0x1A0–0x1A3, 0x1B4–0x1BB (pistas C), 0x3D0–0x3D3 y 0x450.

### Medidas de referencia (radar suelto)

| Medida | Valor | Significado |
|---|---|---|
| Entre los pines 2 y 3 | 27,7 kΩ | el radar no termina el bus del coche |
| Entre los pines 7 y 8 | 120 Ω | el radar sí termina el bus privado |
| Entre los pines 1 y 4 | 0 Ω | el 1 es masa interna |
| Tensión pin 8 / pin 7 respecto a masa, alimentado | 3,2 V / 1,8 V | bus privado con actividad (H por encima de L) |
| Tensión pin 2 / pin 3 respecto a masa, alimentado | 2,5–3 V / 2–2,5 V | bus del coche con actividad |
| Prueba del HAT (CAN0 unido a CAN1) | 0 pérdidas hasta ~3000 tramas/s | HAT y Raspberry bien |

### Confirmado en el montaje

- Jumpers 120R del HAT: **activados** en los dos canales (comprobado el 2026-11-03).
- Fusible: **1 A** en el positivo de la fuente.
- Recomendable de todos modos medir una vez, con todo montado y apagado, unos 60 Ω entre H y L de cada canal: confirma también la resistencia externa del bus del coche.

## Primer día, en este orden

1. `./instalar.sh` y `sudo reboot`. Comprueba con `dmesg | grep -i mcp` que salen los dos «successfully initialized» y con `ip -br link | grep can` que can0 y can1 están UP.
2. **Prueba del HAT sin radar.** Une CAN0 H con CAN1 H, L con L y G con G. Luego:
   `candump can1 &` y `cansend can0 123#DEADBEEF`. Debe aparecer la trama.
3. **Prueba de corriente del radar sin HAT:** 12 V con fusible, mide el consumo y la tensión de los pines 2, 3, 7 y 8 respecto a masa.
4. Con todo apagado, conecta el radar al HAT según la tabla y enciende la fuente. No hace falta levantar los canales: ya lo están desde el arranque.
5. `python3 escuchar.py --segundos 60`
6. `python3 diagnostico.py` (y si no responde: `python3 diagnostico.py --canal can1`)
7. `python3 pantalla.py`, abre http://radar.local:8080 y pasa por delante del radar: deben aparecer pistas con tu distancia y posición.

## Pruebas de campo

Cada sesión, con sus registros, scripts y el detalle, en `registros/campo_FECHA/` (`RESULTADOS.md`). En la Raspberry se graba con:

```bash
cd ~/radar_toyota/registros
setsid nohup candump -L can0 can1 > campo_$(date +%Y%m%d_%H%M%S).log < /dev/null &        # los dos buses
setsid nohup curl -sN http://localhost:8080/datos > campo_$(date +%Y%m%d_%H%M%S)_pistas.sse < /dev/null &   # pistas decodificadas
```

Ocupa unos 50 MB cada 15 minutos (12 MB comprimido). Para pararlo: `pkill -INT candump; pkill -INT -f "curl -sN"`.

**2026-11-06, campo abierto, radar casi en el suelo, 0 km/h** (`registros/campo_20261106/`):

| Prueba | Resultado |
|---|---|
| Sin nadie delante | Fantasmas quietos a 5–17 m cerca del eje (rebotes del suelo, probablemente). A 73 m, la verja del final de la explanada (71 m en el mapa); a 109 m, árboles más allá |
| Persona alejándose | Seguida sin cortes hasta **68,5 m**, el final de la explanada: alcance de al menos eso. A la vuelta reaparece a 54,5 m. Distancia y velocidad (1,5 m/s) coherentes |
| Persona cruzando de lado | En la pantalla, casi invisible: 3 s a 11 m y 2 s a 27 m. **Corregido** con el candump: el radar la siguió todo el cruce (±40°), pero como no válida |
| Persona quieta | Seguida 34 s sin cortes, puntuación 100 (a 14,1 m; «10 m» a ojo) |
| Tapado con la mano 15 s | Desaparecen todas las pistas al instante; estado «OK», ningún aviso |

**2026-11-06 a mediodía (11:54–12:45), el mismo sitio con el radar en trípode** (`registros/campo_20261106_tripode/`, detalle en [`RESULTADOS.md`](registros/campo_20261106_tripode/RESULTADOS.md)):

| Prueba | Resultado |
|---|---|
| Fantasmas | Tres quietos a 7,2, 9,6 y 12,6 m. Al girar el radar se mueven como objetos del suelo; **inclinándolo 3–5° hacia arriba desaparecen** y la verja se sigue viendo: rebotes del suelo |
| Persona alejándose | Seguida de 1,5 a 71 m (la verja); puntuación 100 hasta ~38 m |
| Persona andando por los lados | Seguida en paralelo al eje a 3,5–16,5 m de él, desde unos **±45°** hasta más de 40 m, pero **siempre como no válida** (fuera de su carril de ±1,5 m) |
| Coche dando la vuelta | Seguido de 16 a 60 m y de −32° a +40°, a ~18 km/h, también como no válido |
| Persona quieta a un lado | No válida a 0, 5, 10 y 30 km/h emulados; a 30 km/h desaparecen casi todos los demás ecos quietos |
| Tapado con la mano unos segundos | Igual que por la mañana: sin pistas y sin aviso. El tapado largo de 2 minutos no se llegó a hacer |
| FLAGS_C | La hipótesis de la mañana no se sostiene (ver «Mensajes del radar que no están en el DBC de opendbc») |

**Próxima sesión:**
- **Velocidad real:** alguien cruzando de lado a varias distancias, para confirmar la de la pantalla (debe salir violeta).
- **Tapado largo** (pendiente, no se hizo): 2 minutos con la mano, un trapo y una chapa.
- **¿Da la RCS (tamaño radar)?** Ningún campo conocido es la RCS. En el mismo sitio (~20 m), 30 s cada uno: un reflector de esquina (tres chapas formando la esquina de un cubo), una persona quieta y algo pequeño (una lata). Ver si FLAGS_C (bits 6–7), la puntuación u otro campo sube y baja en ese orden.
- **Distancia** con marcas medidas con un metro.
- **Giros medidos** (2°, 5° y 10° a cada lado) para 0x3D0–0x3D3 y 0x1A1.

**Demo de las pruebas:** `demo/demo_radar.html` es la pantalla del radar reproduciendo los 8 momentos clave de las dos sesiones (fantasmas del suelo, inclinarlo, alcance, cruce de lado, andar por los lados, el coche, persona quieta a un lado, tapado), con explicación y controles. Se abre sola en cualquier navegador, sin Raspberry. Se rehace con `python herramientas_pc/hacer_demo.py` (toma `pantalla.html` tal cual, así que recoge sus cambios); las escenas están en la lista `ESCENAS` del script. Los tramos con todas las pistas (válidas y no válidas) salen del candump con `herramientas_pc/candump_a_sse.py`.

## Próximos pasos

1. **Caracterizar el radar en espacio abierto** (dos sesiones el 2026-11-06: alcance con persona ~68–71 m; **apertura ~±45° para lo que se mueve**, pero solo da por válido lo que está en su carril de ±1,5 m, y lo quieto fuera de él sale mezclado con matorrales y rebotes; los **fantasmas cercanos son el suelo y se quitan inclinando el radar 3–5° hacia arriba**; falta precisión con distancias medidas, separación y confirmar la velocidad real con alguien cruzando): alcance máximo (persona alejándose y, mejor, un reflector de esquina: tres chapas a 90°), apertura real a izquierda y derecha (para ajustar el sector dibujado), precisión con objetos a distancias conocidas, separación mínima entre dos objetos, y confirmar que detecta personas en movimiento a 0 km/h. Con un script que registre la prueba y saque los números.
2. **Prueba larga**: unas horas encendido grabando estado y códigos de avería, para asegurar que el radar no rechaza la cámara emulada con el tiempo. Aviso en la pantalla si aparece algún código.
3. **Mejoras de la pantalla**: mapa de fondo (aprender lo que está siempre quieto y resaltar solo lo nuevo o lo que se mueve), filtros (puntuación mínima, solo móviles), grabar y reproducir sesiones. **Pendiente desde 2026-11-06**, a raíz de los fantasmas de la primera prueba de campo: botón «Aprender fondo» en `pantalla.html` y `pantalla.py --reproducir FICHERO.sse` para probarlo en el PC con la grabación de `registros/campo_20261106/`, sin el radar.
   - **Pitido al aparecer un punto nuevo** (pedido el 2026-11-06), al estilo del radar de los shooters (el del MW3 al salir un enemigo en el mapa o el sensor de latidos). Sería un «blip» corto sintetizado con Web Audio, un sonido propio y no el del juego. Necesita un botón «Sonido», porque el navegador no deja sonar nada hasta que se pulsa algo. Solo sonaría para pistas que de verdad son nuevas y pasan el filtro: ni fantasmas, ni fondo aprendido, ni la misma pista otra vez. Como mucho un pitido cada 1–2 s, y el tono podría cambiar con la distancia.
4. **El giro** (cuando se decida el hardware): motor paso a paso (NEMA17 + TMC2209) con interruptor de origen, o servo si basta un arco; anillo rozante para 12 V y CAN si gira 360° continuo (o la Raspberry encima, por wifi). Dos formas: girar a pasos y esperar (sencillo y fiable) o girar continuo diciéndole al radar por la cámara emulada que «el coche gira» (hay que descifrar ese campo).
5. **Mensajes desconocidos del radar**: descifrado lo que se puede sacar de las grabaciones (ver «Mensajes del radar que no están en el DBC de opendbc» y `radar_tss2_extra.dbc`). Quedan FLAGS_C, 0x1A2, 0x1A3 y 0x3D0–0x3D3. FLAGS_C **no** distingue personas (la hipótesis de la primera sesión quedó corregida en la del trípode); 0x3D0–0x3D3 solo se activaron al girar el radar, así que el siguiente paso son giros medidos.
6. **Firmware del ESP32** (2026-11-19, [`../firmware_esp32/`](../firmware_esp32/LEEME.md)): sustituye a esta Raspberry en la placa portadora. Emula la cámara igual que `camara.py`, da el mismo `/datos` que `pantalla.py` con esta misma `pantalla.html`, tiene wifi propio y opcionalmente el del móvil, mide la batería y lee los códigos de avería en `/dtc`. Probado en el PC contra las grabaciones de campo (mismas tramas y mismas pistas); falta probarlo con el radar cuando llegue la placa.

## Origen de los datos

- `radar_tss2.dbc`: `toyota_tss2_adas.dbc` de [opendbc](https://github.com/commaai/opendbc) (comma.ai, licencia MIT).
- `coche_toyota.dbc`: mensajes SPEED y WHEEL_SPEEDS de `_toyota_2017.dbc` de opendbc.
- Plantilla TSS-P de `despertar.py`: mensajes fijos de la DSU de openpilot, como los usa [SamSkjord/toyota-radar-driver](https://github.com/SamSkjord/toyota-radar-driver).
