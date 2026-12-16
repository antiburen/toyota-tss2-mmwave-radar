/*
 * Lo que sabe el ESP32 del radar, compartido entre tareas: el decodificador (protegido con un mutex), la
 * velocidad que se le dice al radar y la última «foto» en JSON para /datos.
 *
 * Como pantalla.py: se saca una foto cada vez que se completa un ciclo de pistas (llega la 0x19F, 20 veces por
 * segundo) o, si el radar calla, cada 0,5 s (con "vivo": false).
 */
#pragma once

#include <stddef.h>
#include <stdint.h>

void datos_radar_iniciar(double velocidad_inicial);

/* Una trama del bus privado que no es de la cámara (la llama la tarea que recibe del bus). */
void datos_radar_trama(uint32_t id, const uint8_t *datos, uint8_t len, int64_t t_us);

/* Velocidad que se le dice al radar en la 0x161 (km/h). */
void datos_radar_poner_velocidad(double kmh);
double datos_radar_velocidad(void);

/*
 * Copia en buf la última foto si es más nueva que `vista` (espera hasta espera_ms a que lo sea).
 * Devuelve su número (el mismo `vista` si no hay nada nuevo) y deja su longitud en *len.
 */
uint32_t datos_radar_foto(uint32_t vista, char *buf, size_t n, size_t *len, uint32_t espera_ms);

/* Para /estado y el registro por el puerto serie. */
uint32_t datos_radar_ciclos(void);
int datos_radar_pistas_ultima_foto(void);

/* Reloj monótono en segundos y la marca "t" del JSON: hora real si ya hay NTP; si no, segundos desde el arranque. */
double reloj_s(void);
double marca_t(void);
