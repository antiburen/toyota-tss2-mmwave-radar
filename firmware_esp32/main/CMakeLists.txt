# La pantalla es la misma de la Raspberry (radar_toyota/pantalla.html), embebida tal cual en el firmware.
# demo_radar.bin es la grabación del modo demostración (herramientas/hacer_demo.py).
idf_component_register(
    SRCS "main.c" "bus_can.c" "datos_radar.c" "servidor_web.c" "red_wifi.c" "bateria.c" "motor.c" "demo.c"
    INCLUDE_DIRS "."
    REQUIRES protocolo_radar esp_driver_twai esp_driver_gpio esp_http_server esp_wifi esp_netif esp_event
             nvs_flash esp_adc esp_timer
    EMBED_FILES "${CMAKE_CURRENT_LIST_DIR}/../../radar_toyota/pantalla.html" "demo_radar.bin")
