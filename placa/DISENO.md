# Placa portadora del radar (v1) — diseño

Placa propia, fabricada en JLCPCB, donde se enchufan módulos ya hechos. Sustituye a la Raspberry + HAT + fuente de banco para llevar el radar fuera de casa. La Raspberry se queda para desarrollar y diagnosticar.

Estado: **lista para revisar y pedir** (trazada, DRC sin errores, ficheros de JLCPCB en `fabricacion/`). El firmware está en `../firmware_esp32/`; si se pide la variante mixta, falta medir un portafusibles real.

## Requisitos (decididos el 2026-11-03)

| Requisito | Decisión |
|---|---|
| Tipo de placa | Portadora de módulos, 2 capas, componentes de agujero pasante (soldable a mano). JLCPCB solo fabrica la placa |
| Microcontrolador | **ESP32-C6-DevKitC-1** enchufado en tiras hembra: wifi propio en modo punto de acceso y **dos controladores CAN (TWAI)** |
| Buses CAN | **Los dos**: privado (radar ↔ cámara emulada, imprescindible) y del coche (diagnóstico UDS) |
| Transceptores CAN | 2 × TJA1051T/3 (SOIC-8, montados por JLCPCB; 5 V con lógica a 3,3 V). Se pensó en MCP2562 en DIP-8 con zócalo y se cambió al pasar al montaje mixto. Terminación de 120 Ω con puente en cada bus |
| Alimentación | Entrada 12 V (de momento, dos baterías de plomo de 6 V en serie; 10–16 V). Protección: fusible general, diodo contra inversión de polaridad, TVS |
| Radar | 12 V a través de fusible de 1 A; masa común |
| 5 V | Regulador conmutado SIP-3 (tipo 7805, 1 A) para el DevKit y los transceptores |
| Medida de batería | Divisor de tensión a una entrada analógica del ESP32 (aviso en la pantalla por debajo de 11,5 V) |
| Giro (puede quedar sin montar) | Zócalo StepStick para **TMC2209** (motor a 12 V), conector de motor, conector de interruptor de origen, y **conector de servo** |
| Conexiones externas | Bornas de tornillo de 5,08 mm: batería, radar (6 hilos), motor (4 hilos) |

## Diagrama de bloques

```
 Batería 12 V ──[fusible 3 A]──[diodo]──┬──[TVS]── masa
                                        ├──[fusible 1 A]──────────────► radar +12 V (tu pin 5)
                                        ├──► TMC2209 VMOT (motor)
                                        ├──[divisor]──► ESP32 ADC (tensión de batería)
                                        └──[regulador 5 V]──► 5 V ──┬──► ESP32-C6 DevKit (pin 5V)
                                                                     ├──► TJA1051 #1 y #2 (VCC)
                                                                     └──► servo (5 V)
 ESP32-C6 3V3 ──► VIO de los TJA1051 · VDD lógica del TMC2209 · interruptor de origen

 ESP32 TWAI0 ⇄ TJA1051 #1 ⇄ [120 Ω con puente] ⇄ bus privado del radar (pines 8 H / 7 L del conector visto de frente; 5 y 6 oficiales)
 ESP32 TWAI1 ⇄ TJA1051 #2 ⇄ [120 Ω con puente] ⇄ bus del coche del radar (pines 2 H / 3 L del conector visto de frente; 3 y 2 oficiales)
 masa común ────────────────────────────────────► radar masa (tu pin 4)
 ESP32 STEP/DIR/EN (+UART opcional) ──► TMC2209 ──► motor paso a paso
 ESP32 PWM ──► servo
```

## Terminaciones

- Bus privado: el radar lleva 120 Ω dentro; la placa pone los otros 120 Ω (puente cerrado).
- Bus del coche: el radar no termina; la placa pone 120 Ω (puente cerrado) y hace falta la otra resistencia externa de 120 Ω en el lado del radar, como ahora. Alternativa: dejar en la placa una segunda resistencia de 120 Ω con puente para ese bus (bus corto de banco).

## Consumo estimado

| Carga | Consumo |
|---|---|
| Radar | ~5 W (sin medir; pendiente) |
| ESP32-C6 + transceptores | ~1 W |
| Motor paso a paso | depende del motor (0,5–1 A a 12 V en marcha) |

## Asignación de pines del ESP32-C6-DevKitC-1

Fuente: guía de usuario y esquema v1.4 de Espressif. Se evitan GPIO8 (LED RGB y arranque), GPIO9 (botón BOOT), GPIO12/13 (USB) y GPIO16/17 (puerto serie del USB).

| Pin del DevKit | GPIO | Función en la placa |
|---|---|---|
| J1-1 | 3V3 | 3,3 V para VIO de los TJA1051, lógica del TMC2209, fin de carrera |
| J1-3…6 | GPIO4–7 | expansión (J11) |
| J1-7 | GPIO0 | servo (PWM) |
| J1-8 | GPIO1 | fin de carrera (pull-up 10 k + 100 nF) |
| J1-10 | GPIO10 | UART del TMC2209 (RX, directo a PDN_UART) |
| J1-11 | GPIO11 | UART del TMC2209 (TX, por 1 k a PDN_UART) |
| J1-12 | GPIO2 | expansión (J11) |
| J1-13 | GPIO3 (ADC1_CH3) | tensión de batería (divisor 100 k / 22 k + 100 nF: 16 V → 2,9 V) |
| J1-14 | 5V | alimentación del DevKit, por diodo Schottky 1N5819 (no se pelea con el USB) |
| J1-15, J3-1/12/15 | GND | masa |
| J3-4 | GPIO15 | EN del TMC2209 |
| J3-5 | GPIO23 | DIR del motor |
| J3-6 | GPIO22 | STEP del motor |
| J3-7 / J3-8 | GPIO21 / GPIO20 | CAN0 (TWAI0) TX / RX → TJA1051 del bus privado |
| J3-9 / J3-10 | GPIO19 / GPIO18 | CAN1 (TWAI1) TX / RX → TJA1051 del bus del coche |

Los dos TWAI del ESP32-C6 a la vez necesitan ESP-IDF ≥ 5.2 (`twai_driver_install_v2`) o ≥ 5.5 (`esp_twai`); en Arduino, núcleo ≥ 3.1.

## Lista de componentes (v1)

Primera lista, de cuando todo iba a ser de agujero pasante. **Lo que se pide de verdad** son las piezas de `fabricacion/BOM_JLCPCB*.csv`, descritas en «Montaje mixto». Las que cambiaron:
- U2/U3: TJA1051T/3 SOIC-8 (C38695).
- D1: SS54B SMB.
- D2: SMBJ15A SMB.
- D3: B5819W SOD-123.
- LED1: 0805.
- C1: 10 µF 50 V 1206.
- C2: 22 µF 25 V 1206.
- 100 nF y resistencias: 0805.
- U1: el R-78E de YLPTEC (C22371890) en la variante todo montado.

| Ref. | Componente | LCSC / nota |
|---|---|---|
| (J2, J3) | ESP32-C6-DevKitC-1 en 2 tiras hembra 1×16 de 2,54 mm (filas a 22,86 mm) | módulo de Espressif |
| U2, U3 | MCP2562-E/P (DIP-8) en zócalo DIP-8 | C640345 |
| U1 | Recom R-78E5.0-1.0 (5 V 1 A, SIP-3) | C3033024 |
| F1, F2 | Portafusibles 5×20 de una pieza (patas a 22 mm) + fusible 3 A (general) y 1 A (radar) | Xucheng BLX-A C3131 |
| D1 | SB560 (Schottky 5 A, DO-201AD), protección de polaridad | C506560 |
| D2 | P6KE18A (TVS 600 W) | C151208 |
| D3 | 1N5819 (Schottky, DO-41) hacia el pin 5V del DevKit | |
| J1, J4 | Borna 2 polos 5,08 mm (agujero 1,6 mm) | Dorabo DB128V-5.08-2P C2915639 |
| J5, J8 | Borna 4 polos 5,08 mm | Dorabo DB128V-5.08-4P C2915641 |
| J6, J7 | 2 tiras hembra 1×8 (zócalo StepStick, filas a 12,7 mm) + TMC2209 (BTT u otro) | |
| JP1–JP5 | Tira macho 1×2 + puente | terminaciones y MS1/MS2 |
| J9, J10 | Tira macho 1×3 | fin de carrera, servo |
| J11 | Tira macho 1×8 | expansión |
| R4, R5, R6 | 120 Ω 1/4 W | terminaciones CAN |
| R1 1 k, R2 100 k, R3 22 k, R7 1 k, R8 10 k | 1/4 W | |
| C3–C7, C9, C10 | 100 nF cerámico (paso 5 mm) | |
| C1 47 µF 35 V, C2 22 µF 16 V, C8 100 µF 35 V, C11 100 µF 10 V | electrolíticos radiales | |
| LED1 | LED 3 mm verde | indicador de 5 V |

## Montaje mixto (decidido el 2026-11-03)

JLCPCB monta en SMD lo pequeño (montaje económico, cara superior) y lo grande se suelda a mano (o se pide a JLCPCB como soldadura manual de agujero pasante, unos céntimos por soldadura + 3,6 € por pedido).

**Lo monta JLCPCB** (`fabricacion/BOM_JLCPCB.csv` y `CPL_JLCPCB.csv`, 23 piezas, referencias LCSC comprobadas el 2026-11-03):

| Pieza | LCSC | Tipo en JLCPCB |
|---|---|---|
| U2, U3 TJA1051T/3 (SOIC-8; misma patilla que el MCP2562, pin 8 = S a masa) | C38695 | extendida (~3 € de carga) |
| D1 SS54B (SMB, polaridad) · D2 SMBJ15A (SMB, TVS) | C18199181 · C19077569 | preferentes |
| D3 B5819W (SOD-123) · LED1 verde 0805 | C8598 · C2297 | básicas |
| Resistencias 0805: 120 Ω ×3, 1 k ×2, 10 k, 22 k, 100 k | C17437, C17513, C17414, C17560, C149504 | básicas |
| Condensadores: 100 nF 0805 ×7, 10 µF 50 V 1206, 22 µF 25 V 1206 | C49678, C13585, C12891 | básicas |

**A mano** (agujero pasante):

| Ref. | Pieza | LCSC orientativo |
|---|---|---|
| J1, J4 | Borna 2 polos 5,08 mm | C2915639 |
| J5, J8 | Borna 4 polos 5,08 mm | C2915641 |
| J2, J3 | Tira hembra 1×16 2,54 mm (para el ESP32-C6-DevKitC-1) | |
| J6, J7 | Tira hembra 1×8 2,54 mm (para el TMC2209) | |
| JP1–JP5, J9, J10, J11 | Tiras macho 1×2 (×5, con puentes), 1×3 (×2), 1×8 | |
| F1, F2 | Portafusibles 5×20 de una pieza + fusibles de 3 A y 1 A | C3131 |
| U1 | Recom R-78E5.0-1.0 | C3033024 |
| C8, C11 | Electrolíticos 100 µF 35 V (Ø8, paso 3,5) y 100 µF 10 V (Ø6,3, paso 2,5) | |
| Módulos | ESP32-C6-DevKitC-1, TMC2209 tipo StepStick (opcional) | |

**Variante «todo montado»** (para comparar precio): `fabricacion/BOM_JLCPCB_completo.csv` y `CPL_JLCPCB_completo.csv` (44 piezas). Añade las de agujero pasante con referencias de JLCPCB: bornas C2915639 / C2915641, tiras hembra 1×16 C7499334 y 1×8 C27438, macho 1×2 C492401, 1×3 C2937625, 1×8 C492407, portafusibles C3131, electrolíticos C112510 (100 µF 50 V Ø8) y C47891 (100 µF 50 V Ø6,3), y regulador **C22371890** (R-78E5.0-1.0 de YLPTEC: el Recom C3033024 está **agotado** en JLCPCB y LCSC a 2026-11-03). Todas son extendidas; según el blog de JLCPCB las de agujero pasante no pagan la carga de 3,07 $ (confirmar en el presupuesto). Los fusibles de vidrio y los puentes se ponen a mano en las dos variantes. En la vista previa, revisar además el lado de entrada de cable de las bornas y la polaridad (+) de C8 y C11.

**Qué comprar aparte con la variante «todo montado»**:

| Para qué | Qué | Cantidad |
|---|---|---|
| Cerebro | ESP32-C6-DevKitC-1-N8 de Espressif, o Waveshare ESP32-C6-DEV-KIT-N8-M (mismo pinout, comprobado con su esquema; filas a ~22,86 mm según su plano, medir al recibirla) | 1 |
| Fusibles | Vidrio 5×20 mm: 3 A lento (F1) y 1 A (F2, el mismo tipo que el del banco) | 1 + 1 (mejor un surtido con repuestos) |
| Terminaciones | Puentes (jumpers) de 2,54 mm para JP1, JP2 y JP3; con JP3 cerrado ya no hace falta la 120 Ω externa del banco | 3 |
| Conector del radar | Carcasa Toyota 90980-12520 + terminales hembra Sumitomo 8100-3455 + juntas 7165-1312 (o el kit Ballenger CONN-75875) | 1 + 6 + 6 |
| Cableado del radar | Cable de 0,5 mm²: 12 V y masa, y los dos pares CAN trenzados (H con L de cada bus) | 6 hilos, < 1 m |
| Batería | Cable de 1–1,5 mm² rojo/negro, terminales para los bornes de las baterías y puente entre ellas, fusible en línea de 5 A junto a la batería (protege el cable hasta F1) y cargador de plomo de 12 V si no hay | — |
| Sujeción | Separadores M3 de ~10 mm con tornillos | 4 |
| Giro (más adelante, sin decidir) | TMC2209 tipo StepStick + NEMA17 + interruptor de origen, o un servo | — |

**PCBWay** (alternativa): mismo `radar_portadora_gerber.zip`; BOM y centroid en `fabricacion/pcbway/` (`BOM_PCBWay.csv` / `Centroid_PCBWay.csv` para la variante mixta, `_completo` para todo montado), generados con `python pcbway.py` desde los de JLCPCB. PCBWay compra las piezas por fabricante + MPN (descripciones en inglés, «Equivalent OK» en los pasivos) y presupuesta tras revisar los ficheros.

## Trazado y comprobación

- `generar_placa.py` → `fabricar.py preparar` → Freerouting 2.5.0 (Java 25) → `fabricar.py importar` → `fabricar.py exportar`.
- Anchos: 1,0 mm potencia (batería, VBAT, 12 V radar, 5 V, masa), 0,8 mm motor, 0,4 mm CAN, 0,25 mm señales (algunas se estrechan a 0,187 mm entre pines; JLCPCB fabrica desde 0,127 mm). Vías de potencia 0,9/0,45 mm. Planos de masa en las dos caras.
- **DRC de KiCad: 0 errores, 0 conexiones pendientes** (solo avisos de serigrafía).
- **Serigrafía «ALVAROD.ES»** (2026-11-06) debajo del título «RADAR TSS2 · placa portadora v1 · 2026-11», al mismo tamaño. Está en `TEXTOS` de `generar_placa.py` y se añadió también directamente a la placa ya trazada, sin volver a trazarla. El DRC sigue con 0 errores y los mismos 26 avisos de serigrafía; ninguno es del texto nuevo.
- **Etiquetas de la borna del radar** (2026-11-06): cada pin lleva las dos numeraciones, la del conector mirado de frente y entre paréntesis la del manual (son espejo): 8 (5) H priv, 7 (6) L priv, 2 (3) H coche, 3 (2) L coche, 5 (8) +12V y 4 (1) GND, con el título «RADAR · pin (oficial)». Cambiadas también en la placa trazada; el DRC no cambia.
- Renders: `render/v1_ruteada_top.png` y `render/v1_ruteada_bottom.png`.

## Cómo pedirla en JLCPCB

1. Subir `fabricacion/radar_portadora_gerber.zip`. Opciones: 2 capas, 1,6 mm, 100 × 95 mm, cantidad 5, acabado HASL sin plomo, color a elegir.
2. Activar **PCB Assembly → Economic**, cara **Top**, cantidad montada **2** (mínimo).
3. Subir `fabricacion/BOM_JLCPCB.csv` y `fabricacion/CPL_JLCPCB.csv`.
4. **Revisar la vista previa de colocación**, sobre todo la polaridad de **D1, D2, D3 y LED1** y el pin 1 de **U2 y U3**. Si algo sale girado, corregirlo ahí (o marcar «confirm part placement», 0,45 $, para que lo revise un técnico de JLCPCB).
   - **Desde el 2026-11-06 el CPL sale de las huellas de JLCPCB** (`huellas_jlc.py`): se baja la huella de cada pieza de su librería (EasyEDA) y se calculan el centro y el giro que hacen coincidir sus pines con los de KiCad. Antes se daba el origen de KiCad, y en el montaje completo las piezas de agujero pasante salían descolocadas (en las tiras de pines KiCad pone el origen en el pin 1 y JLCPCB en el centro, y su tira está dibujada en horizontal). Las huellas bajadas quedan en `fabricacion/huellas_jlc/`.
   - **Excepción:** el LED C2297 numera los pines al revés que KiCad (en la de JLCPCB el cátodo es el 2): está en `PINES_JLC` de `fabricar.py`. Comprobado en su serigrafía que en D1, D2 y D3 el pin 1 sí es el cátodo, y en C8 y C11 el pin 1 es el +.
   - **U2 y U3 pasan de 0° a 270°:** su huella de JLCPCB está en horizontal con el pin 1 abajo a la izquierda. **Confirmado en la vista previa de JLCPCB (2026-11-06):** el punto del pin 1 del chip queda arriba a la izquierda, junto a la marca de la serigrafía. También salieron bien la polaridad de D1, D2, D3, LED1, C8 y C11, el pin 1 de U1, las tiras sobre su serigrafía y las entradas de cable de J5 y J8 hacia el borde. J1 y J4 (bornas de 2 polos) se ven raras en la vista 2D, pero en 3D están bien.
   - PCBWay recibe la posición y el giro de KiCad sin estas correcciones (`CPL_KiCad*.csv`), porque son de la librería de JLCPCB.
5. Antes de pagar: medir en un portafusibles real que las patas están a **22 mm** (la hoja de datos dice 22 ± 0,5 mm).

## Revisión independiente (2026-11-09)

Una revisión independiente, hecha sin haber participado en el diseño, repasó la placa solo leyendo. Comparó el netlist con las hojas de datos pin a pin, la placa trazada pad a pad, el DRC, la mecánica del DevKit con el plano de Espressif, la potencia y el BOM. **No encontró ningún error que impida que funcione.**

Comprobado:
- 48 piezas y 39 redes, idénticas a `COMPONENTES`.
- DevKit con las filas a 22,86 mm y el pin 1 a 1,577 mm del borde. La antena queda entera fuera de la placa.
- El zócalo StepStick vale para TMC2209 de BTT y FYSETC.
- El divisor de batería mide hasta unos 18 V.
- El camino de potencia no pasa por vías. Pistas de 1 mm, para unos 2,4 A.
- El TVS no conduce a 14,7 V de carga.

Dudas, por orden:
1. **USB del DevKit contra la borna de batería J1** (14 mm de alto): un cable en el USB **izquierdo** de la DevKitC-1 choca unos 3 mm. Usar el USB derecho o un cable acodado.
2. **Serigrafía por debajo del mínimo de JLCPCB:** 29 textos (1,0 mm de alto y trazo de 0,15 mm). Se puede corregir en la placa trazada sin volver a trazar.
3. **El servo comparte los 5 V de 1 A con la lógica:** si se bloquea, los 5 V pueden caer. Solo servos pequeños.
4. **Existencias de C8 (C112510)** en la variante todo montado: confirmarlas en el presupuesto.
5. **Portafusibles:** los 22 mm no están medidos en una pieza real. Encajan con error 0 con la huella de la librería de JLCPCB para C3131, que es la que JLCPCB suelda en la variante todo montado.
6. **El EN del TMC2209 (GPIO15) queda al aire al arrancar el ESP32:** las bobinas pueden recibir corriente un instante, sin dar pasos. El firmware debe poner EN a 1 (desactivado) lo primero.

Firmware: el ADC de batería mide después de D1, así que lee 0,3–0,5 V menos que la batería. Hay que sumar la caída del diodo.

## Para una v2

- Alejar J1 de los USB del DevKit.
- Regulador propio para el servo.
- D1 que disipe mejor, o un diodo ideal en su lugar.
- CLK del zócalo StepStick a GND.
- Resistencia de 10 k de EN (GPIO15) a 3V3, para que el driver arranque desactivado.

## Pendiente

- Confirmar con una pieza real la separación de patas del portafusibles antes de pedir la variante mixta. En la variante todo montado lo suelda JLCPCB con su pieza C3131.
- Consumo real del radar.
- Firmware del ESP32: emulador de cámara (`camara.py`), decodificador de pistas y la misma `pantalla.html` servida por su wifi.
