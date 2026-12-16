/*
 * Los dos buses CAN (ver bus_can.h), con el driver TWAI nuevo de ESP-IDF (esp_twai, ESP-IDF >= 5.5).
 */
#include "bus_can.h"

#include <stdio.h>
#include <string.h>

#include "datos_radar.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_twai.h"
#include "esp_twai_onchip.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "pines.h"
#include "sdkconfig.h"

static const char *TAG = "can";

#define BITRATE        500000
#define COLA_TX        64   /* tramas esperando a salir (en el bus privado salen ~250/s de la cámara) */
#define N_RANURAS      96   /* más que COLA_TX + 1: el driver guarda el puntero hasta que la trama sale */
#define COLA_RX        256  /* el radar manda ~1300 tramas/s por el bus privado */

typedef struct {
    uint16_t id;
    uint8_t len;
    uint8_t datos[8];
    int64_t t_us;
} trama_rx_t;

typedef struct {
    twai_frame_t marco;
    uint8_t datos[8];
} ranura_tx_t;

typedef struct {
    const char *nombre;
    twai_node_handle_t nodo;
    QueueHandle_t cola;
    SemaphoreHandle_t cerrojo_tx;
    ranura_tx_t ranuras[N_RANURAS];
    uint32_t siguiente;
    bool solo_escucha;
    volatile twai_error_state_t estado;
    int64_t ultima_vigilancia;
    uint32_t recuperaciones;
    /* estadísticas desde el arranque */
    volatile uint32_t tx_ok, tx_mal, tx_sin_sitio, rx, rx_perdidas, bus_off;
    uint32_t antes_tx, antes_rx;  /* para las tasas del registro */
} bus_t;

static bus_t privado = {.nombre = "privado"};
static bus_t coche = {.nombre = "coche"};
static bool modo_demo;

/* Tramas de cámara que vuelven por el bucle interno en modo demostración, para comprobar los periodos. */
static volatile uint32_t camara_vuelta[CAMARA_N_MENSAJES];
static uint32_t camara_vuelta_antes[CAMARA_N_MENSAJES];
static int64_t t_registro_antes;

/* Diagnóstico UDS */
static QueueHandle_t cola_uds;
static SemaphoreHandle_t cerrojo_uds;
static volatile bool uds_activo;

/* Ids vistos en el bus del coche (en el banco, el radar solo manda 0x4FF) */
#define N_IDS_COCHE 16
static struct {
    uint16_t id;
    uint32_t n;
} ids_coche[N_IDS_COCHE];

static const char *texto_estado(twai_error_state_t e)
{
    switch (e) {
    case TWAI_ERROR_ACTIVE: return "activo";
    case TWAI_ERROR_WARNING: return "aviso";
    case TWAI_ERROR_PASSIVE: return "pasivo";
    case TWAI_ERROR_BUS_OFF: return "bus_off";
    default: return "?";
    }
}

/* --- callbacks del driver (en la interrupción) --- */

static bool al_recibir(twai_node_handle_t nodo, const twai_rx_done_event_data_t *e, void *ctx)
{
    bus_t *b = ctx;
    trama_rx_t t;
    twai_frame_t f = {.buffer = t.datos, .buffer_len = sizeof(t.datos)};
    if (twai_node_receive_from_isr(nodo, &f) != ESP_OK || f.header.ide || f.header.rtr) {
        return false;
    }
    t.id = (uint16_t)f.header.id;
    t.len = f.header.dlc > 8 ? 8 : (uint8_t)f.header.dlc;
    t.t_us = esp_timer_get_time();
    BaseType_t despertar = pdFALSE;
    if (xQueueSendFromISR(b->cola, &t, &despertar) == pdTRUE) {
        b->rx++;
    } else {
        b->rx_perdidas++;
    }
    return despertar == pdTRUE;
}

static bool al_enviar(twai_node_handle_t nodo, const twai_tx_done_event_data_t *e, void *ctx)
{
    bus_t *b = ctx;
    if (e->is_tx_success) {
        b->tx_ok++;
    } else {
        b->tx_mal++;
    }
    return false;
}

static bool al_cambiar_estado(twai_node_handle_t nodo, const twai_state_change_event_data_t *e, void *ctx)
{
    bus_t *b = ctx;
    b->estado = e->new_sta;
    if (e->new_sta == TWAI_ERROR_BUS_OFF) {
        b->bus_off++;
    }
    return false;
}

/* --- envío --- */

static bool enviar(bus_t *b, const trama_can_t *t)
{
    if (b->solo_escucha || !b->nodo) {
        return false;
    }
    xSemaphoreTake(b->cerrojo_tx, portMAX_DELAY);
    /* Mirar antes si cabe: si no, el driver escribe un error por trama, y con el radar apagado (nadie confirma
     * las tramas y la cola se llena) serían unas 250 líneas por segundo en el monitor. */
    twai_node_status_t st;
    if (twai_node_get_info(b->nodo, &st, NULL) == ESP_OK &&
        (st.tx_queue_remaining == 0 || st.state == TWAI_ERROR_BUS_OFF)) {
        xSemaphoreGive(b->cerrojo_tx);
        b->tx_sin_sitio++;
        return false;
    }
    ranura_tx_t *r = &b->ranuras[b->siguiente++ % N_RANURAS];
    uint8_t len = t->len > 8 ? 8 : t->len;
    memcpy(r->datos, t->datos, len);
    memset(&r->marco, 0, sizeof(r->marco));
    r->marco.header.id = t->id;
    r->marco.header.dlc = len;
    r->marco.buffer = r->datos;
    r->marco.buffer_len = len;
    esp_err_t err = twai_node_transmit(b->nodo, &r->marco, 0);
    xSemaphoreGive(b->cerrojo_tx);
    if (err != ESP_OK) {
        b->tx_sin_sitio++;  /* cola llena (nadie confirma las tramas) o bus apagado */
        return false;
    }
    return true;
}

bool bus_privado_enviar(const trama_can_t *t)
{
    return enviar(&privado, t);
}

/*
 * Como mucho una vez por segundo: si el bus se ha apagado por errores (bus off), pedir la recuperación
 * (128 x 11 bits recesivos). Se vuelve a pedir cada segundo mientras siga apagado: si el fallo persiste, al
 * recuperarse reintenta la trama pendiente y se vuelve a apagar en milisegundos (probado sin transceptor).
 */
static void vigilar(bus_t *b)
{
    int64_t ahora = esp_timer_get_time();
    if (!b->nodo || ahora - b->ultima_vigilancia < 1000000) {
        return;
    }
    b->ultima_vigilancia = ahora;
    twai_node_status_t st;
    if (twai_node_get_info(b->nodo, &st, NULL) != ESP_OK || st.state != TWAI_ERROR_BUS_OFF) {
        return;
    }
    b->recuperaciones++;
    if (b->recuperaciones <= 3 || b->recuperaciones % 60 == 0) {  /* sin llenar el monitor */
        ESP_LOGW(TAG, "bus %s apagado por errores (%lu veces): recuperando. ¿Transceptor sin alimentar o "
                      "H/L mal puestos?", b->nombre, (unsigned long)b->recuperaciones);
    }
    twai_node_recover(b->nodo);
}

/* --- tareas --- */

/* La cámara emulada: los 15 mensajes con sus periodos, como camara.py. */
static void tarea_camara(void *arg)
{
    camara_t cam;
    camara_iniciar(&cam, datos_radar_velocidad());
    trama_can_t tramas[CAMARA_N_MENSAJES];
    uint32_t siguiente;
    for (;;) {
        cam.velocidad_kmh = datos_radar_velocidad();
        int n = camara_toca(&cam, (uint32_t)(esp_timer_get_time() / 1000), tramas, &siguiente);
        for (int i = 0; i < n; i++) {
            enviar(&privado, &tramas[i]);
        }
        vigilar(&privado);
        int64_t ahora_us = esp_timer_get_time();
        int32_t espera = (int32_t)(siguiente - (uint32_t)(ahora_us / 1000));
        vTaskDelay(espera > 0 ? pdMS_TO_TICKS(espera) : 1);
    }
}

static void tarea_rx_privado(void *arg)
{
    trama_rx_t t;
    for (;;) {
        if (xQueueReceive(privado.cola, &t, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        if (camara_es_suya(t.id)) {  /* solo llega en modo demostración (bucle interno) */
            for (int i = 0; i < CAMARA_N_MENSAJES; i++) {
                if (CAMARA_MENSAJES[i].id == t.id) {
                    camara_vuelta[i]++;
                }
            }
            continue;
        }
        datos_radar_trama(t.id, t.datos, t.len, t.t_us);
    }
}

static void tarea_rx_coche(void *arg)
{
    trama_rx_t t;
    for (;;) {
        if (xQueueReceive(coche.cola, &t, pdMS_TO_TICKS(1000)) == pdTRUE) {
            if (uds_activo) {
                xQueueSend(cola_uds, &t, 0);
            }
            for (int i = 0; i < N_IDS_COCHE; i++) {
                if (ids_coche[i].n == 0 || ids_coche[i].id == t.id) {
                    ids_coche[i].id = t.id;
                    ids_coche[i].n++;
                    break;
                }
            }
        }
        vigilar(&coche);
    }
}

/* --- diagnóstico UDS --- */

static bool uds_enviar(void *ctx, const trama_can_t *t)
{
    return enviar(&coche, t);
}

static bool uds_recibir(void *ctx, trama_can_t *t, uint32_t espera_ms)
{
    trama_rx_t r;
    if (xQueueReceive(cola_uds, &r, pdMS_TO_TICKS(espera_ms) + 1) != pdTRUE) {
        return false;
    }
    t->id = r.id;
    t->len = r.len;
    memcpy(t->datos, r.datos, sizeof(t->datos));
    return true;
}

static uint32_t uds_ahora(void *ctx)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static void uds_vaciar(void *ctx)
{
    xQueueReset(cola_uds);
}

size_t bus_coche_diagnostico_json(char *buf, size_t n)
{
    if (coche.solo_escucha) {
        return (size_t)snprintf(buf, n, "{\"responde\":false,\"error\":\"el bus del coche está en solo escucha "
                                        "(CONFIG_RADAR_BUS_COCHE_SOLO_ESCUCHA)\"}");
    }
    uds_canal_t canal = {uds_enviar, uds_recibir, uds_ahora, uds_vaciar, NULL};
    xSemaphoreTake(cerrojo_uds, portMAX_DELAY);
    uds_activo = true;
    size_t len = uds_informe_json(&canal, buf, n);
    uds_activo = false;
    xSemaphoreGive(cerrojo_uds);
    return len;
}

/* --- arranque --- */

static void iniciar_bus(bus_t *b, int tx, int rx, bool solo_escucha, int8_t reintentos)
{
    b->cola = xQueueCreate(COLA_RX, sizeof(trama_rx_t));
    b->cerrojo_tx = xSemaphoreCreateMutex();
    b->solo_escucha = solo_escucha;
    /* El driver solo conecta RX a la matriz de GPIO, sin poner el pad en función GPIO. En la Waveshare
     * (2026-11-19) GPIO20 leía siempre 0 (dominante) así: el controlador creía el bus ocupado y no transmitía
     * nunca. Configurado antes como entrada GPIO con pull-up, lee bien. */
    if (!modo_demo) {
        gpio_config_t entrada = {.pin_bit_mask = 1ULL << rx, .mode = GPIO_MODE_INPUT,
                                 .pull_up_en = GPIO_PULLUP_ENABLE};
        gpio_config(&entrada);
    }
    twai_onchip_node_config_t cfg = {
        .io_cfg = {.tx = tx, .rx = modo_demo ? tx : rx, .quanta_clk_out = -1, .bus_off_indicator = -1},
        .bit_timing = {.bitrate = BITRATE},  /* punto de muestreo por defecto del driver: 80 % */
        .fail_retry_cnt = reintentos,
        .tx_queue_depth = COLA_TX,
        .flags = {
            .enable_listen_only = solo_escucha,
            /* modo demostración, sin transceptor: TX y RX en el mismo pin, recibe lo suyo y no espera ACK */
            .enable_self_test = modo_demo,
            .enable_loopback = modo_demo,
        },
    };
    if (solo_escucha) {
        cfg.flags.enable_self_test = cfg.flags.enable_loopback = false;
    }
    esp_err_t err = twai_new_node_onchip(&cfg, &b->nodo);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "no se pudo crear el bus %s: %s", b->nombre, esp_err_to_name(err));
        b->nodo = NULL;
        return;
    }
    twai_event_callbacks_t cbs = {
        .on_rx_done = al_recibir,
        .on_tx_done = al_enviar,
        .on_state_change = al_cambiar_estado,
    };
    ESP_ERROR_CHECK(twai_node_register_event_callbacks(b->nodo, &cbs, b));
    ESP_ERROR_CHECK(twai_node_enable(b->nodo));
    b->estado = TWAI_ERROR_ACTIVE;
    /* RX en reposo tiene que leer 1 (recesivo): con 0, el transceptor está sin alimentar o mal conectado */
    int nivel_rx = gpio_get_level(modo_demo ? tx : rx);
    ESP_LOGI(TAG, "bus %s: TX GPIO%d, RX GPIO%d (lee %d), %d kbit/s%s%s", b->nombre, tx, modo_demo ? tx : rx,
             nivel_rx, BITRATE / 1000, solo_escucha ? ", solo escucha" : "",
             modo_demo ? ", bucle interno (demostración)" : "");
}

void bus_can_iniciar(bool demo)
{
    modo_demo = demo;
    cola_uds = xQueueCreate(16, sizeof(trama_rx_t));
    cerrojo_uds = xSemaphoreCreateMutex();
    /* privado: reintentar siempre, como SocketCAN; la cámara pierde el arbitraje contra las ráfagas del radar */
    iniciar_bus(&privado, PIN_CAN_PRIVADO_TX, PIN_CAN_PRIVADO_RX, false, -1);
#if CONFIG_RADAR_BUS_COCHE_SOLO_ESCUCHA
    iniciar_bus(&coche, PIN_CAN_COCHE_TX, PIN_CAN_COCHE_RX, true, 0);
#else
    iniciar_bus(&coche, PIN_CAN_COCHE_TX, PIN_CAN_COCHE_RX, false, 15);
#endif
    t_registro_antes = esp_timer_get_time();
    xTaskCreate(tarea_rx_privado, "rx_privado", 4096, NULL, 11, NULL);
    xTaskCreate(tarea_camara, "camara", 4096, NULL, 12, NULL);
    xTaskCreate(tarea_rx_coche, "rx_coche", 3072, NULL, 6, NULL);
}

static int poner_bus(char *buf, size_t n, const bus_t *b)
{
    twai_node_status_t st = {0};
    if (b->nodo) {
        twai_node_get_info(b->nodo, &st, NULL);
    }
    return snprintf(buf, n, "{\"estado\":\"%s\",\"tx\":%lu,\"tx_fallidas\":%lu,\"tx_sin_sitio\":%lu,\"rx\":%lu,"
                            "\"rx_perdidas\":%lu,\"bus_off\":%lu,\"errores_tx\":%u,\"errores_rx\":%u,"
                            "\"cola_tx_libre\":%lu}",
                    b->nodo ? texto_estado(st.state) : "sin iniciar", (unsigned long)b->tx_ok,
                    (unsigned long)b->tx_mal, (unsigned long)b->tx_sin_sitio, (unsigned long)b->rx,
                    (unsigned long)b->rx_perdidas, (unsigned long)b->bus_off, st.tx_error_count, st.rx_error_count,
                    (unsigned long)st.tx_queue_remaining);
}

size_t bus_can_estado_json(char *buf, size_t n)
{
    size_t len = 0;
    len += (size_t)snprintf(buf + len, n - len, "{\"privado\":");
    len += (size_t)poner_bus(buf + len, n - len, &privado);
    len += (size_t)snprintf(buf + len, n - len, ",\"coche\":");
    len += (size_t)poner_bus(buf + len, n - len, &coche);
    len += (size_t)snprintf(buf + len, n - len, ",\"ids_coche\":{");
    for (int i = 0; i < N_IDS_COCHE && ids_coche[i].n && len < n; i++) {
        len += (size_t)snprintf(buf + len, n - len, "%s\"%03X\":%lu", i ? "," : "", ids_coche[i].id,
                                (unsigned long)ids_coche[i].n);
    }
    if (len < n) {
        len += (size_t)snprintf(buf + len, n - len, "}}");
    }
    return len < n ? len : 0;
}

void bus_can_registrar(void)
{
    int64_t ahora = esp_timer_get_time();
    double s = (ahora - t_registro_antes) / 1e6;
    if (s <= 0) {
        return;
    }
    twai_node_status_t sp = {0}, sc = {0};
    if (privado.nodo) {
        twai_node_get_info(privado.nodo, &sp, NULL);
    }
    if (coche.nodo) {
        twai_node_get_info(coche.nodo, &sc, NULL);
    }
    ESP_LOGI(TAG, "privado %s (errores tx %u rx %u): tx %.0f/s (fallidas %lu, sin sitio %lu), rx %.0f/s "
                  "(perdidas %lu) | coche %s (errores tx %u rx %u): rx %.0f/s",
             texto_estado(sp.state), sp.tx_error_count, sp.rx_error_count, (privado.tx_ok - privado.antes_tx) / s,
             (unsigned long)privado.tx_mal, (unsigned long)privado.tx_sin_sitio, (privado.rx - privado.antes_rx) / s,
             (unsigned long)privado.rx_perdidas, texto_estado(sc.state), sc.tx_error_count, sc.rx_error_count,
             (coche.rx - coche.antes_rx) / s);
    privado.antes_tx = privado.tx_ok;
    privado.antes_rx = privado.rx;
    coche.antes_tx = coche.tx_ok;
    coche.antes_rx = coche.rx;
    if (modo_demo) {
        char linea[200];
        size_t len = 0;
        for (int i = 0; i < CAMARA_N_MENSAJES && len < sizeof(linea); i++) {
            uint32_t v = camara_vuelta[i];
            if (i < 4 || i >= 11) {  /* 0x128, 0x160, 0x161, 0x240, 0x248, 0x130, 0x440, 0x441 */
                len += (size_t)snprintf(linea + len, sizeof(linea) - len, " %03X %.1f", CAMARA_MENSAJES[i].id,
                                        (v - camara_vuelta_antes[i]) / s);
            }
            camara_vuelta_antes[i] = v;
        }
        ESP_LOGI(TAG, "cámara emulada, tramas/s que vuelven por el bucle:%s", linea);
    }
    t_registro_antes = ahora;
}
