/*
 * Servidor web (ver servidor_web.h). /datos usa peticiones asíncronas de esp_http_server: cada navegador tiene
 * su tarea, que manda la última foto de datos_radar en cuanto hay una nueva, así que un navegador lento no frena
 * a los demás ni al resto de rutas.
 */
#include "servidor_web.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bateria.h"
#include "bus_can.h"
#include "datos_radar.h"
#include "decodificador_radar.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/inet.h"
#include "lwip/sockets.h"
#include "red_wifi.h"
#include "sdkconfig.h"

static const char *TAG = "web";

#if CONFIG_RADAR_DEMO
#define MODO "demostracion"
#else
#define MODO "radar"
#endif

extern const uint8_t html_inicio[] asm("_binary_pantalla_html_start");
extern const uint8_t html_fin[] asm("_binary_pantalla_html_end");

static int clientes_sse;  /* se cambia con __atomic_* */

static esp_err_t responder_json(httpd_req_t *req, const char *json, size_t len)
{
    httpd_resp_set_type(req, "application/json");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_send(req, json, (ssize_t)len);
}

/* Quién pide (para ver en el monitor si las peticiones del móvil llegan). */
static void apuntar(httpd_req_t *req, const char *que)
{
    struct sockaddr_storage dir;
    socklen_t n = sizeof(dir);
    char ip[48] = "?";
    if (getpeername(httpd_req_to_sockfd(req), (struct sockaddr *)&dir, &n) == 0) {
        if (dir.ss_family == AF_INET) {
            inet_ntop(AF_INET, &((struct sockaddr_in *)&dir)->sin_addr, ip, sizeof(ip));
        } else if (dir.ss_family == AF_INET6) {
            inet_ntop(AF_INET6, &((struct sockaddr_in6 *)&dir)->sin6_addr, ip, sizeof(ip));
        }
    }
    ESP_LOGI(TAG, "%s %s pedido desde %s", que, req->uri, ip);
}

static esp_err_t ruta_pagina(httpd_req_t *req)
{
    apuntar(req, "página");
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_send(req, (const char *)html_inicio, html_fin - html_inicio);
}

static esp_err_t ruta_velocidad(httpd_req_t *req)
{
    char consulta[64], valor[24];
    char *fin = NULL;
    double v = NAN;
    if (httpd_req_get_url_query_str(req, consulta, sizeof(consulta)) == ESP_OK &&
        httpd_query_key_value(consulta, "v", valor, sizeof(valor)) == ESP_OK) {
        v = strtod(valor, &fin);
    }
    if (fin == NULL || fin == valor || *fin != 0 || !isfinite(v)) {
        httpd_resp_set_status(req, "400 Bad Request");
        httpd_resp_set_type(req, "text/plain; charset=utf-8");
        return httpd_resp_sendstr(req, "usa /velocidad?v=<km/h>");
    }
    v = v < 0 ? 0 : v > 200 ? 200 : v;
    datos_radar_poner_velocidad(v);
    char numero[24], json[48];
    radar_formatear_redondeado(numero, sizeof(numero), v, 3);
    int len = snprintf(json, sizeof(json), "{\"velocidad\": %s}", numero);
    ESP_LOGI(TAG, "velocidad emulada: %s km/h", numero);
    return responder_json(req, json, (size_t)len);
}

/* Un navegador en /datos: le manda cada foto nueva hasta que se va. */
static void tarea_sse(void *arg)
{
    httpd_req_t *req = arg;
    char *buf = malloc(RADAR_JSON_MAX + 8);
    if (buf) {
        httpd_resp_set_type(req, "text/event-stream");
        httpd_resp_set_hdr(req, "Cache-Control", "no-store");
        uint32_t vista = 0;
        if (httpd_resp_send_chunk(req, ": radar\n\n", HTTPD_RESP_USE_STRLEN) == ESP_OK) {
            for (;;) {
                size_t len;
                vista = datos_radar_foto(vista, buf + 6, RADAR_JSON_MAX, &len, 1000);
                if (len == 0) {
                    continue;
                }
                memcpy(buf, "data: ", 6);
                buf[6 + len] = '\n';
                buf[7 + len] = '\n';
                if (httpd_resp_send_chunk(req, buf, (ssize_t)(len + 8)) != ESP_OK) {
                    break;
                }
            }
        }
        free(buf);
    }
    httpd_req_async_handler_complete(req);
    int quedan = __atomic_sub_fetch(&clientes_sse, 1, __ATOMIC_SEQ_CST);
    ESP_LOGI(TAG, "un navegador deja /datos (quedan %d)", quedan);
    vTaskDelete(NULL);
}

static esp_err_t ruta_datos(httpd_req_t *req)
{
    if (__atomic_add_fetch(&clientes_sse, 1, __ATOMIC_SEQ_CST) > CONFIG_RADAR_MAX_CLIENTES_SSE) {
        __atomic_sub_fetch(&clientes_sse, 1, __ATOMIC_SEQ_CST);
        httpd_resp_set_status(req, "503 Service Unavailable");
        httpd_resp_set_type(req, "text/plain; charset=utf-8");
        return httpd_resp_sendstr(req, "demasiados navegadores a la vez");
    }
    httpd_req_t *copia = NULL;
    if (httpd_req_async_handler_begin(req, &copia) != ESP_OK) {
        __atomic_sub_fetch(&clientes_sse, 1, __ATOMIC_SEQ_CST);
        return ESP_FAIL;
    }
    if (xTaskCreate(tarea_sse, "sse", 4096, copia, 5, NULL) != pdPASS) {
        httpd_req_async_handler_complete(copia);
        __atomic_sub_fetch(&clientes_sse, 1, __ATOMIC_SEQ_CST);
        return ESP_FAIL;
    }
    apuntar(req, "flujo");
    ESP_LOGI(TAG, "%d navegador(es) en /datos", clientes_sse);
    return ESP_OK;
}

static esp_err_t ruta_dtc(httpd_req_t *req)
{
#if CONFIG_RADAR_DEMO
    static const char json[] = "{\"responde\":false,\"error\":\"modo demostración: no hay radar\"}";
    return responder_json(req, json, sizeof(json) - 1);
#else
    static char json[2048];  /* una sola petición a la vez: el servidor atiende de una en una */
    ESP_LOGI(TAG, "diagnóstico UDS por el bus del coche");
    size_t len = bus_coche_diagnostico_json(json, sizeof(json));
    return responder_json(req, json, len);
#endif
}

static esp_err_t ruta_estado(httpd_req_t *req)
{
    apuntar(req, "estado");
    static char json[1536];
    char bat[16] = "null", buses[640], wifi[320];
    double v = bateria_tension();
    if (!isnan(v)) {
        radar_formatear_redondeado(bat, sizeof(bat), v, 2);
    }
    if (!bus_can_estado_json(buses, sizeof(buses))) {
        strcpy(buses, "null");
    }
    if (!red_wifi_estado_json(wifi, sizeof(wifi))) {
        strcpy(wifi, "null");
    }
    int len = snprintf(json, sizeof(json),
                       "{\"modo\":\"%s\",\"segundos\":%.1f,\"ciclos\":%lu,\"pistas\":%d,\"velocidad\":%.3f,"
                       "\"bateria\":%s,\"bateria_mv_pin\":%d,\"clientes_sse\":%d,\"memoria_libre\":%lu,"
                       "\"memoria_minima\":%lu,\"buses\":%s,\"wifi\":%s}",
                       MODO, reloj_s(), (unsigned long)datos_radar_ciclos(),
                       datos_radar_pistas_ultima_foto(), datos_radar_velocidad(), bat, bateria_mv_pin(),
                       clientes_sse, (unsigned long)esp_get_free_heap_size(),
                       (unsigned long)esp_get_minimum_free_heap_size(), buses, wifi);
    if (len < 0 || (size_t)len >= sizeof(json)) {
        return httpd_resp_send_500(req);
    }
    return responder_json(req, json, (size_t)len);
}

#if CONFIG_RADAR_DEMO
/*
 * Autoprueba del modo demostración: el ESP32 se pide a sí mismo (127.0.0.1) la página, /velocidad y /datos y lo
 * apunta en el monitor. Así se sabe si el servidor funciona aunque no se pueda abrir desde el móvil.
 */
static void pedir(const char *ruta, int ms)
{
    int s = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in d = {.sin_family = AF_INET, .sin_port = htons(CONFIG_RADAR_PUERTO_WEB)};
    d.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    struct timeval espera = {.tv_sec = 0, .tv_usec = 200000};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &espera, sizeof(espera));
    if (s < 0 || connect(s, (struct sockaddr *)&d, sizeof(d)) != 0) {
        ESP_LOGE(TAG, "autoprueba %s: no conecta", ruta);
        if (s >= 0) {
            close(s);
        }
        return;
    }
    char peticion[128], primera[96] = "", trozo[512];
    int k = snprintf(peticion, sizeof(peticion), "GET %s HTTP/1.1\r\nHost: radar\r\nConnection: close\r\n\r\n", ruta);
    send(s, peticion, k, 0);
    size_t total = 0;
    int eventos = 0;
    int64_t fin = esp_timer_get_time() + ms * 1000LL;
    while (esp_timer_get_time() < fin) {
        int r = recv(s, trozo, sizeof(trozo) - 1, 0);
        if (r == 0) {
            break;  /* el servidor ha cerrado */
        }
        if (r < 0) {
            continue;  /* sin datos en 200 ms */
        }
        trozo[r] = 0;
        if (total == 0) {
            strlcpy(primera, trozo, sizeof(primera));
        }
        total += (size_t)r;
        for (char *p = trozo; (p = strstr(p, "data: ")) != NULL; p += 6) {
            eventos++;
        }
    }
    close(s);
    char *salto = strpbrk(primera, "\r\n");
    if (salto) {
        *salto = 0;
    }
    ESP_LOGI(TAG, "autoprueba %s: «%s», %u bytes, %d eventos en %d ms", ruta, primera, (unsigned)total, eventos, ms);
}

static void tarea_autoprueba(void *arg)
{
    vTaskDelay(pdMS_TO_TICKS(3000));
    pedir("/", 1500);
    pedir("/velocidad?v=0", 1000);
    pedir("/estado", 1000);
    pedir("/datos", 2000);
    vTaskDelete(NULL);
}
#endif

static esp_err_t no_existe(httpd_req_t *req, httpd_err_code_t err)
{
    httpd_resp_set_status(req, "404 Not Found");
    httpd_resp_set_type(req, "text/plain; charset=utf-8");
    httpd_resp_sendstr(req, "no existe");
    return ESP_OK;
}

void servidor_web_iniciar(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.server_port = CONFIG_RADAR_PUERTO_WEB;
    cfg.max_open_sockets = 12;  /* LWIP_MAX_SOCKETS (16) menos 3 del servidor y uno de margen */
    cfg.lru_purge_enable = true;
    cfg.max_uri_handlers = 12;
    cfg.stack_size = 6144;
    httpd_handle_t servidor = NULL;
    if (httpd_start(&servidor, &cfg) != ESP_OK) {
        ESP_LOGE(TAG, "no se pudo arrancar el servidor web");
        return;
    }
    const httpd_uri_t rutas[] = {
        {.uri = "/", .method = HTTP_GET, .handler = ruta_pagina},
        {.uri = "/index.html", .method = HTTP_GET, .handler = ruta_pagina},
        {.uri = "/datos", .method = HTTP_GET, .handler = ruta_datos},
        {.uri = "/velocidad", .method = HTTP_GET, .handler = ruta_velocidad},
        {.uri = "/dtc", .method = HTTP_GET, .handler = ruta_dtc},
        {.uri = "/estado", .method = HTTP_GET, .handler = ruta_estado},
    };
    for (size_t i = 0; i < sizeof(rutas) / sizeof(rutas[0]); i++) {
        httpd_register_uri_handler(servidor, &rutas[i]);
    }
    httpd_register_err_handler(servidor, HTTPD_404_NOT_FOUND, no_existe);
    ESP_LOGI(TAG, "servidor web en el puerto %d", cfg.server_port);
#if CONFIG_RADAR_DEMO
    xTaskCreate(tarea_autoprueba, "autoprueba", 4096, NULL, 4, NULL);
#endif
}
