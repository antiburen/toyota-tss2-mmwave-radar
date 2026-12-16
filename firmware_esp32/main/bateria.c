/*
 * Medida de la batería (ver bateria.h). El divisor de la placa (100 k arriba, 22 k abajo, 100 nF) da 2,9 V a
 * 16 V; con la atenuación de 12 dB el ADC del C6 mide hasta unos 3,1 V. Mide después de D1 y F1, así que se
 * suma la caída del diodo (CONFIG_RADAR_BATERIA_CAIDA_DIODO_MV, unos 0,4 V).
 */
#include "bateria.h"

#include <math.h>

#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pines.h"
#include "sdkconfig.h"

static const char *TAG = "bateria";

static adc_oneshot_unit_handle_t unidad;
static adc_cali_handle_t calibracion;
static adc_channel_t canal;
static volatile int mv_pin = -1;        /* media suavizada de lo que mide el pin */
static volatile float tension = NAN;    /* batería, en V */

static void tarea_bateria(void *arg)
{
    float suave = -1;
    for (;;) {
        int suma = 0, n = 0;
        for (int i = 0; i < 16; i++) {
            int crudo, mv;
            if (adc_oneshot_read(unidad, canal, &crudo) == ESP_OK &&
                adc_cali_raw_to_voltage(calibracion, crudo, &mv) == ESP_OK) {
                suma += mv;
                n++;
            }
        }
        if (n) {
            float mv = (float)suma / n;
            suave = suave < 0 ? mv : suave + 0.2f * (mv - suave);  /* media móvil: unos 1,25 s */
            mv_pin = (int)lroundf(suave);
            float v = suave * (BATERIA_R_ARRIBA + BATERIA_R_ABAJO) / BATERIA_R_ABAJO *
                      CONFIG_RADAR_BATERIA_AJUSTE_PERMIL / 1000.0f / 1000.0f +
                      CONFIG_RADAR_BATERIA_CAIDA_DIODO_MV / 1000.0f;
            tension = v * 1000 < CONFIG_RADAR_BATERIA_MINIMA_MV ? NAN : v;
        }
        vTaskDelay(pdMS_TO_TICKS(250));
    }
}

void bateria_iniciar(void)
{
    adc_unit_t u;
    if (adc_oneshot_io_to_channel(PIN_BATERIA, &u, &canal) != ESP_OK) {
        ESP_LOGE(TAG, "GPIO%d no tiene ADC", PIN_BATERIA);
        return;
    }
    adc_oneshot_unit_init_cfg_t cfg_unidad = {.unit_id = u};
    adc_oneshot_chan_cfg_t cfg_canal = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    adc_cali_curve_fitting_config_t cfg_cali = {
        .unit_id = u, .chan = canal, .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    if (adc_oneshot_new_unit(&cfg_unidad, &unidad) != ESP_OK ||
        adc_oneshot_config_channel(unidad, canal, &cfg_canal) != ESP_OK ||
        adc_cali_create_scheme_curve_fitting(&cfg_cali, &calibracion) != ESP_OK) {
        ESP_LOGE(TAG, "no se pudo preparar el ADC: sin medida de batería");
        return;
    }
    xTaskCreate(tarea_bateria, "bateria", 3072, NULL, 3, NULL);
}

double bateria_tension(void)
{
    return tension;
}

int bateria_mv_pin(void)
{
    return mv_pin;
}
