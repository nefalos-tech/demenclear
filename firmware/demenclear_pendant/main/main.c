// SPDX-License-Identifier: Apache-2.0
/* DemenClear pendant: composition root. Wires the board (display, AI button,
 * vibration motor), the network service and the portable UI controller. */
#include <string.h>

#include "app_display.h"
#include "app_net.h"
#include "app_pendant.h"
#include "bsp/esp_mosaico.h"
#include "esp_iris.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "iris_ota_support.h"
#include "iris_screen_mirror.h"
#include "nvs_flash.h"
#include "ui_bundle.h"

static const char *TAG = "demenclear_pendant";

#define BUZZ_MS 300

/* The composition root retains owned handles, never controller internals.
 * Written once during app_main before any callback that reads them is registered. */
static struct {
    esp_gsp_handle_t ui;
    app_pendant_handle_t controller;
    esp_timer_handle_t motor_off;
    button_handle_t buttons[BSP_BUTTON_NUM];
    uint32_t shown_generation;   /* UI loop only. */
    bool shown_online;           /* UI loop only. */
    bool shown_any;              /* UI loop only. */
} application;

/* ---- Vibration motor: one 300 ms pulse per buzz_seq increase. ---- */

static void motor_off(void *arg)
{
    (void)arg;
    ESP_ERROR_CHECK_WITHOUT_ABORT(bsp_motor_set(false));
}

static void buzz(void *ctx)
{
    (void)ctx;
    if (!application.motor_off) {
        return;
    }
    esp_timer_stop(application.motor_off);   /* Restart the pulse if one is running. */
    if (bsp_motor_set(true) == ESP_OK) {
        ESP_ERROR_CHECK_WITHOUT_ABORT(esp_timer_start_once(application.motor_off, BUZZ_MS * 1000));
    }
}

static esp_err_t motor_init(void)
{
    esp_err_t err = bsp_motor_init();
    if (err != ESP_OK) {
        return err;
    }
    const esp_timer_create_args_t args = {.callback = motor_off, .name = "motor_off"};
    return esp_timer_create(&args, &application.motor_off);
}

/* ---- Help requests: AI button short press and 2 s hold on the name card. ---- */

static void send_help(const char *source)
{
    const esp_err_t err = app_net_send_help();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "help from %s not queued: %s", source, esp_err_to_name(err));
        return;
    }
    ESP_LOGI(TAG, "help requested (%s)", source);
    app_pendant_show_help_sent(application.controller);
}

static void on_ai_click(void *button, void *ctx)
{
    (void)button;
    (void)ctx;
    send_help("AI button");
}

static void on_card_hold(void *ctx)
{
    (void)ctx;
    send_help("name card hold");   /* Shows the banner only if the request was queued. */
}

static esp_err_t buttons_init(void)
{
    int count = 0;
    esp_err_t err = bsp_iot_button_create(application.buttons, &count, BSP_BUTTON_NUM);
    if (err != ESP_OK) {
        return err;
    }
        /* Any short press counts, including a panicked double press. A hold past the
     * long-press time never reaches PRESS_UP's click path. */
    button_handle_t ai = application.buttons[BSP_BUTTON_AI];
    err = iot_button_register_cb(ai, BUTTON_SINGLE_CLICK, NULL, on_ai_click, NULL);
    if (err == ESP_OK) {
        err = iot_button_register_cb(ai, BUTTON_DOUBLE_CLICK, NULL, on_ai_click, NULL);
    }
    if (err == ESP_OK) {
        button_event_args_t triple = {.multiple_clicks.clicks = 3};
        err = iot_button_register_cb(ai, BUTTON_MULTIPLE_CLICK, &triple, on_ai_click, NULL);
    }
    return err;
}

/* ---- UI state source: latest server state, read on the UI loop. ---- */

static bool net_source(void *ctx, app_pendant_view_t *out)
{
    (void)ctx;
    app_net_state_t state;
    app_net_get_state(&state);
    if (!state.polled) {
        return false;   /* No poll finished yet: keep the boot card. */
    }
    if (application.shown_any && state.generation == application.shown_generation &&
            state.online == application.shown_online) {
        return false;
    }
    application.shown_any = true;
    application.shown_generation = state.generation;
    application.shown_online = state.online;
    if (state.generation == 0) {
        /* Polls fail so far: keep the boot card text, show the Offline badge. */
        strlcpy(out->subtitle, "Connecting...", sizeof(out->subtitle));
    } else {
        strlcpy(out->screen, state.screen, sizeof(out->screen));
        strlcpy(out->title, state.title, sizeof(out->title));
        strlcpy(out->subtitle, state.subtitle, sizeof(out->subtitle));
    }
    out->online = state.online;
    return true;
}

void app_main(void)
{
    ESP_ERROR_CHECK_WITHOUT_ABORT(esp_iris_boot_probe());
    ESP_ERROR_CHECK(nvs_flash_init());
    /* Recovery must remain reachable even when the UI bundle cannot be loaded. */
    iris_ota_support_start();

    esp_gsp_config_t config;
    esp_err_t err = ui_bundle_open(&config);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "GSP UI unavailable (0x%x); Recovery RPC remains active", err);
        return;
    }
    esp_gsp_esp_lcd_config_t display;
    err = app_display_init(&display);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Display unavailable (0x%x); Recovery RPC remains active", err);
        return;
    }
    ESP_ERROR_CHECK(iris_screen_mirror_init());
    ESP_ERROR_CHECK(esp_gsp_esp_lcd_start(&config, &display, &application.ui));
    ESP_ERROR_CHECK(iris_screen_mirror_attach(application.ui));
    const app_pendant_config_t pendant = {
        .source = net_source,
        .on_help = on_card_hold,
    };
    ESP_ERROR_CHECK(app_pendant_create(application.ui, &pendant, &application.controller));

    err = motor_init();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "Vibration motor unavailable: %s", esp_err_to_name(err));
    }
    /* Wi-Fi failures are logged inside; the name card keeps working offline. */
    ESP_ERROR_CHECK_WITHOUT_ABORT(app_net_start(buzz, NULL));
    err = buttons_init();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "AI button unavailable: %s", esp_err_to_name(err));
    }
    /* Device UI/controller live until reboot; teardown would need GSP quiesced first. */
    ESP_LOGI(TAG, "DemenClear pendant ready");
}
