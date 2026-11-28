# app_net

Device network service for the pendant. Owns Wi-Fi station bring-up, a task
that polls `PENDANT_BASE_URL/api/device/state` every second, `buzz_seq`
tracking, and the `help_button` POST to `/api/device/event`. Settings come from
`pendant_config.h` (see `app_config`); if no SSID is set there, the Wi-Fi
network saved in Vibe Mode is used.

```c
ESP_ERROR_CHECK(app_net_start(on_buzz, NULL));
app_net_state_t s;
app_net_get_state(&s);      /* any task */
app_net_send_help();        /* any task, non-blocking */
```

- Singleton: call `app_net_start` once after `nvs_flash_init`. It tolerates an
  already-created netif layer and default event loop (ESP-Iris may create them).
  Credentials are held in RAM only (`WIFI_STORAGE_RAM`) and never logged.
- The network task (8 KiB stack) is the only writer of the state; readers get a
  copy under a mutex. `generation` increments when screen, title or subtitle
  change. `online` is false after a failed poll; the previous content stays.
- `buzz` runs on the network task when `buzz_seq` increases. The first value
  after boot is a baseline; a decrease re-baselines silently.
- Help events go through a 4-entry queue and are sent at once. A request that
  fails, or arrives while Wi-Fi is down, stays pending and is retried every
  second until the server answers 2xx. Presses while pending coalesce.
- HTTP timeouts are 2.5 s; responses over 1 KiB are rejected. HTTPS uses the
  ESP-IDF certificate bundle. Wi-Fi reconnects forever after a disconnect.
