/*
 * Giro: de momento solo la seguridad del arranque. El control del motor paso a paso (TMC2209) y del servo queda
 * para cuando se decida el hardware del giro (ver radar_toyota/LEEME.md, «Próximos pasos» 4); los pines están en
 * pines.h.
 */
#pragma once

#include <stdbool.h>

/* Lo primero al arrancar: EN del TMC2209 a 1 (driver desactivado), STEP y DIR a 0, servo sin pulsos. */
void motor_seguro_al_arrancar(void);

/* Estado del interruptor de origen (true = pulsado, a masa). */
bool motor_fin_de_carrera(void);
