/*
 * Wifi (ver red_wifi.h). Con la Raspberry el punto de acceso propio no funcionó (chip brcmfmac de la Pi 3B) y se
 * usó el hotspot del móvil; el ESP32 hace las dos cosas a la vez. Ojo: al conectarse al móvil, el punto de acceso
 * se pasa al canal del móvil (la radio es una) y quien esté conectado a «radar» puede perder la conexión un
 * momento. Si el móvil no está, se reintenta cada 5 s las primeras veces y luego cada 30 s, porque cada intento
 * barre canales y estorba al punto de acceso.
 */
#include "red_wifi.h"

#include <stdio.h>
#include <string.h>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "mdns.h"
#include "sdkconfig.h"

static const char *TAG = "wifi";

static esp_netif_t *netif_ap, *netif_sta;
static bool con_sta, sntp_iniciado, ap_abierta;
static int fallos_sta;
static esp_timer_handle_t reconexion;
static char ip_sta[16];

static void reconectar(void *arg)
{
    esp_wifi_connect();
}

static void al_evento(void *arg, esp_event_base_t base, int32_t id, void *datos)
{
    if (base == WIFI_EVENT) {
        switch (id) {
        case WIFI_EVENT_STA_START:
            esp_wifi_connect();
            break;
        case WIFI_EVENT_STA_DISCONNECTED: {
            const wifi_event_sta_disconnected_t *d = datos;
            ip_sta[0] = 0;
            fallos_sta++;
            int espera_s = fallos_sta <= 5 ? 5 : 30;
            if (fallos_sta <= 5 || fallos_sta % 10 == 0) {
                ESP_LOGW(TAG, "sin conexión con «%s» (motivo %d, intento %d): otra vez en %d s",
                         CONFIG_RADAR_STA_SSID, d->reason, fallos_sta, espera_s);
            }
            esp_timer_stop(reconexion);
            esp_timer_start_once(reconexion, espera_s * 1000000LL);
            break;
        }
        case WIFI_EVENT_AP_STACONNECTED: {
            const wifi_event_ap_staconnected_t *e = datos;
            ESP_LOGI(TAG, "se conecta al wifi propio: " MACSTR, MAC2STR(e->mac));
            break;
        }
        case WIFI_EVENT_AP_STADISCONNECTED: {
            const wifi_event_ap_stadisconnected_t *e = datos;
            ESP_LOGI(TAG, "se va del wifi propio: " MACSTR, MAC2STR(e->mac));
            break;
        }
        default:
            break;
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *e = datos;
        snprintf(ip_sta, sizeof(ip_sta), IPSTR, IP2STR(&e->ip_info.ip));
        fallos_sta = 0;
        ESP_LOGI(TAG, "conectado a «%s»: http://%s/  (o http://%s.local/)", CONFIG_RADAR_STA_SSID, ip_sta,
                 CONFIG_RADAR_NOMBRE_MDNS);
        if (!sntp_iniciado) {  /* la hora, para que "t" de /datos sea la real */
            esp_sntp_config_t cfg = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
            esp_netif_sntp_init(&cfg);
            sntp_iniciado = true;
        }
    }
}

static void iniciar_mdns(void)
{
    if (mdns_init() != ESP_OK) {
        ESP_LOGE(TAG, "no se pudo arrancar mDNS");
        return;
    }
    mdns_hostname_set(CONFIG_RADAR_NOMBRE_MDNS);
    mdns_instance_name_set("Radar TSS2");
    mdns_service_add("Radar TSS2", "_http", "_tcp", CONFIG_RADAR_PUERTO_WEB, NULL, 0);
}

void red_wifi_iniciar(void)
{
    con_sta = strlen(CONFIG_RADAR_STA_SSID) > 0;
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    netif_ap = esp_netif_create_default_wifi_ap();
    if (con_sta) {
        netif_sta = esp_netif_create_default_wifi_sta();
        esp_netif_set_hostname(netif_sta, CONFIG_RADAR_NOMBRE_MDNS);
        const esp_timer_create_args_t t = {.callback = reconectar, .name = "reconexion"};
        ESP_ERROR_CHECK(esp_timer_create(&t, &reconexion));
    }
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, al_evento, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, al_evento, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(con_sta ? WIFI_MODE_APSTA : WIFI_MODE_AP));
    esp_wifi_set_country_code("ES", true);  /* canales 1-13 */

    wifi_config_t ap = {0};
    strlcpy((char *)ap.ap.ssid, CONFIG_RADAR_AP_SSID, sizeof(ap.ap.ssid));
    ap.ap.ssid_len = (uint8_t)strlen((char *)ap.ap.ssid);
    ap.ap.channel = CONFIG_RADAR_AP_CANAL;
    ap.ap.max_connection = 4;
    size_t lc = strlen(CONFIG_RADAR_AP_CLAVE);
    if (lc >= 8) {
        strlcpy((char *)ap.ap.password, CONFIG_RADAR_AP_CLAVE, sizeof(ap.ap.password));
        ap.ap.authmode = WIFI_AUTH_WPA2_PSK;
    } else {
        if (lc > 0) {
            ESP_LOGE(TAG, "la contraseña del wifi propio tiene menos de 8 caracteres: no vale para WPA2");
        }
        ESP_LOGW(TAG, "wifi propio «%s» ABIERTO, sin contraseña (ver secretos.defaults.ejemplo)",
                 CONFIG_RADAR_AP_SSID);
        ap.ap.authmode = WIFI_AUTH_OPEN;
        ap_abierta = true;
    }
    ap.ap.pmf_cfg.required = false;
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));

    if (con_sta) {
        wifi_config_t sta = {0};
        strlcpy((char *)sta.sta.ssid, CONFIG_RADAR_STA_SSID, sizeof(sta.sta.ssid));
        strlcpy((char *)sta.sta.password, CONFIG_RADAR_STA_CLAVE, sizeof(sta.sta.password));
        sta.sta.threshold.authmode = strlen(CONFIG_RADAR_STA_CLAVE) ? WIFI_AUTH_WPA2_PSK : WIFI_AUTH_OPEN;
        sta.sta.sae_pwe_h2e = WPA3_SAE_PWE_BOTH;  /* algunos móviles comparten con WPA3 */
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta));
    }
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);  /* sin ahorro de energía: /datos manda 20 veces por segundo */
    iniciar_mdns();

    esp_netif_ip_info_t ip;
    esp_netif_get_ip_info(netif_ap, &ip);
    ESP_LOGI(TAG, "wifi propio «%s» (canal %d): http://" IPSTR "/  o  http://%s.local/", CONFIG_RADAR_AP_SSID,
             CONFIG_RADAR_AP_CANAL, IP2STR(&ip.ip), CONFIG_RADAR_NOMBRE_MDNS);
    if (con_sta) {
        ESP_LOGI(TAG, "conectando también a «%s»", CONFIG_RADAR_STA_SSID);
    }
}

size_t red_wifi_estado_json(char *buf, size_t n)
{
    wifi_sta_list_t lista = {0};
    esp_wifi_ap_get_sta_list(&lista);
    esp_netif_ip_info_t ip = {0};
    if (netif_ap) {
        esp_netif_get_ip_info(netif_ap, &ip);
    }
    uint8_t canal = 0;
    wifi_second_chan_t segundo;
    esp_wifi_get_channel(&canal, &segundo);
    int len = snprintf(buf, n,
                       "{\"ap\":{\"ssid\":\"%s\",\"ip\":\"" IPSTR "\",\"abierta\":%s,\"clientes\":%d,\"canal\":%u},"
                       "\"sta\":%s%s%s%s%s,\"mdns\":\"%s.local\"}",
                       CONFIG_RADAR_AP_SSID, IP2STR(&ip.ip), ap_abierta ? "true" : "false", lista.num, canal,
                       con_sta ? "{\"ssid\":\"" CONFIG_RADAR_STA_SSID "\",\"ip\":" : "null",
                       con_sta && ip_sta[0] ? "\"" : "", con_sta ? (ip_sta[0] ? ip_sta : "null") : "",
                       con_sta && ip_sta[0] ? "\"" : "", con_sta ? "}" : "", CONFIG_RADAR_NOMBRE_MDNS);
    return len > 0 && (size_t)len < n ? (size_t)len : 0;
}
