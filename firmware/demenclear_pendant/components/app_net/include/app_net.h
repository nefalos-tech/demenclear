// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Longest title/subtitle kept from the server, in bytes (longer text is cut). */
#define APP_NET_TITLE_MAX 64
#define APP_NET_SUBTITLE_MAX 96

/** Called from the network task when buzz_seq increases; must not block. */
typedef void (*app_net_buzz_cb_t)(void *ctx);

/** Latest device state from BASE_URL/api/device/state. */
typedef struct {
    char screen[24];                        /**< Raw "screen" value, "" before first poll. */
    char title[APP_NET_TITLE_MAX + 1];
    char subtitle[APP_NET_SUBTITLE_MAX + 1];
    uint32_t generation;                    /**< Increments on every content change. */
    bool online;                            /**< Last poll succeeded. */
    bool polled;                            /**< At least one poll finished, either way. */
} app_net_state_t;

/** Start Wi-Fi and the 1 s polling task. Call once from app_main after NVS init.
 * buzz may be NULL. Returns ESP_OK or an initialization error. */
esp_err_t app_net_start(app_net_buzz_cb_t buzz, void *buzz_ctx);

/** Copy the latest state; safe from any task. */
void app_net_get_state(app_net_state_t *out);

/** Queue a help_button event POST; non-blocking, safe from timer/UI context.
 * Returns ESP_ERR_INVALID_STATE before start, ESP_ERR_NO_MEM if the queue is full. */
esp_err_t app_net_send_help(void);

#ifdef __cplusplus
}
#endif
