# Firmware del ESP32-C6 de la placa portadora del radar (ver LEEME.md).
cmake_minimum_required(VERSION 3.22)

# Las contraseñas del wifi van en secretos.defaults, que no se sube a git (ejemplo en secretos.defaults.ejemplo).
# Ojo: los .defaults solo se aplican al crear sdkconfig; si se cambian, borrar sdkconfig y volver a compilar.
set(SDKCONFIG_DEFAULTS "${CMAKE_CURRENT_LIST_DIR}/sdkconfig.defaults")
if(EXISTS "${CMAKE_CURRENT_LIST_DIR}/secretos.defaults")
    list(APPEND SDKCONFIG_DEFAULTS "${CMAKE_CURRENT_LIST_DIR}/secretos.defaults")
endif()
# Modo demostración en su propia carpeta, sin tocar la compilación normal:
#   idf.py -B build_demo -D SDKCONFIG=build_demo/sdkconfig -D DEMO=1 build
if(DEMO)
    list(APPEND SDKCONFIG_DEFAULTS "${CMAKE_CURRENT_LIST_DIR}/sdkconfig.demo")
endif()

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(radar_esp32)
