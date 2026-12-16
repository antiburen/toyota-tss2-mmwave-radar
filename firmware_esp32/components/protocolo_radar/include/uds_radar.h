/*
 * Diagnóstico UDS del radar, solo lectura: traducción a C de lo que hace radar_toyota/diagnostico.py
 * para la versión de software y los códigos de avería.
 *
 * El radar responde en 0x750 con direccionamiento extendido 0x0F (respuestas en 0x758), por el bus del coche.
 * ISO-TP mínimo: peticiones de una trama (hasta 6 bytes) y respuestas de una o varias tramas, con control de
 * flujo «manda todo sin pausa» y la espera extra cuando el radar contesta «respuesta pendiente» (7F xx 78).
 * C portable, sin nada de ESP-IDF: el acceso al bus se da con uds_canal_t y se prueba en el PC.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "camara_emulada.h"  /* trama_can_t */

#ifdef __cplusplus
extern "C" {
#endif

#define UDS_ID_PETICION   0x750
#define UDS_ID_RESPUESTA  0x758
#define UDS_SUBDIRECCION  0x0F
#define UDS_TIMEOUT_MS    1000
#define UDS_PENDIENTE_MS  5000  /* tras 7F xx 78 el radar pide más tiempo */
#define UDS_MAX_RESPUESTA 512
#define UDS_MAX_DTC       32

/* Acceso al bus, lo pone quien llama (el ESP32 con su cola de TWAI, el PC con un radar simulado). */
typedef struct {
    bool (*enviar)(void *ctx, const trama_can_t *t);
    /* Espera hasta espera_ms una trama cualquiera del bus; false si no llega ninguna. */
    bool (*recibir)(void *ctx, trama_can_t *t, uint32_t espera_ms);
    uint32_t (*ahora_ms)(void *ctx);
    void (*vaciar)(void *ctx);  /* descarta lo que haya pendiente de recibir (puede ser NULL) */
    void *ctx;
} uds_canal_t;

typedef enum {
    UDS_OK = 0,           /* respuesta completa */
    UDS_SIN_RESPUESTA,    /* no contestó a tiempo */
    UDS_INCOMPLETA,       /* respuesta larga cortada (falta una trama o llegó fuera de orden) */
    UDS_ERROR_PETICION,   /* petición de más de 6 bytes o fallo al enviar */
} uds_resultado_t;

typedef struct {
    uint16_t id_tx, id_rx;
    uint8_t subdireccion;
    uint8_t relleno;
    uint32_t timeout_ms;
} uds_config_t;

/* La configuración del radar: 0x750 / 0x758 / 0x0F, relleno 0x00, 1 s. */
uds_config_t uds_config_radar(void);

/*
 * Manda una petición UDS corta (hasta 6 bytes) y espera la respuesta completa.
 * Deja la respuesta (sin bytes de ISO-TP) en resp y su longitud en *n_resp (también si está incompleta).
 */
uds_resultado_t uds_peticion(const uds_canal_t *canal, const uds_config_t *cfg, const uint8_t *datos,
                             uint8_t n, uint8_t *resp, size_t max, size_t *n_resp);

typedef struct {
    char codigo[8];  /* p. ej. "U010487" */
    uint8_t estado;  /* byte de estado del DTC */
} uds_dtc_t;

/* Tres bytes de DTC en formato UDS a texto (C1 04 87 -> U010487). */
void uds_texto_dtc(uint8_t b0, uint8_t b1, uint8_t b2, char codigo[8]);
/* «falla ahora, pendiente, confirmado, testigo» o «histórico». */
void uds_texto_estado_dtc(uint8_t estado, char *buf, size_t n);
/* Explicación de los códigos conocidos del manual de taller (RM35UB), o NULL. */
const char *uds_explicacion_dtc(const char *codigo);
/* Nombre de un código de respuesta negativa (NRC), o NULL. */
const char *uds_texto_nrc(uint8_t nrc);

/* Saca los DTC de una respuesta 59 02 ... Devuelve cuántos hay, o -1 si no es una respuesta 0x59. */
int uds_dtc_de_respuesta(const uint8_t *resp, size_t n, uds_dtc_t *dtc, int max);

/*
 * Diagnóstico completo, solo lectura: 3E 00 (¿responde?), 22 F1 81 (software) y 19 02 FF (códigos de avería).
 * Escribe un JSON en buf:
 *   {"responde":true,"software":"8821F3301200","dtc":[{"codigo":"U010487","estado":40,
 *    "texto":"confirmado","explicacion":"..."}],"error_dtc":null}
 * Devuelve la longitud, o 0 si no cabe.
 */
size_t uds_informe_json(const uds_canal_t *canal, char *buf, size_t n);

#ifdef __cplusplus
}
#endif
