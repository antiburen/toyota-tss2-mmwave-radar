/*
 * Modo demostración (ver demo.h). La grabación (demo_radar.bin) la saca herramientas/hacer_demo.py de un
 * candump: "RDM1", número de tramas (u32) y, por trama, ms desde la anterior (u16), id (u16), longitud (u8) y datos.
 */
#include "demo.h"

#include <string.h>

#include "bus_can.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "demo";

extern const uint8_t demo_inicio[] asm("_binary_demo_radar_bin_start");
extern const uint8_t demo_fin[] asm("_binary_demo_radar_bin_end");

static void tarea_demo(void *arg)
{
    uint32_t n;
    memcpy(&n, demo_inicio + 4, sizeof(n));
    for (uint32_t vuelta = 1;; vuelta++) {
        const uint8_t *p = demo_inicio + 8;
        int64_t t0 = esp_timer_get_time();
        int64_t acumulado_ms = 0;
        uint32_t sin_sitio = 0;
        for (uint32_t i = 0; i < n && p + 5 <= demo_fin; i++) {
            uint16_t dt, id;
            memcpy(&dt, p, 2);
            memcpy(&id, p + 2, 2);
            trama_can_t t = {.id = id, .len = p[4] > 8 ? 8 : p[4]};
            memcpy(t.datos, p + 5, t.len);
            p += 5 + p[4];
            acumulado_ms += dt;
            int64_t espera_us = t0 + acumulado_ms * 1000 - esp_timer_get_time();
            if (espera_us >= 1000) {
                vTaskDelay(pdMS_TO_TICKS(espera_us / 1000));
            }
            for (int intento = 0; !bus_privado_enviar(&t) && intento < 5; intento++) {
                sin_sitio++;
                vTaskDelay(1);
            }
        }
        ESP_LOGI(TAG, "vuelta %lu de la grabación terminada (%lu tramas, %lu reintentos por cola llena)",
                 (unsigned long)vuelta, (unsigned long)n, (unsigned long)sin_sitio);
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

void demo_iniciar(void)
{
    if (demo_fin - demo_inicio < 8 || memcmp(demo_inicio, "RDM1", 4) != 0) {
        ESP_LOGE(TAG, "demo_radar.bin no es una grabación válida");
        return;
    }
    ESP_LOGW(TAG, "MODO DEMOSTRACIÓN: los datos son una grabación del 2026-11-06, no el radar");
    xTaskCreate(tarea_demo, "demo", 3072, NULL, 10, NULL);
}
