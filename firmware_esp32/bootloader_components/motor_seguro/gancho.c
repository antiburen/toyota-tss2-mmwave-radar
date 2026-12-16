/*
 * Gancho del bootloader: pone EN del TMC2209 a 1 (driver desactivado) unos milisegundos después del reset,
 * en vez de esperar a que arranque el programa (más de 100 ms con el pin al aire). Ver main/motor.c.
 */
#include <stdbool.h>
#include <stdint.h>

#include "esp_rom_gpio.h"
#include "hal/gpio_ll.h"
#include "soc/gpio_sig_map.h"

#define PIN_TMC_EN 15 /* el mismo que PIN_TMC_EN de main/pines.h */

/* Hace que el enlazador meta este fichero en el bootloader (los ganchos son símbolos débiles). */
void bootloader_hooks_include(void)
{
}

static void driver_motor_desactivado(void)
{
    esp_rom_gpio_pad_select_gpio(PIN_TMC_EN);
    gpio_ll_set_level(&GPIO, PIN_TMC_EN, 1);
    esp_rom_gpio_connect_out_signal(PIN_TMC_EN, SIG_GPIO_OUT_IDX, false, false);
    gpio_ll_output_enable(&GPIO, PIN_TMC_EN);
}

/* Lo antes posible; y otra vez tras iniciar el bootloader, por si algo lo hubiera tocado. */
void bootloader_before_init(void)
{
    driver_motor_desactivado();
}

void bootloader_after_init(void)
{
    driver_motor_desactivado();
}
