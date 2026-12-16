# Lógica del protocolo en C portable (sin nada de ESP-IDF): se prueba en el PC con pruebas_pc/probar.py.
idf_component_register(SRCS "camara_emulada.c" "decodificador_radar.c" "uds_radar.c"
                       INCLUDE_DIRS "include")
