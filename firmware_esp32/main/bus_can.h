/*
 * Los dos buses CAN del ESP32-C6 (los dos TWAI, 500 kbit/s):
 *   privado (TWAI0): emula la cámara (camara_emulada) y le pasa al decodificador lo que manda el radar.
 *   coche   (TWAI1): escucha, y hace el diagnóstico UDS cuando se pide en /dtc.
 * En modo demostración los dos van en bucle interno (sin transceptor: TX y RX en el mismo pin).
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>

#include "camara_emulada.h"
#include "uds_radar.h"

void bus_can_iniciar(bool demo);

/* Manda una trama por el bus privado (lo usa el modo demostración para «hacer de radar»). */
bool bus_privado_enviar(const trama_can_t *t);

/* Diagnóstico UDS por el bus del coche (bloquea hasta unos segundos). Devuelve la longitud del JSON. */
size_t bus_coche_diagnostico_json(char *buf, size_t n);

/* Estadísticas de los dos buses en JSON (para /estado) y en una línea (para el puerto serie). */
size_t bus_can_estado_json(char *buf, size_t n);
void bus_can_registrar(void);
