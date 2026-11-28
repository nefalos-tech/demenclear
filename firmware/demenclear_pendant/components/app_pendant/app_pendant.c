// SPDX-License-Identifier: Apache-2.0

#include "app_pendant.h"

#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

#include "bundle_gsp.h"

#define TICK_MS 100
#define HOLD_TICKS (2000 / TICK_MS)     /* Name card hold time for a help request. */
#define BANNER_TICKS (4000 / TICK_MS)   /* How long "Help requested" stays up. */

/* Characters per wrapped line, measured for the scene's font sizes in the simulator. */
#define TITLE_LINE_CHARS 12
#define SUBTITLE_LINE_CHARS 22
#define LINE_MAX (APP_PENDANT_TEXT_MAX + 1)

typedef esp_gsp_err_t (*set_visible_fn)(esp_gsp_handle_t, bool);
typedef esp_gsp_err_t (*set_text_fn)(esp_gsp_handle_t, const char *);

typedef struct {
    const char *name;
    set_visible_fn visible;
    set_text_fn title[2];
    set_text_fn subtitle[2];
} screen_bindings_t;

static const screen_bindings_t SCREENS[APP_PENDANT_SCREEN_COUNT] = {
    [APP_PENDANT_SCREEN_IDLE] = {
        "idle", gsp_pendant_screen_idle_set_visible,
        {gsp_pendant_idle_title_1_set_text, gsp_pendant_idle_title_2_set_text},
        {gsp_pendant_idle_subtitle_1_set_text, gsp_pendant_idle_subtitle_2_set_text},
    },
    [APP_PENDANT_SCREEN_REMINDER] = {
        "reminder", gsp_pendant_screen_reminder_set_visible,
        {gsp_pendant_reminder_title_1_set_text, gsp_pendant_reminder_title_2_set_text},
        {gsp_pendant_reminder_subtitle_1_set_text, gsp_pendant_reminder_subtitle_2_set_text},
    },
    [APP_PENDANT_SCREEN_CALLING] = {
        "calling", gsp_pendant_screen_calling_set_visible,
        {gsp_pendant_calling_title_1_set_text, gsp_pendant_calling_title_2_set_text},
        {gsp_pendant_calling_subtitle_1_set_text, gsp_pendant_calling_subtitle_2_set_text},
    },
    [APP_PENDANT_SCREEN_ON_THE_WAY] = {
        "on_the_way", gsp_pendant_screen_on_the_way_set_visible,
        {gsp_pendant_on_the_way_title_1_set_text, gsp_pendant_on_the_way_title_2_set_text},
        {gsp_pendant_on_the_way_subtitle_1_set_text, gsp_pendant_on_the_way_subtitle_2_set_text},
    },
};

/* Owned by the UI loop except `help_sent_request`, which any task may set. */
struct app_pendant {
    esp_gsp_handle_t ui;
    app_pendant_config_t config;
    void *timer;
    app_pendant_screen_t screen;
    app_pendant_view_t view;          /* Scratch buffer for the source callback. */
    bool touch_down;                  /* Last pointer sample was pressed on the idle card. */
    unsigned hold_ticks;
    bool hold_fired;                  /* One request per touch, until release. */
    unsigned banner_ticks;
    atomic_bool help_sent_request;
    char line[2][LINE_MAX];
    esp_gsp_err_t last_error;
};

static void remember_error(struct app_pendant *state, esp_gsp_err_t err)
{
    if (err != ESP_GSP_OK) {
        state->last_error = err;
    }
}

app_pendant_screen_t app_pendant_screen_from_name(const char *name)
{
    if (name) {
        for (int i = 0; i < APP_PENDANT_SCREEN_COUNT; ++i) {
            if (strcmp(name, SCREENS[i].name) == 0) {
                return (app_pendant_screen_t)i;
            }
        }
    }
    return APP_PENDANT_SCREEN_IDLE;
}

/* Split text into at most two lines at a space, keeping line 1 within `budget`
 * characters. Line 2 takes the remainder; the label ellipsizes overflow. */
static void wrap_two_lines(const char *text, size_t budget, char out[2][LINE_MAX])
{
    while (*text == ' ') {
        ++text;
    }
    const size_t len = strnlen(text, LINE_MAX - 1);
    size_t cut = len;
    if (len > budget) {
        cut = 0;
        for (size_t i = budget; i > 0; --i) {
            if (text[i] == ' ') {
                cut = i;
                break;
            }
        }
        if (cut == 0) {
            cut = budget;   /* One long word: hard break. */
        }
    }
    memcpy(out[0], text, cut);
    out[0][cut] = '\0';
    const char *rest = text + cut;
    while (*rest == ' ') {
        ++rest;
    }
    strlcpy(out[1], rest, LINE_MAX);
}

static void set_lines(struct app_pendant *state, const set_text_fn fns[2], const char *text,
                      size_t budget)
{
    wrap_two_lines(text, budget, state->line);
    remember_error(state, fns[0](state->ui, state->line[0]));
    remember_error(state, fns[1](state->ui, state->line[1]));
}

static void apply_view(struct app_pendant *state, const app_pendant_view_t *view)
{
    const app_pendant_screen_t next = app_pendant_screen_from_name(view->screen);
    const screen_bindings_t *b = &SCREENS[next];
    set_lines(state, b->title, view->title, TITLE_LINE_CHARS);
    set_lines(state, b->subtitle, view->subtitle, SUBTITLE_LINE_CHARS);
    if (next != state->screen) {
        /* Show the new screen before hiding the old one: no black flash. */
        remember_error(state, b->visible(state->ui, true));
        remember_error(state, SCREENS[state->screen].visible(state->ui, false));
        state->screen = next;
        state->touch_down = false;
        state->hold_ticks = 0;
    }
    remember_error(state, gsp_pendant_offline_set_visible(state->ui, !view->online));
}

static void request_help(struct app_pendant *state)
{
    /* The callback shows the banner (app_pendant_show_help_sent) only once queued. */
    if (state->config.on_help) {
        state->config.on_help(state->config.help_ctx);
    }
}

static void tick(esp_gsp_handle_t ui, void *ctx)
{
    (void)ui;
    struct app_pendant *state = ctx;
    memset(&state->view, 0, sizeof(state->view));
    if (state->config.source(state->config.source_ctx, &state->view)) {
        apply_view(state, &state->view);
    }

    if (state->touch_down && !state->hold_fired && state->screen == APP_PENDANT_SCREEN_IDLE) {
        if (++state->hold_ticks >= HOLD_TICKS) {
            state->hold_fired = true;
            request_help(state);
        }
    }

    if (atomic_exchange(&state->help_sent_request, false)) {
        if (state->banner_ticks == 0) {
            remember_error(state, gsp_pendant_help_banner_set_visible(state->ui, true));
        }
        state->banner_ticks = BANNER_TICKS;
    } else if (state->banner_ticks > 0 && --state->banner_ticks == 0) {
        remember_error(state, gsp_pendant_help_banner_set_visible(state->ui, false));
    }
}

/* Pointer samples arrive on the UI loop. The whole idle screen is the name card. */
static void on_pointer(esp_gsp_handle_t ui, int32_t x, int32_t y, bool pressed, void *ctx)
{
    (void)ui;
    (void)x;
    (void)y;
    struct app_pendant *state = ctx;
    if (!pressed) {
        state->touch_down = false;
        state->hold_ticks = 0;
        state->hold_fired = false;
        return;
    }
    if (!state->touch_down && state->screen == APP_PENDANT_SCREEN_IDLE) {
        state->touch_down = true;
        state->hold_ticks = 0;
    }
}

esp_gsp_err_t app_pendant_create(esp_gsp_handle_t ui, const app_pendant_config_t *config,
                                 app_pendant_handle_t *out_handle)
{
    if (!out_handle) {
        return ESP_GSP_ERR_INVALID_ARG;
    }
    *out_handle = NULL;
    if (!ui || !config || !config->source) {
        return ESP_GSP_ERR_INVALID_ARG;
    }
    struct app_pendant *state = calloc(1, sizeof(*state));
    if (!state) {
        return ESP_GSP_ERR_NO_MEM;
    }
    state->ui = ui;
    state->config = *config;
    state->screen = APP_PENDANT_SCREEN_IDLE;
    atomic_init(&state->help_sent_request, false);
    for (int i = 0; i < APP_PENDANT_SCREEN_COUNT; ++i) {
        remember_error(state, SCREENS[i].visible(ui, i == APP_PENDANT_SCREEN_IDLE));
    }
    remember_error(state, gsp_pendant_help_banner_set_visible(ui, false));
    remember_error(state, gsp_pendant_offline_set_visible(ui, false));
    /* Replace the scene's sample text until the server provides the real name. */
    set_lines(state, SCREENS[APP_PENDANT_SCREEN_IDLE].title, "", TITLE_LINE_CHARS);
    set_lines(state, SCREENS[APP_PENDANT_SCREEN_IDLE].subtitle, "Connecting...",
              SUBTITLE_LINE_CHARS);

    esp_gsp_err_t err = state->last_error;
    if (err == ESP_GSP_OK) {
        err = esp_gsp_set_pointer_observer(ui, on_pointer, state);
    }
    if (err == ESP_GSP_OK) {
        state->timer = esp_gsp_timer_create(ui, TICK_MS, tick, state);
        if (!state->timer) {
            esp_gsp_set_pointer_observer(ui, NULL, NULL);
            err = ESP_GSP_ERR_NO_MEM;
        }
    }
    if (err != ESP_GSP_OK) {
        free(state);
        return err;
    }
    *out_handle = state;
    return ESP_GSP_OK;
}

void app_pendant_show_help_sent(app_pendant_handle_t handle)
{
    if (handle) {
        atomic_store(&handle->help_sent_request, true);
    }
}

esp_gsp_err_t app_pendant_destroy(app_pendant_handle_t *handle)
{
    if (!handle) {
        return ESP_GSP_ERR_INVALID_ARG;
    }
    struct app_pendant *state = *handle;
    if (!state) {
        return ESP_GSP_OK;
    }
    esp_gsp_err_t err = esp_gsp_set_pointer_observer(state->ui, NULL, NULL);
    if (err == ESP_GSP_OK && state->timer) {
        err = esp_gsp_timer_delete(state->ui, state->timer);
    }
    if (err != ESP_GSP_OK) {
        return err;
    }
    free(state);
    *handle = NULL;
    return ESP_GSP_OK;
}
