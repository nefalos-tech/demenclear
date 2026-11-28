// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "esp_gsp.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Opaque pendant UI controller; ownership and threading contracts: ../README.md. */
typedef struct app_pendant *app_pendant_handle_t;

typedef enum {
    APP_PENDANT_SCREEN_IDLE = 0,    /**< Name card: title = name, subtitle = detail. */
    APP_PENDANT_SCREEN_REMINDER,
    APP_PENDANT_SCREEN_CALLING,
    APP_PENDANT_SCREEN_ON_THE_WAY,
    APP_PENDANT_SCREEN_COUNT,
} app_pendant_screen_t;

#define APP_PENDANT_TEXT_MAX 96     /**< Bytes kept per text field, excluding NUL. */

/** What the screen should show. Text is printable ASCII; other bytes render blank. */
typedef struct {
    char screen[24];                        /**< "idle", "reminder", "calling", "on_the_way". */
    char title[APP_PENDANT_TEXT_MAX + 1];
    char subtitle[APP_PENDANT_TEXT_MAX + 1];
    bool online;                            /**< false shows the Offline badge. */
} app_pendant_view_t;

/** Called on the UI loop every tick. Fill out and return true when the view
 * changed since the previous call; return false to keep the current screen.
 * Must not block. */
typedef bool (*app_pendant_source_cb_t)(void *ctx, app_pendant_view_t *out);

/** Called on the UI loop when the name card is held for the hold time. Must not block. */
typedef void (*app_pendant_help_cb_t)(void *ctx);

typedef struct {
    app_pendant_source_cb_t source;   /**< Required. */
    void *source_ctx;
    app_pendant_help_cb_t on_help;    /**< Optional. */
    void *help_ctx;
} app_pendant_config_t;

/** Map a server screen name to a screen; unknown or empty names map to IDLE. */
app_pendant_screen_t app_pendant_screen_from_name(const char *name);

/** Create the controller for ui; the caller owns *out_handle. ui must outlive it.
 * Returns ESP_GSP_OK or a GSP error; clears *out_handle on failure. */
esp_gsp_err_t app_pendant_create(esp_gsp_handle_t ui, const app_pendant_config_t *config,
                                 app_pendant_handle_t *out_handle);

/** Show the "Help requested" banner for a few seconds. Safe from any task or ISR-free
 * timer context; the UI loop applies it on its next tick. */
void app_pendant_show_help_sent(app_pendant_handle_t handle);

/** Detach callbacks and release the controller. Quiesce GSP dispatch first. */
esp_gsp_err_t app_pendant_destroy(app_pendant_handle_t *handle);

#ifdef __cplusplus
}
#endif
