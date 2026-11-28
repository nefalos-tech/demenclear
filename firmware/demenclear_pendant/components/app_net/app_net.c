// SPDX-License-Identifier: Apache-2.0
#include "app_net.h"

#include <string.h>

#include "app_config.h"
#include "cJSON.h"
#include "esp_check.h"
#include "esp_crt_bundle.h"
#include "esp_event.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "mbedtls/platform_util.h"
#include "pendant_config.h"

static const char *TAG = "app_net";

#define POLL_PERIOD_MS 1000
#define HTTP_TIMEOUT_MS 2500
#define RESPONSE_MAX 4096
#define HELP_TIMEOUT_MS 10000
#define OFFLINE_AFTER_FAILURES 3
#define EVENT_QUEUE_LEN 4
#define NET_TASK_STACK 8192
#define NET_TASK_PRIO 4
#define WIFI_CONNECTED_BIT BIT0
#define RETRY_DELAY_MAX_MS 10000

#define STATE_URL PENDANT_BASE_URL "/api/device/state"
#define EVENT_URL PENDANT_BASE_URL "/api/device/event"
#define HELP_BODY "{\"device_id\":\"" PENDANT_DEVICE_ID "\",\"type\":\"help_button\"}"

typedef enum {
    NET_EVENT_HELP = 1,
} net_event_t;

/* Singleton: one network service per device. The network task is the only
 * writer of `state`; readers copy it under `lock`. */
static struct {
    SemaphoreHandle_t lock;
    QueueHandle_t events;
    EventGroupHandle_t wifi_bits;
    app_net_state_t state;
    app_net_buzz_cb_t buzz;
    void *buzz_ctx;
    /* Network-task-only fields. */
    char response[RESPONSE_MAX + 1];
    size_t response_len;
    bool response_overflow;
    unsigned poll_failures;
    bool have_buzz_baseline;
    double last_buzz_seq;
} s_net;

static void on_wifi_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(s_net.wifi_bits, WIFI_CONNECTED_BIT);
        /* The driver rate-limits; reconnect forever so a router reboot recovers. */
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *got = data;
        ESP_LOGI(TAG, "Wi-Fi connected, IP " IPSTR, IP2STR(&got->ip_info.ip));
        xEventGroupSetBits(s_net.wifi_bits, WIFI_CONNECTED_BIT);
    }
}

static esp_err_t ok_if_initialized(esp_err_t err)
{
    return err == ESP_ERR_INVALID_STATE ? ESP_OK : err;
}

/* Fill sta with credentials: the config header first, Vibe Mode's saved network otherwise. */
static esp_err_t load_credentials(wifi_config_t *cfg)
{
    const char *ssid = PENDANT_WIFI_SSID;
    if (ssid[0] != '\0' && strcmp(ssid, PENDANT_WIFI_SSID_PLACEHOLDER) != 0) {
        _Static_assert(sizeof(PENDANT_WIFI_SSID) <= sizeof(cfg->sta.ssid) + 1, "SSID too long");
        _Static_assert(sizeof(PENDANT_WIFI_PASSWORD) <= sizeof(cfg->sta.password) + 1,
                       "Wi-Fi password too long");
        memcpy(cfg->sta.ssid, PENDANT_WIFI_SSID, strnlen(PENDANT_WIFI_SSID, sizeof(cfg->sta.ssid)));
        memcpy(cfg->sta.password, PENDANT_WIFI_PASSWORD,
               strnlen(PENDANT_WIFI_PASSWORD, sizeof(cfg->sta.password)));
        ESP_LOGI(TAG, "Using Wi-Fi from pendant_config.h");
        return ESP_OK;
    }
    app_config_wifi_t saved;
    const esp_err_t err = app_config_load_wifi(&saved);
    if (err == ESP_OK) {
        memcpy(cfg->sta.ssid, saved.ssid, strnlen(saved.ssid, sizeof(cfg->sta.ssid)));
        memcpy(cfg->sta.password, saved.password, strnlen(saved.password, sizeof(cfg->sta.password)));
        ESP_LOGI(TAG, "Using Wi-Fi saved in Vibe Mode");
    }
    mbedtls_platform_zeroize(&saved, sizeof(saved));
    return err;
}

static esp_err_t wifi_start(void)
{
    ESP_RETURN_ON_ERROR(ok_if_initialized(esp_netif_init()), TAG, "netif init");
    ESP_RETURN_ON_ERROR(ok_if_initialized(esp_event_loop_create_default()), TAG, "event loop");
    ESP_RETURN_ON_FALSE(esp_netif_create_default_wifi_sta() != NULL, ESP_FAIL, TAG, "sta netif");
    const wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_RETURN_ON_ERROR(esp_wifi_init(&init), TAG, "wifi init");
    ESP_RETURN_ON_ERROR(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi_event, NULL),
                        TAG, "wifi handler");
    ESP_RETURN_ON_ERROR(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_wifi_event, NULL),
                        TAG, "ip handler");
    /* Credentials come from source/Vibe; never persist a second copy in NVS. */
    ESP_RETURN_ON_ERROR(esp_wifi_set_storage(WIFI_STORAGE_RAM), TAG, "wifi storage");
    ESP_RETURN_ON_ERROR(esp_wifi_set_mode(WIFI_MODE_STA), TAG, "wifi mode");

    wifi_config_t cfg = {0};
    esp_err_t err = load_credentials(&cfg);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "No Wi-Fi configured (%s); set pendant_config.h or Vibe Mode",
                 esp_err_to_name(err));
        mbedtls_platform_zeroize(&cfg, sizeof(cfg));
        return err;
    }
    cfg.sta.threshold.authmode = cfg.sta.password[0] ? WIFI_AUTH_WPA_PSK : WIFI_AUTH_OPEN;
    err = esp_wifi_set_config(WIFI_IF_STA, &cfg);
    mbedtls_platform_zeroize(&cfg, sizeof(cfg));
    ESP_RETURN_ON_ERROR(err, TAG, "wifi config");
    return esp_wifi_start();
}

static esp_err_t on_http_event(esp_http_client_event_t *evt)
{
    if (evt->event_id == HTTP_EVENT_ON_HEADERS_COMPLETE) {
        /* A redirect delivers its own body first; keep only the final response. */
        s_net.response_len = 0;
        s_net.response_overflow = false;
    } else if (evt->event_id == HTTP_EVENT_ON_DATA && evt->data_len > 0) {
        const size_t room = RESPONSE_MAX - s_net.response_len;
        const size_t n = (size_t)evt->data_len < room ? (size_t)evt->data_len : room;
        if (n < (size_t)evt->data_len) {
            s_net.response_overflow = true;
        }
        memcpy(s_net.response + s_net.response_len, evt->data, n);
        s_net.response_len += n;
    }
    return ESP_OK;
}

static esp_http_client_handle_t http_client_new(const char *url, esp_http_client_method_t method,
        int timeout_ms)
{
    const esp_http_client_config_t cfg = {
        .url = url,
        .method = method,
        .timeout_ms = timeout_ms,
        .event_handler = on_http_event,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .keep_alive_enable = true,
    };
    return esp_http_client_init(&cfg);
}

static void copy_json_string(const cJSON *root, const char *key, char *dst, size_t cap)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(root, key);
    const char *value = cJSON_IsString(item) && item->valuestring ? item->valuestring : "";
    strlcpy(dst, value, cap);
}

/* Track buzz_seq: baseline on first sight, buzz on increase, re-baseline on decrease. */
static void handle_buzz_seq(const cJSON *root)
{
    const cJSON *seq = cJSON_GetObjectItemCaseSensitive(root, "buzz_seq");
    if (!cJSON_IsNumber(seq)) {
        return;
    }
    const double value = seq->valuedouble;
    if (s_net.have_buzz_baseline && value > s_net.last_buzz_seq && s_net.buzz) {
        ESP_LOGI(TAG, "buzz_seq %.0f -> %.0f", s_net.last_buzz_seq, value);
        s_net.buzz(s_net.buzz_ctx);
    }
    s_net.last_buzz_seq = value;
    s_net.have_buzz_baseline = true;
}

static void apply_response(void)
{
    s_net.response[s_net.response_len] = '\0';
    cJSON *root = cJSON_Parse(s_net.response);
    if (!root || !cJSON_IsObject(root)) {
        ESP_LOGW(TAG, "state: invalid JSON");
        cJSON_Delete(root);
        return;
    }
    app_net_state_t next = {0};
    copy_json_string(root, "screen", next.screen, sizeof(next.screen));
    copy_json_string(root, "title", next.title, sizeof(next.title));
    copy_json_string(root, "subtitle", next.subtitle, sizeof(next.subtitle));
    handle_buzz_seq(root);
    cJSON_Delete(root);

    xSemaphoreTake(s_net.lock, portMAX_DELAY);
    const bool changed = !s_net.state.online ||
                         strcmp(next.screen, s_net.state.screen) != 0 ||
                         strcmp(next.title, s_net.state.title) != 0 ||
                         strcmp(next.subtitle, s_net.state.subtitle) != 0;
    if (changed) {
        next.generation = s_net.state.generation + 1;
        next.online = true;
        next.polled = true;
        s_net.state = next;
    }
    xSemaphoreGive(s_net.lock);
}

static void poll_state(esp_http_client_handle_t client)
{
    s_net.response_len = 0;
    s_net.response_overflow = false;
    const esp_err_t err = esp_http_client_perform(client);
    const int status = esp_http_client_get_status_code(client);
    if (err != ESP_OK || status != 200 || s_net.response_overflow) {
        ESP_LOGW(TAG, "state poll failed: %s, HTTP %d%s", esp_err_to_name(err), status,
                 s_net.response_overflow ? ", response too large" : "");
        /* Keep showing the last screen; mark offline after a few failures in a row
         * so one dropped keep-alive connection does not flash the badge. */
        ++s_net.poll_failures;
        xSemaphoreTake(s_net.lock, portMAX_DELAY);
        if (s_net.poll_failures >= OFFLINE_AFTER_FAILURES || !s_net.state.online) {
            s_net.state.online = false;
        }
        s_net.state.polled = true;
        xSemaphoreGive(s_net.lock);
        esp_http_client_close(client);
        return;
    }
    s_net.poll_failures = 0;
    apply_response();
}

static bool connected(void)
{
    return (xEventGroupGetBits(s_net.wifi_bits) & WIFI_CONNECTED_BIT) != 0;
}

/* Returns true once the server accepted the event (HTTP 2xx). */
static bool post_help(void)
{
    esp_http_client_handle_t client = http_client_new(EVENT_URL, HTTP_METHOD_POST, HELP_TIMEOUT_MS);
    if (!client) {
        ESP_LOGE(TAG, "help: no memory for HTTP client");
        return false;
    }
    esp_http_client_set_header(client, "Content-Type", "application/json");
    esp_http_client_set_post_field(client, HELP_BODY, (int)strlen(HELP_BODY));
    s_net.response_len = 0;
    const esp_err_t err = esp_http_client_perform(client);
    const int status = esp_http_client_get_status_code(client);
    /* Retry only when the request may not have reached the server. A sent request
     * whose reply is slow or non-2xx is not resent: no duplicate family alerts. */
    const bool not_sent = err == ESP_ERR_HTTP_CONNECT || err == ESP_ERR_HTTP_WRITE_DATA ||
                          err == ESP_ERR_HTTP_CONNECTING || status >= 500;
    if (err == ESP_OK && status >= 200 && status < 300) {
        ESP_LOGI(TAG, "help_button sent (HTTP %d)", status);
    } else {
        ESP_LOGW(TAG, "help_button: %s, HTTP %d%s", esp_err_to_name(err), status,
                 not_sent ? "; will retry" : "; not retrying");
    }
    esp_http_client_cleanup(client);
    return !not_sent;
}

static void net_task(void *arg)
{
    (void)arg;
    esp_http_client_handle_t poll_client = NULL;
    bool help_pending = false;
    TickType_t next_poll = xTaskGetTickCount();
    for (;;) {
        /* Sleep until the next poll, waking early to send queued events. */
        const TickType_t now = xTaskGetTickCount();
        const TickType_t wait = (TickType_t)(next_poll - now) <= pdMS_TO_TICKS(POLL_PERIOD_MS)
                                ? next_poll - now : 0;
        net_event_t event;
        if (xQueueReceive(s_net.events, &event, wait) == pdTRUE) {
            if (event == NET_EVENT_HELP) {
                /* Presses while one is pending coalesce into that request. */
                help_pending = true;
                if (connected()) {
                    help_pending = !post_help();
                }
            }
            continue;
        }
        next_poll += pdMS_TO_TICKS(POLL_PERIOD_MS);
        if (!connected()) {
            continue;
        }
        /* A help request is never dropped: retry once per poll until a 2xx. */
        if (help_pending) {
            help_pending = !post_help();
        }
        if (!poll_client) {
            poll_client = http_client_new(STATE_URL, HTTP_METHOD_GET, HTTP_TIMEOUT_MS);
            if (!poll_client) {
                ESP_LOGE(TAG, "state: no memory for HTTP client");
                continue;
            }
        }
        poll_state(poll_client);
        /* A slow server must not create a burst of catch-up polls. */
        if ((int32_t)(xTaskGetTickCount() - next_poll) > 0) {
            next_poll = xTaskGetTickCount();
        }
    }
}

esp_err_t app_net_start(app_net_buzz_cb_t buzz, void *buzz_ctx)
{
    ESP_RETURN_ON_FALSE(s_net.lock == NULL, ESP_ERR_INVALID_STATE, TAG, "already started");
    s_net.buzz = buzz;
    s_net.buzz_ctx = buzz_ctx;
    s_net.lock = xSemaphoreCreateMutex();
    s_net.events = xQueueCreate(EVENT_QUEUE_LEN, sizeof(net_event_t));
    s_net.wifi_bits = xEventGroupCreate();
    if (!s_net.lock || !s_net.events || !s_net.wifi_bits) {
        goto no_mem;
    }
    const esp_err_t err = wifi_start();
    if (err != ESP_OK) {
        /* The UI still runs and shows the idle card; no polling without Wi-Fi. */
        ESP_LOGW(TAG, "Wi-Fi not started: %s", esp_err_to_name(err));
    }
    if (xTaskCreate(net_task, "app_net", NET_TASK_STACK, NULL, NET_TASK_PRIO, NULL) != pdPASS) {
        goto no_mem;
    }
    ESP_LOGI(TAG, "Polling %s every %d ms", STATE_URL, POLL_PERIOD_MS);
    return err;

no_mem:
    if (s_net.wifi_bits) {
        vEventGroupDelete(s_net.wifi_bits);
    }
    if (s_net.events) {
        vQueueDelete(s_net.events);
    }
    if (s_net.lock) {
        vSemaphoreDelete(s_net.lock);
    }
    s_net.wifi_bits = NULL;
    s_net.events = NULL;
    s_net.lock = NULL;
    return ESP_ERR_NO_MEM;
}

void app_net_get_state(app_net_state_t *out)
{
    if (!out) {
        return;
    }
    if (!s_net.lock) {
        *out = (app_net_state_t) {0};
        return;
    }
    xSemaphoreTake(s_net.lock, portMAX_DELAY);
    *out = s_net.state;
    xSemaphoreGive(s_net.lock);
}

esp_err_t app_net_send_help(void)
{
    if (!s_net.events) {
        return ESP_ERR_INVALID_STATE;
    }
    const net_event_t event = NET_EVENT_HELP;
    return xQueueSend(s_net.events, &event, 0) == pdTRUE ? ESP_OK : ESP_ERR_NO_MEM;
}
