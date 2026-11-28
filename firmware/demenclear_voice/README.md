# DemenClear board voice (ESP-Mosaico CoreBoard V1.2)

Voice firmware for the DemenClear pendant board. It puts the board into the
DemenClear Agora channel so the conversational agent can hear the wearer and
answer through the board's speaker.

It is a small patch on top of
[junlon2006/mybot-esp32s31](https://github.com/junlon2006/mybot-esp32s31)
at commit `81b34709d3a3fe2e1e9cbb0aef0e1c799326e1bb`. That project already
supports the ESP-Mosaico CoreBoard V1.2: Wi-Fi, the ES8311 microphone and
speaker with local echo cancellation (ESP-SR AEC), the display and the bundled
Agora RTSA library. The patch keeps all of that and replaces only the start-up
flow.

## What the patch changes

`demenclear-rtsa.patch` holds three commits:

1. **Join our own channel instead of MyBot / Agent Studio pairing.**
   `main/demenclear_voice.c` replaces `app_main.c`. At boot, with no touch:
   - It joins Wi-Fi.
   - It calls `GET BASE_URL/api/device/config?start=1`, which returns
     `{app_id, channel, uid, token}`.
   - It joins that channel over RTSA with the numeric UID (`use_string_uid = false`)
     and the server's RTC token.
   - It sends the microphone up and plays the agent's audio through the speaker.

   If the server rejects the token or channel, or the connection stays lost for
   20 s, the board fetches a fresh config and rejoins. The screen uses mybot's
   status screens: starting, joining, in conversation, failed.

   Supporting files:
   - `main/demenclear_seed_wifi.cpp` saves Wi-Fi from the config header when the
     board has no saved network. With no Wi-Fi in the header, the board uses
     mybot's `mybot-xxxx` setup hotspot at `http://192.168.4.1`.
   - `main/demenclear_config.h` holds placeholder settings. Real values go in
     the gitignored `main/demenclear_config_local.h`.
2. **Audio codec G722.** Audio is G722, 16 kHz, mono, in 60 ms frames; the
   bundled RTSA build accepts only 60 ms. The agent must output G722 and listen
   to the board's numeric UID (1001).
3. **Certificate option.** `demenclear.defaults` sets
   `CONFIG_MBEDTLS_CERTIFICATE_BUNDLE_CROSS_SIGNED_VERIFY=y`. Without it, HTTPS
   to a trycloudflare.com tunnel fails with "No matching trusted root
   certificate found". That chain ends in Google Trust Services' root,
   cross-signed by GlobalSign. Plain HTTP does not work around it, because the
   tunnel redirects to HTTPS.

## Build

Requires ESP-IDF **v6.1** and `ffmpeg`.

```bash
git clone https://github.com/junlon2006/mybot-esp32s31
cd mybot-esp32s31
git checkout 81b34709d3a3fe2e1e9cbb0aef0e1c799326e1bb
git am /path/to/demenclear-rtsa.patch
```

Create `main/demenclear_config_local.h` (gitignored):

```c
#pragma once
#define DEMENCLEAR_BASE_URL "https://your-server.example"
#define DEMENCLEAR_WIFI_SSID "your 2.4 GHz network"
#define DEMENCLEAR_WIFI_PASSWORD "your password"
```

Then build:

```bash
. /path/to/esp-idf-v6.1/export.sh
idf.py --preview -B build/mosaico-v1.2 -DMYBOT_MOSAICO_UAC_TEST=OFF \
  -DSDKCONFIG=build/mosaico-v1.2/sdkconfig \
  -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;ci/ptime60.defaults;demenclear.defaults" build
```

If `build/mosaico-v1.2/sdkconfig` already exists from an earlier build, delete
it first so the new defaults apply.

## Flash

This replaces the ESP-Mosaico firmware, including Vibe Mode and any IDEA
installed on the board. Back up first.

1. Enter download mode: power off, hold BOOT (left of USB-C), power on, release
   BOOT. Find the port with `ls /dev/cu.usbmodem*`.
2. Back up the full flash. This only reads:
   ```bash
   python -m esptool --chip esp32s31 -p PORT -b 921600 --after no-reset \
     read-flash 0 0x1000000 backup-full-16MB.bin
   ```
3. Flash everything (bootloader 0x2000, partition table 0x8000, OTA data
   0xd000, app 0x20000):
   ```bash
   cd build/mosaico-v1.2
   python -m esptool --chip esp32s31 -p PORT -b 921600 --before no-reset \
     write-flash @flash_args
   ```
   For later code-only updates, re-enter download mode and write just the app:
   `write-flash 0x20000 mybot_esp32s31.bin`.
4. To restore the backup, enter download mode and run
   `python -m esptool --chip esp32s31 -p PORT write-flash 0 backup-full-16MB.bin`.
   Or install the official firmware from mosaico.ai/en/firmware.

## Server contract

`GET /api/device/config` returns JSON:

- `app_id` (string)
- `channel` (string)
- `uid` (number, e.g. 1001)
- `token`: an RTC token (AccessToken2 / Token007) for that numeric UID

The server should start or reuse one agent in that channel. That agent listens
to the board's UID with G722 output.

## Verified

Verified on the board:
- Fetches the config over HTTPS through the tunnel.
- Joins `demenclear` as UID 1001, and the agent joins.
- Two-way voice works.

Not measured: echo-cancellation quality, or behavior after long disconnects.
