/*
 * Tensión de la batería de 12 V con el ADC (GPIO3, divisor 100 k / 22 k después del diodo D1).
 */
#pragma once

void bateria_iniciar(void);

/* Tensión de la batería en V (con la caída del diodo sumada), o NaN si no hay batería o no se pudo medir. */
double bateria_tension(void);

/* Lo que mide el pin, en mV, sin corregir (para calibrar y para /estado). -1 si no hay medida. */
int bateria_mv_pin(void);
