/*
 * Emulador de la cámara delantera del Corolla en el bus privado del radar.
 *
 * Es la traducción a C de radar_toyota/camara.py: los mismos 15 mensajes, plantillas, periodos, checksum
 * Toyota y contadores, y el mismo planificador (sin ráfagas para recuperar si se va con retraso).
 * C portable, sin nada de ESP-IDF: se prueba en el PC con pruebas_pc/.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define CAMARA_N_MENSAJES 15

typedef struct {
    uint16_t id;
    uint8_t len;
    uint8_t datos[8];
} trama_can_t;

typedef struct {
    uint16_t id;
    uint16_t periodo_ms;
} camara_mensaje_t;

/* (id, periodo en ms), en el mismo orden que PERIODOS de camara.py: ese orden decide quién sale antes. */
extern const camara_mensaje_t CAMARA_MENSAJES[CAMARA_N_MENSAJES];

typedef struct {
    double velocidad_kmh;                  /* la que se le dice al radar en 0x161 (0 = radar quieto) */
    uint8_t contador[9];                   /* 0x240-0x248: último contador mandado (1..7; 0 = ninguno) */
    uint32_t proximo_ms[CAMARA_N_MENSAJES];
    bool arrancada;
} camara_t;

/* Checksum Toyota: suma de los bytes del id, la longitud y los datos (sin el último byte), módulo 256. */
uint8_t toyota_checksum(uint32_t id, const uint8_t *datos, uint8_t len);

void camara_iniciar(camara_t *c, double velocidad_kmh);

/* ¿Es uno de los 15 mensajes de la cámara? (para no confundirlos con los del radar) */
bool camara_es_suya(uint32_t id);

/* 0x161: bytes 1-2 velocidad (valor/256 - 30 km/h), byte 3 volante (0 = recto). Devuelve la longitud (7). */
uint8_t camara_trama_161(double velocidad_kmh, uint8_t volante, uint8_t datos[8]);

/* La siguiente trama de un mensaje (avanza su contador si lo tiene). Devuelve la longitud, o 0 si no es suyo. */
uint8_t camara_trama(camara_t *c, uint16_t id, uint8_t datos[8]);

/*
 * Planificador. Escribe en `salida` las tramas que tocan en el instante `ahora_ms` (como mucho
 * CAMARA_N_MENSAJES) y devuelve cuántas son. En *siguiente_ms deja el instante de la próxima.
 * La primera llamada arranca el reloj: salen las 15 a la vez, como en camara.py.
 */
int camara_toca(camara_t *c, uint32_t ahora_ms, trama_can_t *salida, uint32_t *siguiente_ms);

#ifdef __cplusplus
}
#endif
