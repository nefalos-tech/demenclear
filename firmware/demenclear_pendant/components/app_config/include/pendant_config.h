// SPDX-License-Identifier: Apache-2.0
#pragma once

/*
 * DemenClear pendant configuration: the single place for the server URL and
 * Wi-Fi credentials.
 *
 * Do not commit real values here. Copy pendant_config_local.h.example to
 * pendant_config_local.h in this directory (it is gitignored) and set your
 * values there; it overrides the placeholders below at compile time.
 *
 * If PENDANT_WIFI_SSID is left empty or as the placeholder, the firmware uses
 * the Wi-Fi network saved in Vibe Mode instead.
 */

#if defined(__has_include)
#if __has_include("pendant_config_local.h")
#include "pendant_config_local.h"
#endif
#endif

/* Server root, no trailing slash. http:// or https:// (public CA certificates). */
#ifndef PENDANT_BASE_URL
#define PENDANT_BASE_URL "http://YOUR_SERVER_HOST:8000"
#endif

/* Wi-Fi network name (1..32 bytes). */
#ifndef PENDANT_WIFI_SSID
#define PENDANT_WIFI_SSID "YOUR_WIFI_SSID"
#endif

/* Wi-Fi password; "" for an open network. */
#ifndef PENDANT_WIFI_PASSWORD
#define PENDANT_WIFI_PASSWORD "YOUR_WIFI_PASSWORD"
#endif

/* Identity sent with every device event. */
#ifndef PENDANT_DEVICE_ID
#define PENDANT_DEVICE_ID "pendant-1"
#endif

/* The SSID value that means "not configured here; use Vibe Mode's network". */
#define PENDANT_WIFI_SSID_PLACEHOLDER "YOUR_WIFI_SSID"
