# Bambutton S3 – Bambuddy plate-clear button for the ESP32-S3 SuperMini

One board, works with [Bambuddy](https://github.com/maziggy/bambuddy). No wiring, no soldering, no extra parts.

![ESP32-S3 SuperMini](https://img.shields.io/badge/board-ESP32--S3%20SuperMini-E7352C?logo=espressif&logoColor=white)
![MicroPython](https://img.shields.io/badge/MicroPython-1.28-2B2728?logo=micropython&logoColor=white)
![Bambuddy](https://img.shields.io/badge/works%20with-Bambuddy-00AE42)
[![MakerWorld](https://img.shields.io/badge/print%20the%20box-MakerWorld-00AE42)](https://makerworld.com/en/models/3720326-bambutton-s3-button-box-for-esp32-s3-supermini)

![Two Bambutton S3 boxes: check-mark and clear-plate icons](assets/bambutton-s3.jpg)

A fork of [Bambutton](https://github.com/EdwardChamberlain/Bambutton) by Edward Chamberlain.
The board's own **BOOT button** is the plate-clear button 🔘 and its onboard **RGB LED** shows the
printer status 💡. Flash it, put it in the printed box, plug it into the printer's USB port.

## ✨ Highlights

- 🔘 **BOOT is the button**: a flexure pad in the lid presses it, nothing to wire.
- 🌈 **RGB status LED** with a colour for every printer state.
- ⚡ **Instant updates** over Bambuddy's websocket, with polling as fallback.
- 📶 **Tolerant of a flaky Wi-Fi**: DNS fallback, and no red alarm for a single failed request.
- 🌡️ **Runs cooler**: Wi-Fi power saving, about 74 °C → 49 °C on my board.
- 🖨️ **Printable box** on [MakerWorld](https://makerworld.com/en/models/3720326-bambutton-s3-button-box-for-esp32-s3-supermini).

## 🚦 LED colour code

The LED shows the first state in this list that applies:

| | LED | Meaning |
|:-:|---|---|
| 🔴 | red, solid | Wi-Fi down |
| 🔴 | red, fast blink | Bambuddy unreachable for more than 30 s, or the configuration is incomplete |
| ⚫ | off | printer not connected to Bambuddy |
| 🟢 | green, fast blink | BOOT pressed, waiting for Bambuddy to confirm |
| 🟠 | orange, fade in and out (1 s up, 1 s down, 0.25 s dark) | **plate to clear**: clear it and press BOOT |
| 🔵 | blue, slow fade (2 s up, 2 s down, 0.5 s dark) | printing (`PREPARE`, `SLICING`, `RUNNING`, `PAUSE`) |
| 🟢 | green, solid | idle, printer chamber light on |
| ⚫ | off | idle, printer chamber light off |

The idle LED follows the printer's chamber light, so switching the light off at night also
switches the button off. 🌙

<a id="how-it-works"></a>

## ⚙️ How it works

1. 📶 At boot the board joins your Wi-Fi. If it cannot, it opens a setup access point (see
   [Web page](#web-page)).
2. 👀 It follows the printer through Bambuddy. With `"api": {"push": true}` it opens Bambuddy's
   websocket (`POST /auth/ws-token`, then `/api/v1/ws`) and receives the printer status as soon as
   it changes; while the stream is alive, polling is skipped. If the stream drops or stays silent
   for 60 s, the board falls back to polling `/printers/{id}/status` every
   `poll_interval_seconds` and retries the stream every 30 s. Without `push` it only polls.
3. 🟠 When a print finishes and Bambuddy reports `awaiting_plate_clear`, the LED fades orange.
4. 🔘 Clear the plate and press BOOT. The LED blinks green fast while the board sends the plate-clear
   request to Bambuddy; when Bambuddy confirms, the LED goes to the idle colour and the next queued
   job can start. If the request fails, the board checks the printer status and retries; the
   green blink continues until the press is confirmed or no longer needed.
5. Pressing BOOT when no plate is waiting to be cleared does nothing.

## 🧩 Hardware

### 🛒 Parts

- **ESP32-S3 SuperMini**, the version with the WS2812 RGB LED on GPIO48. Nothing else goes on
  the board: no button, no LED, no resistors.
- A **data USB-C cable** for flashing.
- **Bambuddy** running on your network, with an API key.

### 🖨️ Printed box

The box is on [MakerWorld](https://makerworld.com/en/models/3720326-bambutton-s3-button-box-for-esp32-s3-supermini).
It holds the bare board: a flexure pad in the lid presses BOOT, and a white window in the lid sits
over the RGB LED.

- PLA. The flexure hinge and the snap fit are sized for PLA.
- The box prints on its floor, the lid upside down, without supports.
- The icons, the Bambuddy logo and the LED window are colour inlays in the top layers of the lid.
  Keep the window a light colour, or the LED will be hard to see.
- Assembled size: 24.2 x 29.5 x 8.3 mm.

### 🔧 Assembly

1. Flash the board (see [Flashing](#flashing)) and check that the LED lights up.
2. Put the board in the box with the USB-C port in the opening.
3. Press the lid on until it clicks.
4. Press the pad: you should feel the BOOT button click.

### 🔋 Power

- Any USB port works: the printer's own USB port, or a USB charger next to it.
- Flashing needs a data cable. Once the board is configured, a charge-only cable is enough.

<a id="flashing"></a>

## 🔌 Flashing

> [!WARNING]
> Flash this fork over USB only. Do not use the upstream setup assistant or the **Check official
> release** button on the board's web page: both install the upstream ESP32-C3 release over this
> fork. This fork's files are also larger than the OTA bundle limit (98,304 bytes), which is why
> `tests/test_validate_ota_bundle.py` fails.

### 1. Install the tools

You need Python 3 and a data USB-C cable.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 2. Write MicroPython

1. Download MicroPython for the S3 (`ESP32_GENERIC_S3`, tested with v1.28.0) from
   <https://micropython.org/download/ESP32_GENERIC_S3/>.
2. Connect the board. If it does not show up as a serial port, hold BOOT, press and release RST,
   then release BOOT to enter the bootloader.
3. Erase the flash and write MicroPython (replace the port and the file name with yours):

   ```bash
   python -m esptool --chip esp32s3 --port /dev/tty.usbmodemXXXX erase_flash
   python -m esptool --chip esp32s3 --port /dev/tty.usbmodemXXXX write_flash -z 0x0 ESP32_GENERIC_S3-<version>.bin
   ```

### 3. Copy the application

Prepare `micro/config.json` as described in [Configuration](#configuration), then copy the
application and the configuration and reset the board:

```bash
python scripts/push_micro.py --clean --device /dev/tty.usbmodemXXXX
```

`mpremote` usually finds the port on its own; pass `--device` when it does not.

### Updating

`--clean` wipes the board, configuration included. Back the configuration up first, then copy it
back:

```bash
python scripts/grab_config.py --device /dev/tty.usbmodemXXXX
python scripts/push_micro.py --clean --no-reset --device /dev/tty.usbmodemXXXX
mpremote connect /dev/tty.usbmodemXXXX cp "grabbed configs/<backup>.json" :config.json + reset
```

`grab_config.py` saves a timestamped copy in `grabbed configs/`, which Git ignores because it
contains your Wi-Fi password and API key. Keep these files private.

To change only the configuration:

```bash
mpremote cp micro/config.json :
mpremote reset
```

### Logs

🪵 Open the serial port at 115200 baud (for example `mpremote connect <port> repl`), press Ctrl-C
twice and then Ctrl-D for a soft reboot. Each press logs `Plate clear took N ms, resolved: True|False`.

To run the application from your computer instead of auto-starting it on the board:

```bash
python scripts/push_micro.py --clean --no-main
python scripts/run_main.py
```

<a id="configuration"></a>

## 🛠️ Configuration

Copy [`micro/config_s3_supermini_example.json`](micro/config_s3_supermini_example.json) to
`micro/config.json` and fill in:

| Field | What to put |
|---|---|
| `wifi.ssid`, `wifi.password` | your 2.4 GHz Wi-Fi network |
| `wifi.hostname` | the board's name on the network, also used as the setup access point name |
| `api.base_url` | `http://<bambuddy-host>:<port>/api/v1` |
| `api.key` | a Bambuddy API key |
| `printer.id` | the printer's ID in Bambuddy |
| `web.password` | password of the board's web page (user `admin`) |

The S3-specific fields are already set in the example:

| Field | Value | Meaning |
|---|---|---|
| `led.pin` | `48` | GPIO of the onboard WS2812 |
| `led.type` | `"neopixel"` | RGB LED; `"gpio"` drives a plain LED instead |
| `led.order` | `"rgb"` | colour order of the WS2812; default `"grb"`. On my board red and green were swapped with `"grb"`: if the idle light shows red, switch it |
| `led.brightness` | `80` | 1-255 |
| `button.pin` | `0` | BOOT button |
| `button.pull` / `button.trigger` | `"up"` / `"falling"` | BOOT pulls GPIO0 to ground when pressed |
| `api.push` | `true` | use Bambuddy's websocket; omit or `false` to poll only |

<a id="web-page"></a>

## 🌐 Web page

📡 If the board cannot join the Wi-Fi, it opens its own access point, named after
`wifi.hostname`, with the password in `wifi.ap_password` (`bambutton` by default). Connect to it
and open `http://192.168.4.1/`.

Once the board is on your Wi-Fi, open its hostname or IP address. Log in as `admin` with
`web.password`. The page edits the Wi-Fi, Bambuddy API, printer and pin settings, can load the
printer list from Bambuddy, and has a debug page with the runtime state (secrets are never shown).
It keeps the S3-specific fields as they are.

## 🔀 What changes compared to upstream

- **ESP32-S3 support.** The firmware detects the S3 at runtime and accepts its usable GPIOs
  (0-18, 21, 38-48; 19 and 20 are USB, 26-37 are flash and PSRAM).
- **RGB status LED** (`led.type: "neopixel"`), animated in its own thread so network requests do
  not freeze it.
- **Websocket push** from Bambuddy (opt-in), described in [How it works](#how-it-works).
- **Lighter HTTP client** for `http://` URLs, built on `recv()`: `urequests`' `readline()` blocked
  the interpreter for about 310 ms per request.
- **More tolerant of a flaky network**: the last good DNS answer is reused when a lookup fails, and
  one failed request no longer turns the LED red; only 30 s without any answer does.
- **Runs cooler**: Wi-Fi power saving and 11 dBm TX power. On my board the chip went from about
  74 °C to about 49 °C.

## 🧪 Development

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
flake8 micro tests
```

The three tests in `tests/test_validate_ota_bundle.py` fail on purpose: this fork's files are
larger than the OTA bundle limit.

## 🙏 Credits

Based on [Bambutton](https://github.com/EdwardChamberlain/Bambutton) by Edward Chamberlain, which
runs on an ESP32-C3 with an external LED button.
