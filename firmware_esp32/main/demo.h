/*
 * Modo demostración (CONFIG_RADAR_DEMO): hace de radar con 40 s grabados en el campo, en bucle.
 * Las tramas salen por el bus privado en bucle interno y vuelven por el mismo camino que las del radar
 * (interrupción, cola, decodificador), así que se prueba todo menos el transceptor.
 */
#pragma once

void demo_iniciar(void);
