/*
 * Banco de pruebas en el PC de la biblioteca protocolo_radar (la misma que va en el ESP32).
 * Lo compila y lo usa probar.py; cada orden escribe por la salida estándar lo que luego se compara
 * con los scripts de la Raspberry (camara.py, comun.py, pantalla.py) y con las grabaciones.
 *
 *   herramienta_pc camara VELOCIDAD MS        tramas del planificador, de 0 a MS ms: "ms id datos"
 *   herramienta_pc secuencia ID N              N tramas seguidas de un mensaje de la cámara
 *   herramienta_pc trama161 V1 V2 ...          la trama 0x161 de cada velocidad
 *   herramienta_pc decodificar MOMENTOS MIN_V  lee un candump -L por la entrada y escribe el JSON de /datos en
 *                                              cada instante del fichero MOMENTOS (uno por línea, en s)
 *   herramienta_pc redondeo                    lee "valor decimales" por la entrada y escribe el número
 *   herramienta_pc uds ESCENARIO               diagnóstico contra un radar simulado (normal, pendiente,
 *                                              desordenada, mudo)
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "camara_emulada.h"
#include "decodificador_radar.h"
#include "uds_radar.h"

/* Un double escrito como sus 64 bits en hexadecimal: así llega exacto, sin depender de cómo redondee scanf. */
static bool leer_double_exacto(FILE *f, double *v)
{
    unsigned long long bits;
    if (fscanf(f, "%llx", &bits) != 1) {
        return false;
    }
    uint64_t b = bits;
    memcpy(v, &b, sizeof(*v));
    return true;
}

static void imprimir_datos(const uint8_t *d, int n)
{
    for (int i = 0; i < n; i++) {
        printf("%02X", d[i]);
    }
}

static int orden_camara(double velocidad, unsigned long hasta_ms)
{
    camara_t c;
    camara_iniciar(&c, velocidad);
    trama_can_t tramas[CAMARA_N_MENSAJES];
    uint32_t ahora = 0, siguiente;
    while (ahora <= hasta_ms) {
        int n = camara_toca(&c, ahora, tramas, &siguiente);
        for (int i = 0; i < n; i++) {
            printf("%lu %03X ", (unsigned long)ahora, tramas[i].id);
            imprimir_datos(tramas[i].datos, tramas[i].len);
            printf("\n");
        }
        ahora = siguiente;
    }
    return 0;
}

static int orden_secuencia(unsigned id, int n)
{
    camara_t c;
    camara_iniciar(&c, 0);
    for (int i = 0; i < n; i++) {
        uint8_t d[8];
        int len = camara_trama(&c, (uint16_t)id, d);
        imprimir_datos(d, len);
        printf("\n");
    }
    return 0;
}

static int orden_trama161(int argc, char **argv)
{
    for (int i = 0; i < argc; i++) {
        uint8_t d[8];
        int len = camara_trama_161(strtod(argv[i], NULL), 0, d);
        imprimir_datos(d, len);
        printf("\n");
    }
    return 0;
}

/* Una línea de candump -L: "(1793962467.059541) can1 188#EA0F2201A000105D" */
static int leer_linea_candump(const char *l, double *t, char *canal, uint32_t *id, uint8_t *d, uint8_t *len)
{
    char trama[64];
    if (sscanf(l, " (%lf) %15s %63s", t, canal, trama) != 3) {
        return 0;
    }
    char *alm = strchr(trama, '#');
    if (!alm) {
        return 0;
    }
    *alm = 0;
    *id = (uint32_t)strtoul(trama, NULL, 16);
    const char *h = alm + 1;
    size_t nh = strlen(h);
    *len = 0;
    for (size_t i = 0; i + 2 <= nh && *len < 8; i += 2) {
        unsigned v;
        if (sscanf(h + i, "%2x", &v) != 1) {
            return 0;
        }
        d[(*len)++] = (uint8_t)v;
    }
    return 1;
}

static int orden_decodificar(const char *ruta_momentos, double min_v)
{
    FILE *fm = fopen(ruta_momentos, "r");
    if (!fm) {
        perror(ruta_momentos);
        return 1;
    }
    size_t cap = 1024, nm = 0;
    double *momentos = malloc(cap * sizeof(double));
    double m;
    while (leer_double_exacto(fm, &m)) {
        if (nm == cap) {
            cap *= 2;
            momentos = realloc(momentos, cap * sizeof(double));
        }
        momentos[nm++] = m;
    }
    fclose(fm);

    static radar_t r;
    radar_iniciar(&r);
    double velocidad = 0;
    size_t k = 0;
    static char json[RADAR_JSON_MAX];
    char linea[256];
    while (k < nm && fgets(linea, sizeof(linea), stdin)) {
        double t;
        char canal[16];
        uint32_t id;
        uint8_t d[8], len;
        if (!leer_linea_candump(linea, &t, canal, &id, d, &len) || strcmp(canal, "can1") != 0) {
            continue;
        }
        while (k < nm && t > momentos[k]) {  /* la foto de ese instante: con todo lo recibido hasta entonces */
            radar_json(&r, momentos[k], momentos[k], velocidad, NAN, min_v, json, sizeof(json));
            printf("%s\n", json);
            k++;
        }
        if (camara_es_suya(id)) {  /* la cámara emulada: solo interesa la velocidad que se le dice al radar */
            if (id == 0x161 && len >= 3) {
                velocidad = ((d[1] << 8) | d[2]) / 256.0 - 30;
            }
            continue;
        }
        radar_procesar(&r, id, d, len, t);
    }
    for (; k < nm; k++) {  /* el candump se acabó antes que la grabación: probar.py no compara estos */
        radar_json(&r, momentos[k], momentos[k], velocidad, NAN, min_v, json, sizeof(json));
        printf("%s\n", json);
    }
    free(momentos);
    return 0;
}

static int orden_redondeo(void)
{
    double v;
    int dec;
    char buf[64];
    while (leer_double_exacto(stdin, &v) && scanf("%d", &dec) == 1) {
        radar_formatear_redondeado(buf, sizeof(buf), v, dec);
        printf("%s\n", buf);
    }
    return 0;
}

/* --- radar simulado para el diagnóstico UDS --- */

typedef struct {
    const char *escenario;
    uint32_t reloj_ms;
    trama_can_t cola[64];
    int ini, fin;
    /* respuesta larga pendiente de mandar tras el control de flujo */
    uint8_t larga[64];
    int n_larga, enviado_larga, secuencia;
} radar_simulado_t;

static void encolar(radar_simulado_t *s, const uint8_t *d)
{
    trama_can_t *t = &s->cola[s->fin++ % 64];
    t->id = UDS_ID_RESPUESTA;
    t->len = 8;
    memcpy(t->datos, d, 8);
}

static void responder(radar_simulado_t *s, const uint8_t *resp, int n)
{
    uint8_t d[8] = {0};
    d[0] = UDS_SUBDIRECCION;
    if (n <= 6) {
        d[1] = (uint8_t)n;
        memcpy(d + 2, resp, (size_t)n);
        encolar(s, d);
        return;
    }
    d[1] = (uint8_t)(0x10 | (n >> 8));
    d[2] = (uint8_t)n;
    memcpy(d + 3, resp, 5);
    encolar(s, d);
    memcpy(s->larga, resp, (size_t)n);
    s->n_larga = n;
    s->enviado_larga = 5;
    s->secuencia = 1;
}

static bool sim_enviar(void *ctx, const trama_can_t *t)
{
    radar_simulado_t *s = ctx;
    if (strcmp(s->escenario, "mudo") == 0 || t->id != UDS_ID_PETICION || t->datos[0] != UDS_SUBDIRECCION) {
        return true;
    }
    const uint8_t *p = t->datos + 1;
    if (p[0] == 0x30) {  /* control de flujo: manda el resto de la respuesta larga */
        while (s->enviado_larga < s->n_larga) {
            uint8_t d[8] = {0};
            d[0] = UDS_SUBDIRECCION;
            int sec = s->secuencia;
            if (strcmp(s->escenario, "desordenada") == 0 && sec == 2) {
                sec = 3;
            }
            d[1] = (uint8_t)(0x20 | (sec & 0x0F));
            int k = s->n_larga - s->enviado_larga < 6 ? s->n_larga - s->enviado_larga : 6;
            memcpy(d + 2, s->larga + s->enviado_larga, (size_t)k);
            encolar(s, d);
            s->enviado_larga += k;
            s->secuencia++;
        }
        return true;
    }
    int n = p[0] & 0x0F;
    const uint8_t *q = p + 1;
    if (n == 2 && q[0] == 0x3E) {
        static const uint8_t r[] = {0x7E, 0x00};
        responder(s, r, sizeof(r));
    } else if (n == 3 && q[0] == 0x22 && q[1] == 0xF1 && q[2] == 0x81) {
        if (strcmp(s->escenario, "pendiente") == 0) {
            static const uint8_t espera[] = {0x7F, 0x22, 0x78};
            responder(s, espera, sizeof(espera));
        }
        static const uint8_t r[] = {0x62, 0xF1, 0x81, 0x01, 0x38, 0x38, 0x32, 0x31, 0x46, 0x33, 0x33,
                                    0x30, 0x31, 0x32, 0x30, 0x30, 0x00, 0x00, 0x00, 0x00};
        responder(s, r, sizeof(r));
    } else if (n == 3 && q[0] == 0x19 && q[1] == 0x02) {
        /* lo que contestó el radar el 2026-11-06 (registros/campo_20261106/diagnostico_20261106_104054.txt) */
        static const uint8_t r[] = {0x59, 0x02, 0xFF, 0x5A, 0x11, 0x00, 0x10, 0xC1, 0x04, 0x87, 0x28,
                                    0xC3, 0x05, 0x57, 0x20};
        responder(s, r, sizeof(r));
    } else {
        const uint8_t r[] = {0x7F, q[0], 0x11};
        responder(s, r, sizeof(r));
    }
    return true;
}

static bool sim_recibir(void *ctx, trama_can_t *t, uint32_t espera_ms)
{
    radar_simulado_t *s = ctx;
    if (s->ini == s->fin) {
        s->reloj_ms += espera_ms;  /* no llega nada: pasa el tiempo */
        return false;
    }
    *t = s->cola[s->ini++ % 64];
    s->reloj_ms += 1;
    return true;
}

static uint32_t sim_ahora(void *ctx)
{
    return ((radar_simulado_t *)ctx)->reloj_ms;
}

static void sim_vaciar(void *ctx)
{
    radar_simulado_t *s = ctx;
    s->ini = s->fin;
}

static int orden_uds(const char *escenario)
{
    radar_simulado_t s = {.escenario = escenario, .reloj_ms = 1000};
    uds_canal_t canal = {sim_enviar, sim_recibir, sim_ahora, sim_vaciar, &s};
    char json[2048];
    if (!uds_informe_json(&canal, json, sizeof(json))) {
        printf("NO CABE\n");
        return 1;
    }
    printf("%s\n", json);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc >= 4 && strcmp(argv[1], "camara") == 0) {
        return orden_camara(strtod(argv[2], NULL), strtoul(argv[3], NULL, 10));
    }
    if (argc >= 4 && strcmp(argv[1], "secuencia") == 0) {
        return orden_secuencia((unsigned)strtoul(argv[2], NULL, 16), atoi(argv[3]));
    }
    if (argc >= 2 && strcmp(argv[1], "trama161") == 0) {
        return orden_trama161(argc - 2, argv + 2);
    }
    if (argc >= 4 && strcmp(argv[1], "decodificar") == 0) {
        return orden_decodificar(argv[2], strtod(argv[3], NULL));
    }
    if (argc >= 2 && strcmp(argv[1], "redondeo") == 0) {
        return orden_redondeo();
    }
    if (argc >= 3 && strcmp(argv[1], "uds") == 0) {
        return orden_uds(argv[2]);
    }
    fprintf(stderr, "uso: ver el comentario del principio de herramienta_pc.c\n");
    return 2;
}
