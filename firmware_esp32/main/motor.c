/*
 * Seguridad del giro al arrancar (ver motor.h).
 *
 * EN (GPIO15) queda al aire desde el reset hasta que alguien lo configura (revisión de la placa, duda 6): con el
 * driver habilitado, las bobinas podrían recibir corriente de reposo. El gancho del bootloader
 * (bootloader_components/motor_seguro) ya lo pone a 1 unos milisegundos después del reset; aquí se vuelve a
 * hacer por si el bootloader es otro, poniendo el nivel antes de activar la salida para que no haya un pico a 0.
 */
#include "motor.h"

#include "driver/gpio.h"
#include "pines.h"

void motor_seguro_al_arrancar(void)
{
    gpio_set_level(PIN_TMC_EN, 1);
    gpio_set_level(PIN_TMC_STEP, 0);
    gpio_set_level(PIN_TMC_DIR, 0);
    gpio_config_t salidas = {
        .pin_bit_mask = (1ULL << PIN_TMC_EN) | (1ULL << PIN_TMC_STEP) | (1ULL << PIN_TMC_DIR),
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config(&salidas);
    gpio_set_level(PIN_TMC_EN, 1);

    /* El servo, sin pulsos (entrada sin pull: el servo se queda quieto donde esté). */
    gpio_config_t servo = {.pin_bit_mask = 1ULL << PIN_SERVO, .mode = GPIO_MODE_INPUT};
    gpio_config(&servo);

    /* Fin de carrera: entrada; el pull-up de 10 k ya está en la placa. */
    gpio_config_t fin = {.pin_bit_mask = 1ULL << PIN_FIN_CARRERA, .mode = GPIO_MODE_INPUT};
    gpio_config(&fin);
}

bool motor_fin_de_carrera(void)
{
    return gpio_get_level(PIN_FIN_CARRERA) == 0;
}
