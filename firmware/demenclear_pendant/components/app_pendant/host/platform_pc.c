// SPDX-License-Identifier: Apache-2.0
/* Simulator backend: cycles the four pendant screens with sample data so the
 * shared controller can be previewed and its hold-for-help path exercised. */
#include <stdio.h>
#include <string.h>
#include "app_pendant.h"
#include "gsp_sim_bridge.h"

#define TICKS_PER_SAMPLE 40   /* 4 s per screen at the controller's 100 ms tick. */

typedef struct {
    const char *screen, *title, *subtitle;
    bool online;
} sample_t;

static const sample_t SAMPLES[] = {
    {"idle", "Margaret Thompson", "I live at 12 Oak Street, Leeds", true},
    {"reminder", "Take your blue pill", "With a glass of water", true},
    {"calling", "Calling Sarah", "Your daughter", true},
    {"on_the_way", "Sarah is on the way", "Please stay where you are", true},
    {"idle", "Margaret", "Please call 07700 900123", false},
};

/* The bridge ABI has no caller context; this adapter owns these singletons. */
static struct {
    app_pendant_handle_t controller;
    unsigned tick;
    unsigned shown;
    unsigned help_requests;
} backend;

static bool sample_source(void *ctx, app_pendant_view_t *out)
{
    (void)ctx;
    const unsigned index = (backend.tick++ / TICKS_PER_SAMPLE) % (sizeof(SAMPLES) / sizeof(SAMPLES[0]));
    if (backend.tick != 1 && index == backend.shown) {
        return false;
    }
    backend.shown = index;
    const sample_t *s = &SAMPLES[index];
    snprintf(out->screen, sizeof(out->screen), "%s", s->screen);
    snprintf(out->title, sizeof(out->title), "%s", s->title);
    snprintf(out->subtitle, sizeof(out->subtitle), "%s", s->subtitle);
    out->online = s->online;
    fprintf(stderr, "pendant_backend: screen=%s\n", s->screen);
    return true;
}

static void on_help(void *ctx)
{
    (void)ctx;
    ++backend.help_requests;
    fprintf(stderr, "pendant_backend: POST {\"device_id\":\"pendant-1\",\"type\":\"help_button\"}\n");
}

esp_gsp_err_t gsp_bridge_app_init(esp_gsp_handle_t ui)
{
    const app_pendant_config_t config = {
        .source = sample_source,
        .on_help = on_help,
    };
    return app_pendant_create(ui, &config, &backend.controller);
}

void gsp_bridge_app_deinit(esp_gsp_handle_t ui)
{
    (void)ui;
    fprintf(stderr, "pendant_backend: help_requests=%u\n", backend.help_requests);
    const esp_gsp_err_t err = app_pendant_destroy(&backend.controller);
    if (err != ESP_GSP_OK) {
        fprintf(stderr, "pendant_backend: cleanup failed (%d)\n", err);
    }
}
