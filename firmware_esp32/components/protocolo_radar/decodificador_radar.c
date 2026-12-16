/*
 * Decodificador del estado y las pistas del radar (ver decodificador_radar.h).
 *
 * Señales de radar_tss2.dbc (todas Motorola / big endian; «bit inicial» como en el DBC):
 *   0x123 STATUS_MSG (7 bytes): RADAR_STATUS 20|2, INVALID_COUNTER 43|12, RADAR_PRE_FAULT 47|2
 *   0x180-0x18F TRACK_A (8 bytes): LONG_DIST 15|15 (0,01 m), LAT_DIST 31|11 con signo (0,04 m),
 *       NEW_TRACK 36|1, REL_SPEED 47|12 con signo (0,025 m/s), VALID 48|1
 *   0x190-0x19F TRACK_B (8 bytes): REL_ACCEL 15|7 con signo, SCORE 23|8
 * Si una trama llega corta se rellena con ceros, como hace comun.py antes de pasársela a cantools.
 */
#include "decodificador_radar.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static const uint16_t PRIMERA_A[RADAR_N_BLOQUES] = {0x180, 0x210};
static const char *const NOMBRE_ESTADO[4] = {"sin puntos", "OK", "desconocido (2)", "FALLO"};
static const char *const NOMBRE_PREFALLO[4] = {"ok", "desconocido (1)", "desconocido (2)", "FALLO"};

/* 180/pi como lo calcula math.degrees() de Python */
static const double RAD_A_GRADOS = 180.0 / 3.14159265358979323846;

void radar_iniciar(radar_t *r)
{
    memset(r, 0, sizeof(*r));
}

static void guardar(radar_ultima_t *u, const uint8_t *datos, uint8_t len, double t)
{
    if (len > 8) {
        len = 8;
    }
    memset(u->datos, 0, sizeof(u->datos));
    memcpy(u->datos, datos, len);
    u->len = len;
    u->t = t;
    u->hay = true;
}

bool radar_procesar(radar_t *r, uint32_t id, const uint8_t *datos, uint8_t len, double t)
{
    for (int b = 0; b < RADAR_N_BLOQUES; b++) {
        uint32_t a0 = PRIMERA_A[b];
        if (id >= a0 && id < a0 + RADAR_PISTAS) {
            guardar(&r->a[b][id - a0], datos, len, t);
        } else if (id >= a0 + RADAR_PISTAS && id < a0 + 2 * RADAR_PISTAS) {
            guardar(&r->b[b][id - a0 - RADAR_PISTAS], datos, len, t);
        }
    }
    if (id == RADAR_ID_ESTADO) {
        uint8_t d[8] = {0};
        memcpy(d, datos, len > 8 ? 8 : len);
        r->estado = (d[2] >> 3) & 0x03;
        r->invalidez = (uint16_t)(((d[5] & 0x0F) << 8) | d[6]);
        r->prefallo = (d[5] >> 6) & 0x03;
        r->hay_estado = true;
        r->t_estado = t;
    } else if (id == RADAR_ID_FIN_CICLO) {
        r->ciclo++;
        return true;
    }
    return false;
}

static int32_t con_signo(uint32_t v, int bits)
{
    return (v & (1u << (bits - 1))) ? (int32_t)v - (int32_t)(1u << bits) : (int32_t)v;
}

int radar_pistas(const radar_t *r, double ahora, double max_edad, double min_v_no_validas,
                 radar_pista_t *salida, int max)
{
    int n = 0;
    for (int b = 0; b < RADAR_N_BLOQUES; b++) {
        for (int i = 0; i < RADAR_PISTAS; i++) {
            const radar_ultima_t *ea = &r->a[b][i];
            if (!ea->hay || ahora - ea->t > max_edad) {
                continue;
            }
            const uint8_t *d = ea->datos;
            uint16_t c_dist = (uint16_t)((d[1] << 7) | (d[2] >> 1));
            int16_t c_lat = (int16_t)con_signo((uint32_t)(d[3] << 3) | (d[4] >> 5), 11);
            int16_t c_vel = (int16_t)con_signo((uint32_t)(d[5] << 4) | (d[6] >> 4), 12);
            uint8_t nueva = (d[4] >> 4) & 1;
            uint8_t valid = d[6] & 1;
            /* como cantools: crudo * escala + desplazamiento */
            double distancia = c_dist * 0.01 + 0;
            double lat_dist = c_lat * 0.04 + 0;
            double velocidad = c_vel * 0.025 + 0;

            const radar_ultima_t *eb = &r->b[b][i];
            bool hay_b = eb->hay && ahora - eb->t <= max_edad;
            uint8_t puntuacion = hay_b ? eb->datos[2] : 0;
            int8_t aceleracion = hay_b ? (int8_t)con_signo(eb->datos[1] >> 1, 7) : 0;

            bool valida = valid == 1 || (puntuacion > 50 && distancia < 255);
            bool movil = min_v_no_validas >= 0 && distancia < 255 && fabs(velocidad) >= min_v_no_validas;
            if (!(valida || movil)) {
                continue;
            }
            if (n >= max) {
                return n;
            }
            radar_pista_t *p = &salida[n++];
            p->bloque = (uint8_t)b;
            p->indice = (uint8_t)i;
            p->distancia = distancia;
            p->lateral = -lat_dist;  /* positivo = izquierda, como en openpilot */
            p->velocidad = velocidad;
            p->nueva = nueva;
            p->valida = valid;
            p->puntuacion = puntuacion;
            p->hay_aceleracion = hay_b;
            p->aceleracion = aceleracion;
            p->op = valida;
            p->crudo_distancia = c_dist;
            p->crudo_lateral = c_lat;
            p->crudo_velocidad = c_vel;
        }
    }
    return n;
}

const char *radar_texto_estado(uint8_t estado)
{
    return estado < 4 ? NOMBRE_ESTADO[estado] : "?";
}

const char *radar_texto_prefallo(uint8_t prefallo)
{
    return prefallo < 4 ? NOMBRE_PREFALLO[prefallo] : "?";
}

/*
 * round(valor, decimales) de Python, en entero escalado: valor * 10^decimales redondeado al entero más
 * cercano, con los empates al par, sobre el valor binario exacto. Se hace con enteros a partir de la mantisa
 * para que salga igual en el PC y en el ESP32 (sin depender de long double ni de cómo redondee printf).
 */
static uint64_t redondear_escalado(double valor, int decimales, bool *negativo)
{
    *negativo = signbit(valor) != 0;
    double x = fabs(valor);
    if (x == 0 || !isfinite(x)) {
        return 0;
    }
    uint64_t escala = 1;
    for (int k = 0; k < decimales; k++) {
        escala *= 10;
    }
    int exp2;
    double f = frexp(x, &exp2);                         /* x = f * 2^exp2, 0,5 <= f < 1 */
    uint64_t m = (uint64_t)ldexp(f, 53);                /* mantisa entera de 53 bits: x = m * 2^(exp2-53) */
    int e = exp2 - 53;
    if (escala > 1024 || e >= 0) {                      /* no pasa con nuestros valores: camino aproximado */
        return (uint64_t)nearbyint(x * (double)escala);
    }
    uint64_t prod = m * escala;                         /* < 2^63: exacto */
    int sh = -e;
    if (sh >= 64) {
        return 0;
    }
    uint64_t entero = prod >> sh;
    uint64_t resto = prod & ((1ull << sh) - 1);
    uint64_t mitad = 1ull << (sh - 1);
    if (resto > mitad || (resto == mitad && (entero & 1))) {
        entero++;
    }
    return entero;
}

int radar_formatear_redondeado(char *buf, size_t n, double valor, int decimales)
{
    if (decimales < 0) {
        decimales = 0;
    } else if (decimales > 3) {
        decimales = 3;  /* redondear_escalado solo es exacto hasta 10^3 */
    }
    bool negativo;
    uint64_t k = redondear_escalado(valor, decimales, &negativo);
    uint64_t escala = 1;
    for (int i = 0; i < decimales; i++) {
        escala *= 10;
    }
    /* parte decimal con sus ceros a la izquierda, sin los de la derecha, y al menos una cifra ("5.0") */
    char frac[4] = {'0', 0, 0, 0};
    uint64_t resto = k % escala;
    for (int i = decimales - 1; i >= 0; i--) {
        frac[i] = (char)('0' + resto % 10);
        resto /= 10;
    }
    int nf = decimales > 0 ? decimales : 1;
    while (nf > 1 && frac[nf - 1] == '0') {
        nf--;
    }
    frac[nf] = 0;
    return snprintf(buf, n, "%s%llu.%s", negativo ? "-" : "", (unsigned long long)(k / escala), frac);
}

/* --- JSON --- */

typedef struct {
    char *buf;
    size_t n, len;
    bool lleno;
} escritor_t;

static void poner(escritor_t *e, const char *fmt, ...)
{
    if (e->lleno) {
        return;
    }
    va_list ap;
    va_start(ap, fmt);
    int k = vsnprintf(e->buf + e->len, e->n - e->len, fmt, ap);
    va_end(ap);
    if (k < 0 || (size_t)k >= e->n - e->len) {
        e->lleno = true;
        return;
    }
    e->len += (size_t)k;
}

static void poner_numero(escritor_t *e, double valor, int decimales)
{
    char tmp[40];
    radar_formatear_redondeado(tmp, sizeof(tmp), valor, decimales);
    poner(e, "%s", tmp);
}

size_t radar_json(const radar_t *r, double ahora, double marca_t, double velocidad_kmh, double bateria_v,
                  double min_v_no_validas, char *buf, size_t n)
{
    if (n == 0) {
        return 0;
    }
    escritor_t e = {buf, n, 0, false};
    buf[0] = 0;
    bool vivo = r->hay_estado && ahora - r->t_estado < 1.0;
    poner(&e, "{\"t\":%.6f,\"ciclo\":%lu,\"vivo\":%s,\"velocidad\":", marca_t, (unsigned long)r->ciclo,
          vivo ? "true" : "false");
    poner_numero(&e, velocidad_kmh, 3);
    if (r->hay_estado) {
        poner(&e, ",\"estado\":\"%s\",\"prefallo\":\"%s\",\"invalidez\":%u", radar_texto_estado(r->estado),
              radar_texto_prefallo(r->prefallo), (unsigned)r->invalidez);
    } else {
        poner(&e, ",\"estado\":null,\"prefallo\":null,\"invalidez\":null");
    }
    poner(&e, ",\"pistas\":[");
    radar_pista_t pistas[RADAR_N_BLOQUES * RADAR_PISTAS];
    int np = radar_pistas(r, ahora, RADAR_MAX_EDAD_S, min_v_no_validas, pistas,
                          RADAR_N_BLOQUES * RADAR_PISTAS);
    for (int k = 0; k < np; k++) {
        const radar_pista_t *p = &pistas[k];
        double x = p->distancia, y = p->lateral;
        poner(&e, "%s{\"i\":%u,\"x\":", k ? "," : "", (unsigned)p->indice);
        poner_numero(&e, x, 2);
        poner(&e, ",\"y\":");
        poner_numero(&e, y, 2);
        poner(&e, ",\"v\":");
        poner_numero(&e, p->velocidad, 2);
        if (p->hay_aceleracion) {
            poner(&e, ",\"a\":%d", (int)p->aceleracion);
        } else {
            poner(&e, ",\"a\":null");
        }
        poner(&e, ",\"p\":%u,\"n\":%u,\"ok\":%s,\"r\":", (unsigned)p->puntuacion, (unsigned)p->nueva,
              p->op ? "true" : "false");
        poner_numero(&e, hypot(x, y), 2);
        poner(&e, ",\"ang\":");
        poner_numero(&e, atan2(y, x) * RAD_A_GRADOS, 1);
        poner(&e, "}");
    }
    poner(&e, "]");
    if (!isnan(bateria_v)) {
        poner(&e, ",\"bateria\":");
        poner_numero(&e, bateria_v, 2);
    }
    poner(&e, "}");
    if (e.lleno) {
        buf[0] = 0;
        return 0;
    }
    return e.len;
}
