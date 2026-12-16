/*
 * Diagnóstico UDS del radar, solo lectura (ver uds_radar.h). Misma lógica que IsoTpExtendido y leer_dtc
 * de radar_toyota/diagnostico.py.
 */
#include "uds_radar.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

uds_config_t uds_config_radar(void)
{
    uds_config_t c = {UDS_ID_PETICION, UDS_ID_RESPUESTA, UDS_SUBDIRECCION, 0x00, UDS_TIMEOUT_MS};
    return c;
}

static bool enviar(const uds_canal_t *canal, const uds_config_t *cfg, const uint8_t *carga, uint8_t n)
{
    trama_can_t t = {.id = cfg->id_tx, .len = 8};
    memset(t.datos, cfg->relleno, sizeof(t.datos));
    t.datos[0] = cfg->subdireccion;
    memcpy(t.datos + 1, carga, n);
    return canal->enviar(canal->ctx, &t);
}

/* Espera hasta el instante `limite` una trama de respuesta con nuestra subdirección. */
static bool recibir_trama(const uds_canal_t *canal, const uds_config_t *cfg, uint32_t limite, trama_can_t *t)
{
    for (;;) {
        int32_t restante = (int32_t)(limite - canal->ahora_ms(canal->ctx));
        if (restante <= 0) {
            return false;
        }
        if (!canal->recibir(canal->ctx, t, (uint32_t)restante)) {
            return false;
        }
        if (t->id == cfg->id_rx && t->len >= 2 && t->datos[0] == cfg->subdireccion) {
            return true;
        }
    }
}

uds_resultado_t uds_peticion(const uds_canal_t *canal, const uds_config_t *cfg, const uint8_t *datos,
                             uint8_t n, uint8_t *resp, size_t max, size_t *n_resp)
{
    *n_resp = 0;
    if (n > 6) {
        return UDS_ERROR_PETICION;  /* solo peticiones de una trama */
    }
    if (canal->vaciar) {
        canal->vaciar(canal->ctx);
    }
    uint8_t sf[7];
    sf[0] = n;
    memcpy(sf + 1, datos, n);
    if (!enviar(canal, cfg, sf, (uint8_t)(n + 1))) {
        return UDS_ERROR_PETICION;
    }
    uint32_t limite = canal->ahora_ms(canal->ctx) + cfg->timeout_ms;
    trama_can_t t;
    for (;;) {
        if (!recibir_trama(canal, cfg, limite, &t)) {
            return UDS_SIN_RESPUESTA;
        }
        uint8_t tipo = t.datos[1] >> 4;
        if (tipo == 0) {  /* trama única */
            size_t k = t.datos[1] & 0x0F;
            if (k > (size_t)(t.len - 2)) {
                k = (size_t)(t.len - 2);
            }
            if (k >= 3 && t.datos[2] == 0x7F && t.datos[4] == 0x78) {
                limite = canal->ahora_ms(canal->ctx) + UDS_PENDIENTE_MS;  /* el radar pide más tiempo */
                continue;
            }
            if (k > max) {
                k = max;
            }
            memcpy(resp, t.datos + 2, k);
            *n_resp = k;
            return UDS_OK;
        }
        if (tipo == 1) {  /* primera trama de una respuesta larga */
            size_t total = ((size_t)(t.datos[1] & 0x0F) << 8) | t.datos[2];
            size_t len = 0;
            for (int i = 3; i < t.len && len < max; i++) {
                resp[len++] = t.datos[i];
            }
            static const uint8_t control_flujo[3] = {0x30, 0x00, 0x00};  /* todo seguido, sin pausa */
            enviar(canal, cfg, control_flujo, sizeof(control_flujo));
            uint8_t esperado = 1;
            limite = canal->ahora_ms(canal->ctx) + cfg->timeout_ms;
            while (len < total) {
                if (!recibir_trama(canal, cfg, limite, &t)) {
                    *n_resp = len;
                    return UDS_INCOMPLETA;
                }
                if (t.datos[1] >> 4 != 2) {
                    continue;
                }
                if ((t.datos[1] & 0x0F) != esperado) {
                    *n_resp = len;
                    return UDS_INCOMPLETA;
                }
                for (int i = 2; i < t.len && len < max; i++) {
                    resp[len++] = t.datos[i];
                }
                if (len >= max) {
                    break;
                }
                esperado = (esperado + 1) & 0x0F;
                limite = canal->ahora_ms(canal->ctx) + cfg->timeout_ms;
            }
            *n_resp = len < total ? len : total;
            return UDS_OK;
        }
    }
}

void uds_texto_dtc(uint8_t b0, uint8_t b1, uint8_t b2, char codigo[8])
{
    snprintf(codigo, 8, "%c%u%X%02X%02X", "PCBU"[b0 >> 6], (b0 >> 4) & 3, b0 & 0xF, b1, b2);
}

void uds_texto_estado_dtc(uint8_t estado, char *buf, size_t n)
{
    static const struct {
        uint8_t bit;
        const char *texto;
    } BITS[] = {{0x01, "falla ahora"}, {0x04, "pendiente"}, {0x08, "confirmado"}, {0x80, "testigo"}};
    size_t len = 0;
    buf[0] = 0;
    for (size_t i = 0; i < sizeof(BITS) / sizeof(BITS[0]); i++) {
        if (estado & BITS[i].bit) {
            int k = snprintf(buf + len, n - len, "%s%s", len ? ", " : "", BITS[i].texto);
            if (k < 0 || (size_t)k >= n - len) {
                return;
            }
            len += (size_t)k;
        }
    }
    if (len == 0) {
        snprintf(buf, n, "histórico");
    }
}

/* Códigos de avería del radar según el manual de taller (RM35UB), como DTC_CONOCIDOS de comun.py. */
static const struct {
    const char *codigo;
    const char *texto;
} DTC_CONOCIDOS[] = {
    {"U010487", "Sin comunicación con la cámara (bus privado) durante 10 s o más"},
    {"U030557", "La información del vehículo no coincide con la que manda la cámara"},
    {"C1A1100", "Eje del haz desalineado"},
    {"C1A8D1C", "Alimentación fuera de rango"},
    {"C1A8C46", "Avería interna: memoria de parámetros o calibración"},
    {"C1A9000", "Avería interna: circuito de ondas milimétricas"},
    {"C1A9100", "Avería interna: acelerómetro"},
};

const char *uds_explicacion_dtc(const char *codigo)
{
    for (size_t i = 0; i < sizeof(DTC_CONOCIDOS) / sizeof(DTC_CONOCIDOS[0]); i++) {
        if (strcmp(codigo, DTC_CONOCIDOS[i].codigo) == 0) {
            return DTC_CONOCIDOS[i].texto;
        }
    }
    return NULL;
}

const char *uds_texto_nrc(uint8_t nrc)
{
    switch (nrc) {
    case 0x10: return "rechazo general";
    case 0x11: return "servicio no soportado";
    case 0x12: return "subfunción no soportada";
    case 0x13: return "longitud incorrecta";
    case 0x14: return "respuesta demasiado larga";
    case 0x22: return "condiciones no correctas";
    case 0x24: return "secuencia incorrecta";
    case 0x31: return "fuera de rango (no existe)";
    case 0x33: return "acceso de seguridad denegado";
    case 0x35: return "clave no válida";
    case 0x72: return "fallo de programación";
    case 0x78: return "respuesta pendiente";
    case 0x7E: return "subfunción no soportada en esta sesión";
    case 0x7F: return "servicio no soportado en esta sesión";
    default: return NULL;
    }
}

int uds_dtc_de_respuesta(const uint8_t *resp, size_t n, uds_dtc_t *dtc, int max)
{
    if (n < 1 || resp[0] != 0x59) {
        return -1;
    }
    int k = 0;
    for (size_t i = 3; i + 4 <= n && k < max; i += 4) {  /* tras 59 02 <máscara>: grupos de 3 bytes + estado */
        uds_texto_dtc(resp[i], resp[i + 1], resp[i + 2], dtc[k].codigo);
        dtc[k].estado = resp[i + 3];
        k++;
    }
    return k;
}

/* --- informe en JSON --- */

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

/* Texto de una respuesta que no es la esperada, para el campo de error. */
static void describir_fallo(char *buf, size_t n, uds_resultado_t res, const uint8_t *resp, size_t nr)
{
    if (res == UDS_SIN_RESPUESTA) {
        snprintf(buf, n, "sin respuesta");
    } else if (res == UDS_INCOMPLETA) {
        snprintf(buf, n, "respuesta incompleta");
    } else if (res == UDS_ERROR_PETICION) {
        snprintf(buf, n, "no se pudo enviar la petición");
    } else if (nr >= 3 && resp[0] == 0x7F) {
        const char *t = uds_texto_nrc(resp[2]);
        if (t) {
            snprintf(buf, n, "respuesta negativa: %s", t);
        } else {
            snprintf(buf, n, "respuesta negativa: 0x%02x", resp[2]);
        }
    } else {
        size_t len = (size_t)snprintf(buf, n, "respuesta inesperada:");
        for (size_t i = 0; i < nr && len + 4 < n; i++) {
            len += (size_t)snprintf(buf + len, n - len, " %02x", resp[i]);
        }
    }
}

size_t uds_informe_json(const uds_canal_t *canal, char *buf, size_t n)
{
    if (n == 0) {
        return 0;
    }
    escritor_t e = {buf, n, 0, false};
    uds_config_t cfg = uds_config_radar();
    uint8_t resp[UDS_MAX_RESPUESTA];
    size_t nr;
    char error[96];

    static const uint8_t TESTER_PRESENT[] = {0x3E, 0x00};
    uds_resultado_t res = uds_peticion(canal, &cfg, TESTER_PRESENT, sizeof(TESTER_PRESENT), resp, sizeof(resp), &nr);
    if (res != UDS_OK) {
        poner(&e, "{\"responde\":false}");
        return e.lleno ? 0 : e.len;
    }
    poner(&e, "{\"responde\":true,\"software\":");

    static const uint8_t LEER_F181[] = {0x22, 0xF1, 0x81};
    res = uds_peticion(canal, &cfg, LEER_F181, sizeof(LEER_F181), resp, sizeof(resp), &nr);
    if (res == UDS_OK && nr >= 3 && resp[0] == 0x62 && resp[1] == 0xF1 && resp[2] == 0x81) {
        poner(&e, "\"");
        for (size_t i = 3; i < nr; i++) {  /* solo lo imprimible: 01 38 38 32 ... 00 -> 8821F3301200 */
            if (resp[i] >= 0x20 && resp[i] < 0x7F && resp[i] != '"' && resp[i] != '\\') {
                poner(&e, "%c", resp[i]);
            }
        }
        poner(&e, "\"");
    } else {
        poner(&e, "null");
    }

    static const uint8_t LEER_DTC[] = {0x19, 0x02, 0xFF};
    res = uds_peticion(canal, &cfg, LEER_DTC, sizeof(LEER_DTC), resp, sizeof(resp), &nr);
    uds_dtc_t dtc[UDS_MAX_DTC];
    int nd = res == UDS_OK ? uds_dtc_de_respuesta(resp, nr, dtc, UDS_MAX_DTC) : -1;
    poner(&e, ",\"dtc\":[");
    for (int i = 0; i < nd; i++) {
        char texto[64];
        uds_texto_estado_dtc(dtc[i].estado, texto, sizeof(texto));
        const char *explicacion = uds_explicacion_dtc(dtc[i].codigo);
        poner(&e, "%s{\"codigo\":\"%s\",\"estado\":%u,\"texto\":\"%s\",\"explicacion\":", i ? "," : "",
              dtc[i].codigo, (unsigned)dtc[i].estado, texto);
        if (explicacion) {
            poner(&e, "\"%s\"}", explicacion);
        } else {
            poner(&e, "null}");
        }
    }
    poner(&e, "]");
    if (nd < 0) {
        describir_fallo(error, sizeof(error), res, resp, nr);
        poner(&e, ",\"error_dtc\":\"%s\"}", error);
    } else {
        poner(&e, ",\"error_dtc\":null}");
    }
    if (e.lleno) {
        buf[0] = 0;
        return 0;
    }
    return e.len;
}
