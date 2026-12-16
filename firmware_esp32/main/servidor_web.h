/*
 * Servidor web, con las mismas rutas que pantalla.py:
 *   /                  la pantalla (radar_toyota/pantalla.html, embebida en el firmware)
 *   /datos             flujo de datos en vivo (Server-Sent Events, un JSON por ciclo del radar, 20 Hz)
 *   /velocidad?v=5     cambia la velocidad que la cámara emulada le dice al radar
 * y dos más del ESP32:
 *   /dtc               diagnóstico UDS de solo lectura por el bus del coche (software y códigos de avería)
 *   /estado            estado del firmware: buses, wifi, batería, memoria
 */
#pragma once

void servidor_web_iniciar(void);
