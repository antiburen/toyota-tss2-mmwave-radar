# Componente del bootloader: desactiva el driver del motor nada más arrancar (gancho.c).
# Los ganchos del bootloader son símbolos débiles: bootloader_hooks_include() obliga a enlazarlo.
idf_component_register(SRCS "gancho.c")
