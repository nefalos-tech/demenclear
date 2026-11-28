# DemenClear pendant

Firmware for a chest-worn companion for a person with dementia, on the
ESP-Mosaico board (ESP32-S31, 480x480 touch screen). The screen faces outward
so a bystander or family member can read it: large, high-contrast text.

![The four screens and the help banner in the simulator](docs/simulator-screens.png)

## What it does

- Joins Wi-Fi and requests `BASE_URL/api/device/state` once per second. The
  JSON response carries `screen`, `title`, `subtitle` and `buzz_seq`.
- Shows the screen named by `screen`:
  - `idle`: a name card ("Hello, my name is" + title + subtitle).
  - `reminder`: black on yellow.
  - `calling`: white on dark green.
  - `on_the_way`: white on dark blue.
  - Unknown or missing values fall back to `idle`. Title and subtitle each wrap
    onto two lines; longer text ends in an ellipsis.
- Runs the vibration motor for 300 ms whenever `buzz_seq` goes up. The first
  value after boot only sets the baseline (no buzz). If it goes down (server
  restart), the new value becomes the baseline.
- Sends `POST BASE_URL/api/device/event` with
  `{"device_id":"pendant-1","type":"help_button"}` on:
  - a short press (single click) of the AI button, or
  - holding the name card on the touchscreen for 2 seconds (idle screen only;
    one request per touch).
  Either way the screen shows "HELP REQUESTED" for 4 seconds.
- If a poll fails, the last screen stays up and a small red "Offline" badge
  appears until the server answers again.

## Configure

All settings live in one header,
[`components/app_config/include/pendant_config.h`](components/app_config/include/pendant_config.h):
`PENDANT_BASE_URL`, `PENDANT_WIFI_SSID`, `PENDANT_WIFI_PASSWORD` (and
`PENDANT_DEVICE_ID`). The committed file has placeholders only. Put real values
in `pendant_config_local.h` next to it (copy the `.example`); that file is
gitignored and overrides the placeholders. If the SSID stays as the
placeholder, the firmware uses the Wi-Fi network saved in Vibe Mode.

`BASE_URL` can be `http://` or `https://` (public CA certificates). The state
response must be under 1 KiB. Only printable ASCII text renders.

## Build, preview and install

From the workspace root with the pinned ESP-IDF activated:

```sh
python3 submodule/esp-mosaico-utils/mosaico-tools/skills/idf-low-noise-build/scripts/idf_low_noise_build.py --project projects/demenclear_pendant build
python mosaico.py project sim --project projects/demenclear_pendant --interactive
python mosaico.py recover
python mosaico.py iris system-update --project projects/demenclear_pendant
```

The simulator cycles sample data through all screens every 4 seconds; press
and hold the idle card for 2 seconds to see a help request in its log. Run
`recover` before the first install on a blank or unverified device. Use
`system-update` for the first install and when resources change.

## Layout

- `main`: composition root. Wires display, AI button, motor, network and UI.
- `components/app_net`: Wi-Fi, the 1 s state poll, buzz detection and the help
  POST. Owns its task; the UI reads value snapshots under a mutex.
- `components/app_pendant`: portable UI controller (screens, text wrap,
  2 s hold, banner). Shared by device and simulator.
- `components/app_pendant/host`: simulator adapter with sample data.
- `components/app_pendant/ui/main.json`: the scene.
- `components/app_display`: BSP display and touch setup.
- `components/app_config`: `pendant_config.h` and the Vibe Mode Wi-Fi reader.

Dependency direction: `main -> app_pendant -> ESP-GSP`, `main -> app_net ->
app_config`, `main -> app_display -> BSP`. No component depends on `main`.

## Not yet verified on hardware

The firmware builds and the UI logic runs in the simulator. Still to check on a
real board: Wi-Fi join, the HTTP calls against the real server, motor strength
for a 300 ms pulse, AI button click timing, and touch hold on the physical
screen.

## Where this copy builds

This folder is a copy of `projects/demenclear_pendant` from an
[esp-mosaico-vibe](https://github.com/esp-mosaico/esp-mosaico-vibe) workspace.
Its CMake files reach `../../submodule/esp-mosaico-utils` and
`../../submodule/esp-mosaico-bsp`, so place it under `projects/` in that
workspace (with its submodules initialized) to build it.

## Board voice status

Voice on the board (SPEC 9.2) is not in this firmware. The demo uses the phone
page for voice. Work in progress lives on branch `wip/agora-voice` of the app's
own git repo (`esp-mosaico-vibe/projects/demenclear_pendant`, not copied here):

- `components/app_voice`: fetches `whip_url` and `whip_token` from
  `BASE_URL/api/device/config`, joins the Agora channel over duplex WHIP at
  boot with no button (Opus 16 kHz mono, mic up, speaker down), and rejoins
  with a fresh token whenever the session drops. Adapted from
  `solutions/agora_demo` in espressif/esp-webrtc-solution, using the Mosaico
  board's microphone and speaker codec handles.
- `main` starts it after the network service; screens, AI Button and polling
  are unchanged.

Blocker: that branch does not build. Espressif's WebRTC stack (`esp_webrtc`)
requires `esp_capture`, and every `esp_capture` release needs the audio driver
`esp_codec_dev` ~2.0. The ESP-Mosaico board package pins `esp_codec_dev` ~1.6,
so the dependency solver refuses the combination. Moving the board package to
the 2.x audio driver (and re-checking its ES8311 microphone and speaker code) is
the next step. Never verified: the WHIP token against Agora, the audio path,
and echo (echo cancellation was left out to keep the port small).
