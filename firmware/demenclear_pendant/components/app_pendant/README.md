# app_pendant

Portable UI controller for the pendant: picks one of four full-screen
containers (`idle`, `reminder`, `calling`, `on_the_way`), sets their title and
subtitle, shows the Offline badge and the "Help requested" banner, and detects
a 2-second hold on the idle name card. Depends only on the public ESP-GSP API
and the bindings generated from `ui/main.json`; no BSP, Wi-Fi or FreeRTOS. The
ESP-IDF build compiles `app_pendant.c` only; `host/` is the simulator adapter.

```c
const app_pendant_config_t cfg = {.source = my_source, .on_help = my_help};
app_pendant_handle_t ui_ctl = NULL;
ESP_ERROR_CHECK(app_pendant_create(ui, &cfg, &ui_ctl));
```

## Threading and ownership

- `create` registers a pointer observer and a 100 ms GSP timer. Both run on
  the GSP render task, which owns all controller state.
- `source` is called on every tick. It must not block. It returns true only
  when the view changed; the controller then rewraps text and switches screens
  (new screen shown before the old one is hidden).
- `on_help` runs on the render task when a hold completes. Queue work; do not
  do network I/O there.
- `app_pendant_show_help_sent()` is the only call safe from other tasks. It
  sets an atomic flag the next tick consumes.
- `destroy` unregisters the observer and timer and frees the state. Quiesce
  GSP dispatch first; the device build never destroys.

## Behavior

- Screen names map with `app_pendant_screen_from_name()`; unknown names map to
  idle.
- Text wraps at a space into two labels per field (12 characters per title
  line, 22 per subtitle line, matched to the scene's font sizes). Overflow on
  the second line is ellipsized by the label.
- Hold: a press on the idle screen starts a count; release resets it. After
  2 s, `on_help` fires once and the banner shows for 4 s. Switching screens
  cancels a hold in progress.
- Dynamic labels bake printable ASCII glyphs only.

Errors from GSP setters are recorded in `last_error` and do not stop the tick.
