/*
 * Firmware del ESP32-C6 de la placa portadora del radar Toyota TSS2 (Denso 88210-33120).
 *
 * Hace lo mismo que la Raspberry con pantalla.py: emula la cámara en el bus privado para que el radar mida,
 * decodifica sus pistas y las sirve en la misma pantalla web, por su propio wifi. Ver ../LEEME.md.
 */
#include <stdio.h>

#include "bateria.h"
#include "bus_can.h"
#include "datos_radar.h"
#include "demo.h"
#include "esp_log.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "motor.h"
#include "nvs_flash.h"
#include "red_wifi.h"
#include "sdkconfig.h"
#include "servidor_web.h"

static const char *TAG = "radar";

#if CONFIG_RADAR_DEMO
#define DEMO true
#else
#define DEMO false
#endif

void app_main(void)
{
    /* Lo primero: el driver del motor desactivado (EN del TMC2209 a 1). */
    motor_seguro_al_arrancar();

    esp_err_t err = nvs_flash_init();  /* lo necesita el wifi */
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    ESP_LOGI(TAG, "radar TSS2 en ESP32-C6%s, velocidad emulada %d km/h", DEMO ? " (MODO DEMOSTRACIÓN)" : "",
             CONFIG_RADAR_VELOCIDAD_INICIAL);
    datos_radar_iniciar(CONFIG_RADAR_VELOCIDAD_INICIAL);
    bateria_iniciar();
    bus_can_iniciar(DEMO);
    if (DEMO) {
        demo_iniciar();
    }
    red_wifi_iniciar();
    servidor_web_iniciar();

    /* Cada 10 s, un resumen por el puerto serie. */
    uint32_t ciclos_antes = 0;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(10000));
        uint32_t ciclos = datos_radar_ciclos();
        double bat = bateria_tension();
        char texto_bat[24];
        if (bat == bat) {  /* no es NaN */
            snprintf(texto_bat, sizeof(texto_bat), "%.2f V", bat);
        } else {
            snprintf(texto_bat, sizeof(texto_bat), "sin medir (pin %d mV)", bateria_mv_pin());
        }
        ESP_LOGI(TAG, "radar: %.1f ciclos/s, %d pistas en la última foto | batería %s | memoria libre %lu",
                 (ciclos - ciclos_antes) / 10.0, datos_radar_pistas_ultima_foto(), texto_bat,
                 (unsigned long)esp_get_free_heap_size());
        ciclos_antes = ciclos;
        bus_can_registrar();
    }
}
