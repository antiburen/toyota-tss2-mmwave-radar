/*
 * Pines del ESP32-C6 en la placa portadora v1 (placa/DISENO.md, «Asignación de pines», y DEVKIT_J1 / DEVKIT_J3
 * de placa/generar_placa.py). El mismo pinout vale para la ESP32-C6-DevKitC-1-N8 de Espressif y la Waveshare
 * ESP32-C6-DEV-KIT-N8. Se evitan GPIO8 (LED RGB y arranque), GPIO9 (BOOT), GPIO12/13 (USB) y GPIO16/17 (UART0).
 */
#pragma once

/* Bus privado radar <-> cámara emulada (TWAI0 -> TJA1051 U2 -> pines 8 H / 7 L del radar, 5 y 6 oficiales) */
#define PIN_CAN_PRIVADO_TX 21
#define PIN_CAN_PRIVADO_RX 20

/* Bus del coche (TWAI1 -> TJA1051 U3 -> pines 2 H / 3 L del radar, 3 y 2 oficiales) */
#define PIN_CAN_COCHE_TX 19
#define PIN_CAN_COCHE_RX 18

/* Giro (aún sin usar, salvo EN, que se desactiva lo primero al arrancar) */
#define PIN_SERVO        0   /* PWM del servo (J10) */
#define PIN_FIN_CARRERA  1   /* interruptor de origen (J9), pull-up externo de 10 k + 100 nF */
#define PIN_TMC_UART_RX  10  /* PDN_UART del TMC2209, directo */
#define PIN_TMC_UART_TX  11  /* PDN_UART del TMC2209, por 1 k (un solo hilo: se recibe el eco) */
#define PIN_TMC_EN       15  /* EN del TMC2209, activo a nivel bajo: 1 = driver desactivado */
#define PIN_TMC_DIR      23
#define PIN_TMC_STEP     22

/* Batería: divisor 100 k / 22 k + 100 nF después de D1 y F1 (16 V -> 2,9 V) */
#define PIN_BATERIA      3   /* ADC1_CH3 */
#define BATERIA_R_ARRIBA 100 /* kΩ */
#define BATERIA_R_ABAJO  22  /* kΩ */

/* Expansión (J11): GPIO2, 4, 5, 6 y 7, libres */
