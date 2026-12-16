/*
 * Estado del radar compartido entre tareas (ver datos_radar.h).
 */
#include "datos_radar.h"

#include <math.h>
#include <string.h>
#include <sys/time.h>

#include "bateria.h"
#include "decodificador_radar.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

static const char *TAG = "datos";

static SemaphoreHandle_t cerrojo;       /* radar y velocidad */
static radar_t radar;
static double velocidad;

static SemaphoreHandle_t cerrojo_foto;  /* la última foto */
static char foto[RADAR_JSON_MAX];
static size_t foto_len;
static volatile uint32_t foto_numero;
static volatile int foto_pistas;

static TaskHandle_t tarea;

double reloj_s(void)
{
    return esp_timer_get_time() / 1e6;
}

double marca_t(void)
{
    struct timeval tv;
    gettimeofday(&tv, NULL);
    if (tv.tv_sec > 1735689600) {  /* posterior a 2025: la hora ya viene de NTP */
        return tv.tv_sec + tv.tv_usec / 1e6;
    }
    return reloj_s();
}

void datos_radar_trama(uint32_t id, const uint8_t *datos, uint8_t len, int64_t t_us)
{
    xSemaphoreTake(cerrojo, portMAX_DELAY);
    bool ciclo = radar_procesar(&radar, id, datos, len, t_us / 1e6);
    xSemaphoreGive(cerrojo);
    if (ciclo) {
        xTaskNotifyGive(tarea);
    }
}

void datos_radar_poner_velocidad(double kmh)
{
    xSemaphoreTake(cerrojo, portMAX_DELAY);
    velocidad = kmh;
    xSemaphoreGive(cerrojo);
}

double datos_radar_velocidad(void)
{
    xSemaphoreTake(cerrojo, portMAX_DELAY);
    double v = velocidad;
    xSemaphoreGive(cerrojo);
    return v;
}

uint32_t datos_radar_ciclos(void)
{
    xSemaphoreTake(cerrojo, portMAX_DELAY);
    uint32_t c = radar.ciclo;
    xSemaphoreGive(cerrojo);
    return c;
}

int datos_radar_pistas_ultima_foto(void)
{
    return foto_pistas;
}

/* Saca una foto por cada ciclo completo o cada 0,5 s, como el bucle de /datos de pantalla.py. */
static void tarea_fotos(void *arg)
{
    static radar_t copia;
    static char json[RADAR_JSON_MAX];
    for (;;) {
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(500));
        xSemaphoreTake(cerrojo, portMAX_DELAY);
        copia = radar;
        double v = velocidad;
        xSemaphoreGive(cerrojo);
        size_t len = radar_json(&copia, reloj_s(), marca_t(), v, bateria_tension(), RADAR_MIN_V_NO_VALIDA,
                                json, sizeof(json));
        if (len == 0) {
            ESP_LOGW(TAG, "la foto no cabe en %d bytes", (int)sizeof(json));
            continue;
        }
        int pistas = 0;
        for (const char *p = json; (p = strstr(p, "{\"i\":")) != NULL; p++) {
            pistas++;
        }
        xSemaphoreTake(cerrojo_foto, portMAX_DELAY);
        memcpy(foto, json, len + 1);
        foto_len = len;
        foto_numero++;
        foto_pistas = pistas;
        xSemaphoreGive(cerrojo_foto);
    }
}

uint32_t datos_radar_foto(uint32_t vista, char *buf, size_t n, size_t *len, uint32_t espera_ms)
{
    *len = 0;
    for (uint32_t esperado = 0; foto_numero == vista && esperado < espera_ms; esperado += 5) {
        vTaskDelay(pdMS_TO_TICKS(5));
    }
    xSemaphoreTake(cerrojo_foto, portMAX_DELAY);
    uint32_t numero = foto_numero;
    if (numero != vista && foto_len < n) {
        memcpy(buf, foto, foto_len + 1);
        *len = foto_len;
    }
    xSemaphoreGive(cerrojo_foto);
    return *len ? numero : vista;
}

void datos_radar_iniciar(double velocidad_inicial)
{
    cerrojo = xSemaphoreCreateMutex();
    cerrojo_foto = xSemaphoreCreateMutex();
    radar_iniciar(&radar);
    velocidad = velocidad_inicial;
    xTaskCreate(tarea_fotos, "fotos", 6144, NULL, 8, &tarea);
}
