/*
 * Emulador de la cámara delantera: traducción a C de radar_toyota/camara.py (ver camara_emulada.h).
 * Origen de las plantillas: commaCarSegments, dispositivo 7277bddf4748e615 (VIN SB1Z93BE…). Ver LEEME.md.
 */
#include "camara_emulada.h"

#include <math.h>
#include <string.h>

/* Plantillas (sin el checksum, que se calcula al enviar). Valores típicos de la cámara británica. */
static const uint8_t P_128[] = {0x06, 0xC0, 0xA0, 0x00, 0x08};             /* aceleraciones de crucero */
static const uint8_t P_130[] = {0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
static const uint8_t P_160[] = {0x00, 0x00, 0x08, 0x84, 0x01, 0x31, 0x9C}; /* no sigue a nada: fijo */
static const uint8_t P_440[] = {0xFF, 0x01, 0x63, 0x3D, 0x00, 0x00, 0x00};
static const uint8_t P_441[] = {0x7F, 0xFF, 0x7F, 0xFF, 0x00, 0x00, 0x00};
static const uint8_t CUERPO_24X[] = {0x00, 0x10, 0x01, 0x00, 0x10, 0x01, 0x00}; /* 0x240-0x247, tras el contador */
static const uint8_t CUERPO_248[] = {0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00};

const camara_mensaje_t CAMARA_MENSAJES[CAMARA_N_MENSAJES] = {
    {0x128, 32}, {0x160, 64}, {0x161, 64},
    {0x240, 50}, {0x241, 50}, {0x242, 50}, {0x243, 50}, {0x244, 50}, {0x245, 50}, {0x246, 50}, {0x247, 50},
    {0x248, 50},
    {0x130, 1000}, {0x440, 500}, {0x441, 500},
};

uint8_t toyota_checksum(uint32_t id, const uint8_t *datos, uint8_t len)
{
    uint32_t s = len;
    for (uint32_t a = id; a; a >>= 8) {
        s += a & 0xFF;
    }
    for (int i = 0; i + 1 < len; i++) {
        s += datos[i];
    }
    return (uint8_t)s;
}

/* Copia la plantilla y le añade el checksum como último byte. */
static uint8_t con_checksum(uint16_t id, const uint8_t *cuerpo, uint8_t n, uint8_t datos[8])
{
    memcpy(datos, cuerpo, n);
    datos[n] = 0;
    datos[n] = toyota_checksum(id, datos, n + 1);
    return n + 1;
}

void camara_iniciar(camara_t *c, double velocidad_kmh)
{
    memset(c, 0, sizeof(*c));
    c->velocidad_kmh = velocidad_kmh;
}

bool camara_es_suya(uint32_t id)
{
    for (int i = 0; i < CAMARA_N_MENSAJES; i++) {
        if (CAMARA_MENSAJES[i].id == id) {
            return true;
        }
    }
    return false;
}

uint8_t camara_trama_161(double velocidad_kmh, uint8_t volante, uint8_t datos[8])
{
    /* round() de Python redondea los empates al par: nearbyint() hace lo mismo con el modo por defecto. */
    double crudo = nearbyint((velocidad_kmh + 30.0) * 256.0);
    if (!(crudo > 0)) {
        crudo = 0;  /* también si llega NaN */
    } else if (crudo > 0xFFFF) {
        crudo = 0xFFFF;
    }
    uint32_t v = (uint32_t)crudo;
    const uint8_t cuerpo[6] = {0x80, (uint8_t)(v >> 8), (uint8_t)(v & 0xFF), volante, 0x00, 0x08};
    return con_checksum(0x161, cuerpo, sizeof(cuerpo), datos);
}

uint8_t camara_trama(camara_t *c, uint16_t id, uint8_t datos[8])
{
    if (id == 0x161) {
        return camara_trama_161(c->velocidad_kmh, 0, datos);
    }
    if (id >= 0x240 && id <= 0x248) {
        uint8_t *cont = &c->contador[id - 0x240];
        *cont = (uint8_t)(*cont % 7 + 1);              /* 1..7, en los 3 bits altos del byte 0 */
        if (id == 0x248) {
            datos[0] = (uint8_t)(*cont << 5 | 0x0C);
            memcpy(datos + 1, CUERPO_248, sizeof(CUERPO_248));
        } else {
            datos[0] = (uint8_t)(*cont << 5);
            memcpy(datos + 1, CUERPO_24X, sizeof(CUERPO_24X));
        }
        return 8;
    }
    switch (id) {
    case 0x128: return con_checksum(id, P_128, sizeof(P_128), datos);
    case 0x130: return con_checksum(id, P_130, sizeof(P_130), datos);
    case 0x160: return con_checksum(id, P_160, sizeof(P_160), datos);
    case 0x440: return con_checksum(id, P_440, sizeof(P_440), datos);
    case 0x441: return con_checksum(id, P_441, sizeof(P_441), datos);
    default: return 0;
    }
}

/* a >= b con relojes de 32 bits que dan la vuelta (cada 49 días). */
static bool no_antes(uint32_t a, uint32_t b)
{
    return (int32_t)(a - b) >= 0;
}

int camara_toca(camara_t *c, uint32_t ahora_ms, trama_can_t *salida, uint32_t *siguiente_ms)
{
    if (!c->arrancada) {
        for (int i = 0; i < CAMARA_N_MENSAJES; i++) {
            c->proximo_ms[i] = ahora_ms;
        }
        c->arrancada = true;
    }
    int n = 0;
    for (int i = 0; i < CAMARA_N_MENSAJES; i++) {
        if (!no_antes(ahora_ms, c->proximo_ms[i])) {
            continue;
        }
        uint16_t id = CAMARA_MENSAJES[i].id;
        salida[n].id = id;
        salida[n].len = camara_trama(c, id, salida[n].datos);
        n++;
        c->proximo_ms[i] += CAMARA_MENSAJES[i].periodo_ms;
        if (!no_antes(c->proximo_ms[i], ahora_ms)) {  /* muy retrasado: no recuperar a ráfagas */
            c->proximo_ms[i] = ahora_ms + CAMARA_MENSAJES[i].periodo_ms;
        }
    }
    uint32_t sig = c->proximo_ms[0];
    for (int i = 1; i < CAMARA_N_MENSAJES; i++) {
        if (!no_antes(c->proximo_ms[i], sig)) {
            sig = c->proximo_ms[i];
        }
    }
    if (siguiente_ms) {
        *siguiente_ms = sig;
    }
    return n;
}
