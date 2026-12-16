/*
 * Decodificador de lo que manda el radar por el bus privado: estado (0x123) y pistas A/B.
 *
 * Traducción a C de DecodificadorRadar (radar_toyota/comun.py) y de Radar.foto (radar_toyota/pantalla.py),
 * con las definiciones de radar_tss2.dbc (opendbc, licencia MIT) decodificadas a mano.
 * radar_json() da el mismo JSON que /datos de pantalla.py, así que pantalla.html no cambia.
 * C portable, sin nada de ESP-IDF: se prueba en el PC con pruebas_pc/ contra las grabaciones.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RADAR_ID_ESTADO    0x123
#define RADAR_ID_FIN_CICLO 0x19F  /* última pista B de cada ciclo: cuando llega, el ciclo está completo */
#define RADAR_N_BLOQUES    2      /* TSS2 (0x180-0x19F) y TSS-P (0x210-0x22F), como BLOQUES_PISTAS */
#define RADAR_PISTAS       16     /* pistas por bloque */
#define RADAR_MAX_EDAD_S   0.5    /* una pista A o B más vieja que esto no cuenta */
/* Fuera de su «carril» (±1,5 m del eje) el radar marca las pistas como no válidas aunque sean una persona
 * andando (prueba de campo 2026-11-06): se mandan todas, con "ok": false, como MIN_V_NO_VALIDA de pantalla.py. */
#define RADAR_MIN_V_NO_VALIDA 0.0

typedef struct {
    bool hay;
    uint8_t len;
    uint8_t datos[8];
    double t;  /* instante de recepción (s) */
} radar_ultima_t;

typedef struct {
    radar_ultima_t a[RADAR_N_BLOQUES][RADAR_PISTAS];
    radar_ultima_t b[RADAR_N_BLOQUES][RADAR_PISTAS];
    bool hay_estado;
    uint8_t estado;      /* RADAR_STATUS: 0 sin puntos, 1 OK, 3 FALLO */
    uint8_t prefallo;    /* RADAR_PRE_FAULT */
    uint16_t invalidez;  /* INVALID_COUNTER */
    double t_estado;
    uint32_t ciclo;      /* ciclos completos (0x19F) desde el arranque */
} radar_t;

typedef struct {
    uint8_t bloque;       /* 0 = TSS2, 1 = TSS-P */
    uint8_t indice;       /* 0-15 */
    double distancia;     /* LONG_DIST, m hacia delante */
    double lateral;       /* -LAT_DIST, m, positivo = izquierda (como en openpilot) */
    double velocidad;     /* REL_SPEED, m/s (+ = se aleja) */
    uint8_t nueva;        /* NEW_TRACK */
    uint8_t valida;       /* VALID */
    uint8_t puntuacion;   /* SCORE de la pista B (0 si no hay) */
    bool hay_aceleracion;
    int8_t aceleracion;   /* REL_ACCEL de la pista B */
    bool op;              /* válida según openpilot: VALID = 1, o puntuación > 50 con distancia < 255 m */
    /* crudos, para escribir el JSON sin errores de redondeo */
    uint16_t crudo_distancia;
    int16_t crudo_lateral;
    int16_t crudo_velocidad;
} radar_pista_t;

void radar_iniciar(radar_t *r);

/* Guarda una trama del radar recibida en el instante t (s). Devuelve true si completa un ciclo (0x19F). */
bool radar_procesar(radar_t *r, uint32_t id, const uint8_t *datos, uint8_t len, double t);

/*
 * Pistas a partir de lo último recibido, como DecodificadorRadar.pistas(): las válidas según openpilot y,
 * si min_v_no_validas >= 0, también las no válidas con distancia < 255 m que se mueven al menos a esa
 * velocidad (m/s), con op = false. Con min_v_no_validas < 0, solo las válidas. Devuelve cuántas hay.
 */
int radar_pistas(const radar_t *r, double ahora, double max_edad, double min_v_no_validas,
                 radar_pista_t *salida, int max);

const char *radar_texto_estado(uint8_t estado);
const char *radar_texto_prefallo(uint8_t prefallo);

/*
 * El JSON de /datos de pantalla.py:
 *   {"t", "ciclo", "vivo", "velocidad", "estado", "prefallo", "invalidez", "pistas": [{i, x, y, v, a, p, n, ok, r, ang}]}
 * más "bateria" (V) al final si bateria_v no es NaN; pantalla.py no lo manda y la página lo trata como opcional.
 * Escribe como mucho n bytes (con el 0 final) y devuelve la longitud, o 0 si no cabe.
 * Hacen falta unos 3,5 kB para 32 pistas (RADAR_JSON_MAX).
 * `ahora` es el reloj con el que se guardaron las tramas (para la edad de las pistas y "vivo"); `marca_t` es lo
 * que se escribe en "t" (en la Raspberry, los dos son time.time(); en el ESP32, el reloj monótono y la hora).
 */
#define RADAR_JSON_MAX 4096
size_t radar_json(const radar_t *r, double ahora, double marca_t, double velocidad_kmh, double bateria_v,
                  double min_v_no_validas, char *buf, size_t n);

/*
 * Escribe un número como lo haría Python con json.dumps(round(valor, decimales)): redondeo correcto del valor
 * binario exacto, empates al par, y sin ceros sobrantes ("5.0", "11.34", "-0.0"). Devuelve la longitud.
 */
int radar_formatear_redondeado(char *buf, size_t n, double valor, int decimales);

#ifdef __cplusplus
}
#endif
