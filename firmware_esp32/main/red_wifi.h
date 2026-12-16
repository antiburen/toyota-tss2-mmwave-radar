/*
 * Wifi: punto de acceso propio (siempre) y, si se configura, conexión al hotspot del móvil a la vez.
 * Nombre en la red por mDNS (radar.local) y hora por NTP cuando hay conexión con el móvil.
 */
#pragma once

#include <stddef.h>

void red_wifi_iniciar(void);

/* Estado del wifi en JSON (para /estado). Nunca incluye contraseñas. Devuelve la longitud, o 0 si no cabe. */
size_t red_wifi_estado_json(char *buf, size_t n);
