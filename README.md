# 🟢 Bambutton S3

**A plate-clear button for [Bambuddy](https://github.com/maziggy/bambuddy) on a single ESP32-S3 SuperMini.**
No wiring, no soldering, no extra parts.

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

## ⚙️ How it works

1. 📶 At boot the board joins your Wi-Fi. If it cannot, it opens the setup access point described in
   [Web GUI](#web-gui).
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
> The release setup assistant and the web page's OTA update install the upstream ESP32-C3 release:
> do not use them with this fork. This fork's files are also larger than the OTA bundle limit
> (98,304 bytes), which is why `tests/test_validate_ota_bundle.py` fails. Flash over USB.

1. Set up the Python environment as in [Manual Flashing](#manual-flashing).
2. Download MicroPython for the S3 (`ESP32_GENERIC_S3`, tested with v1.28.0) from
   <https://micropython.org/download/ESP32_GENERIC_S3/>.
3. Connect the board with a data USB cable. If it does not show up as a serial port, hold BOOT,
   press and release RST, then release BOOT to enter the bootloader.
4. Erase the flash and write MicroPython (replace the port and the file name with yours):

   ```bash
   python -m esptool --chip esp32s3 --port /dev/tty.usbmodemXXXX erase_flash
   python -m esptool --chip esp32s3 --port /dev/tty.usbmodemXXXX write_flash -z 0x0 ESP32_GENERIC_S3-<version>.bin
   ```

5. Prepare `micro/config.json` as described in [Configuration](#configuration) below, then copy
   the application and reset the board:

   ```bash
   python scripts/push_micro.py --clean --device /dev/tty.usbmodemXXXX
   ```

To update the code later without losing the settings on the board, back the configuration up
first, because `--clean` replaces it:

```bash
python scripts/grab_config.py --device /dev/tty.usbmodemXXXX
python scripts/push_micro.py --clean --no-reset --device /dev/tty.usbmodemXXXX
mpremote connect /dev/tty.usbmodemXXXX cp "grabbed configs/<backup>.json" :config.json + reset
```

🪵 To read the logs, open the serial port at 115200 baud (for example `mpremote connect <port> repl`),
press Ctrl-C twice and then Ctrl-D for a soft reboot. Each press logs
`Plate clear took N ms, resolved: True|False`.

<a id="configuration"></a>

## 🛠️ Configuration

Start from [`micro/config_s3_supermini_example.json`](micro/config_s3_supermini_example.json): copy
it to `micro/config.json` and fill in the Wi-Fi network, the Bambuddy API URL and key, the printer
ID and a web password. Fields added by this fork:

| Field | Value on the S3 SuperMini | Meaning |
|---|---|---|
| `led.pin` | `48` | GPIO of the onboard WS2812 |
| `led.type` | `"neopixel"` | `"gpio"` (default) drives a plain LED as upstream |
| `led.order` | `"rgb"` | colour order of the WS2812; default `"grb"`. On my board red and green were swapped with `"grb"`: if the idle light shows red, switch it |
| `led.brightness` | `80` | 1-255 |
| `button.pin` | `0` | BOOT button |
| `button.pull` / `button.trigger` | `"up"` / `"falling"` | BOOT pulls GPIO0 to ground when pressed |
| `api.push` | `true` | use Bambuddy's websocket; omit or `false` to poll only |

The web page edits the Wi-Fi, API, printer and pin settings and keeps the fields above as they are.

## 🔀 What changes compared to upstream

- **ESP32-S3 support.** The firmware detects the S3 at runtime and accepts its usable GPIOs
  (0-18, 21, 38-48; 19 and 20 are USB, 26-37 are flash and PSRAM). On the ESP32-C3 nothing changes.
- **RGB status LED** (`led.type: "neopixel"`), animated in its own thread so network requests do
  not freeze it.
- **Websocket push** from Bambuddy (opt-in), described above.
- **Lighter HTTP client** for `http://` URLs, built on `recv()`: `urequests`' `readline()` blocked
  the interpreter for about 310 ms per request.
- **More tolerant of a flaky network**: the last good DNS answer is reused when a lookup fails, and
  one failed request no longer turns the LED red; only 30 s without any answer does.
- **Runs cooler**: Wi-Fi power saving and 11 dBm TX power. On my board the chip went from about
  74 °C to about 49 °C.

---

# 📚 Upstream documentation (ESP32-C3 build)

Everything below is the original Bambutton documentation for the ESP32-C3 build with an external
LED button. It still applies to that build, which this fork keeps working.

Bambutton turns a small ESP32-C3 board into a dedicated wireless control for your printer. The LED ring flashes to show when a plate needs clearing, and one button press marks the plate as clear in Bambuddy so the next queued job can be despatched automatically.

It gives each printer a simple shop-floor control that is easy to see, quick to press, and smoother than opening the Bambuddy interface every time.

## Contents

- [Flashing Tool](#flashing-tool)
- [Manual Flashing](#manual-flashing)
  - [Configure the board](#configure-the-board)
  - [Run without auto-start](#run-without-auto-start)
- [Web GUI](#web-gui)
- [Release Packaging](#release-packaging)
- [Hardware (ESP32-C3 build)](#hardware-esp32-c3-build)
  - [Purchased Parts](#purchased-parts)
  - [Printed Parts](#printed-parts)
  - [Wiring Notes](#wiring-notes)

## Flashing Tool

For the simplest setup, download the [latest release](https://github.com/EdwardChamberlain/Bambutton/releases/latest)
and run the Bambutton setup assistant. It detects the connected ESP32-C3 automatically, flashes the bundled
MicroPython firmware and application files, and offers two setup modes:

- **Web GUI setup** flashes the board without a saved configuration. Configure
  it from the board's web page after flashing.
- **Config-based setup** flashes an existing `config.json`. The assistant can
  save an example configuration for you to edit first. Enable **Randomise
  hostname for each board** to append a fresh four-character suffix to the
  configured hostname for each flash, which avoids hostname conflicts when
  provisioning multiple boards from the same file.

The release tool does not require Python, `mpremote`, or `esptool`. Connect the
board with a data-capable USB cable before starting the flash.

To run the assistant from source during development:

```bash
python -m pip install -r requirements.txt
python src/bambutton_config_gui.py
```

## Manual Flashing

Use this route for development or when you prefer the command line. You need
Python, a data-capable USB cable, and an ESP32-C3 connected over USB.

Create and activate a virtual environment, then install the flashing tools:

```bash
python -m venv .venv
```

On macOS or Linux, activate it with:

```bash
source .venv/bin/activate
```

On Windows PowerShell, activate it with:

```powershell
.venv\Scripts\Activate.ps1
```

Then install the flashing tools:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Configure the board

Edit `micro/config.json` with the Wi-Fi network, Bambuddy API URL and key, the
printer ID, and any hardware pin changes. The default wiring is GPIO 3 for the
LED and GPIO 4 for the button. `micro/config_example.json` is a clean template
if you need one.

Erase the board, flash the bundled ESP32-C3 MicroPython firmware, and copy the
application files:

```bash
python -m esptool --chip esp32c3 --port /dev/tty.usbmodemXXXX erase_flash
python -m esptool --chip esp32c3 --port /dev/tty.usbmodemXXXX write_flash -z 0x0 firmware/ESP32_GENERIC_C3-20260406-v1.28.0.bin
python scripts/push_micro.py --clean
```

Replace `/dev/tty.usbmodemXXXX` with the board's serial port. `mpremote` can
usually find the port automatically; if it cannot, pass it to the copy script:

```bash
python scripts/push_micro.py --clean --device /dev/tty.usbmodemXXXX
```

The copy script resets the board when it finishes. To update only the
configuration later:

```bash
mpremote cp micro/config.json :
mpremote reset
```

The repository includes a firmware image for the ESP32-C3 Generic board. Check
the [latest MicroPython ESP32-C3 release](https://micropython.org/download/ESP32_GENERIC_C3/)
if you want to use a newer compatible image.

### Grab the board configuration

To back up the connected board's current `config.json` with `mpremote`, run:

```bash
python scripts/grab_config.py
```

If automatic port detection is unavailable, select the device explicitly:

```bash
python scripts/grab_config.py --device /dev/tty.usbmodemXXXX
```

The script prints the saved path in the repository's `grabbed configs` folder,
which it creates automatically. Each capture has a timestamp and a unique
suffix, so earlier downloads are preserved. The output location is the same
when the script is invoked from another working directory. Failed downloads
are removed.

Grabbing a configuration leaves the files on the board and `micro/config.json`
unchanged. Downloaded configurations contain credentials, so `grabbed configs`
is ignored by Git. Keep these backups private.

### Run without auto-start

To copy support files without installing `main.py` as the board's auto-starting
application, then run it from the host:

```bash
python scripts/push_micro.py --clean --no-main
python scripts/run_main.py
```

Pass `--device /dev/tty.usbmodemXXXX` to either script when automatic port
detection is unavailable.

## Web GUI

After flashing with Web GUI setup, the board starts a setup access point when it
cannot connect to configured Wi-Fi. Connect to the board's wifi (for
example, `bambutton-ABCD`) with and use username `admin`, password `bambutton`, then open
`http://192.168.4.1/`. Enter the Wi-Fi, Bambuddy API,
printer, and pin settings and choose **Save and restart**.

Once connected to Wi-Fi, open the board's hostname or assigned IP address. The
page can load printers from Bambuddy and update the board without USB. The debug page reports
runtime state without exposing secrets.

### Application updates

The web page's application update section can check the latest official release
or stage a local `bambutton-ota.json` bundle. Updates are written to the
inactive application slot, verified using file sizes and SHA-256 hashes, and
activated by a crash-safe append-only slot pointer. The previous slot is retained until
the new application confirms a healthy boot, so interrupted transfers and failed
restarts roll back automatically. Wi-Fi, API, printer, and web settings remain
in `config.json` and are never part of an application update.

The first OTA-capable installation must be flashed over USB so the stable
bootloader and migration code are installed. The USB helper stages the complete
runtime before installing the boot hook, preserves an existing legacy
`main.py`, and migrates the application into slot A on the next boot. Full
MicroPython firmware updates still require USB flashing.

## Release Packaging

Package versions are derived from Git tags via `hatch-vcs`. A tag beginning with
`v` starts the GitHub release workflow:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The workflow attaches Windows and macOS setup-tool archives, the verified
`bambutton-ota.json` application bundle, plus a Python wheel and source
distribution. To build the Python distribution locally:

```bash
python -m pip install ".[dev]"
python -m build
```

Build an application bundle locally with:

```bash
python scripts/build_ota_bundle.py --version 0.2.0 --output dist/bambutton-ota.json
```

## Hardware (ESP32-C3 build)

### Purchased Parts

- [ESP32-C3 Super Mini](https://www.aliexpress.com/item/1005008805263277.html?spm=a2g0o.order_list.order_list_main.5.61041802T9J6qU)
- [LED Button](https://www.aliexpress.com/item/1005004920346156.html?) - select the **16 mm, 3-6V momentary** option. The case and assembly instructions are designed for this button size.

### Printed Parts

The top and bottom housing files are available on [makerworld](https://makerworld.com/en/models/2747607-bambutton-on-machine-bambuddy-plate-tracking).

These parts are designed to fit the hardware listed above.

You can print the housing in any colour or material you like. I found it useful to apply a small piece of double-sided tape to the ESP32-C3 board to hold it in place during assembly.

The small alignment holes are designed to accept short pieces of 1.75 mm filament (6 mm should do it!), which can be used as simple dowel pins to align the top and bottom halves.

The housing can be secured with 4 × M3×12 cap head bolts. These may not be required if the filament dowels are a tight enough fit.

I have also included a printed tool for doing up the M16 nut on the button as otherwise it is a bit difficult!

### Wiring Notes

The default configuration matches this final wiring:

```text
GPIO3 -> LED -> GND
GPIO4 -> button -> 3V3
```

Use GPIO numbers, not physical pin positions.

#### Button wiring:
- Connect one side of the momentary switch to GPIO 4 or your configured pin.
- Connect the other side of the switch to 3V3.
- The firmware enables the ESP32-C3 internal pull-down, so the button reads low when idle and high when pressed.
- The interrupt is configured for the rising edge, so it triggers on button press.

#### LED wiring:
- The LED output defaults to GPIO 3.
- Wire GPIO 3 to the LED anode through a suitable current-limiting resistor, then wire the LED cathode to GND.
- If wiring the LED inside the external button, connect it only according to the button's voltage/current requirements.
- Do not feed 5V into an ESP32-C3 GPIO. ESP32-C3 GPIO is 3.3V logic.
- If the button LED needs more current than a GPIO can safely provide, drive it through a transistor/MOSFET instead of directly from the GPIO.

> Note: When Wi-Fi is unavailable, the LED blinks at twice the plate-clear alert rate to show the connection failure. When connected, its standby state is tied to the printer's chamber light state, so turning off the printer light turns off the standby light on the button.

#### Power and USB:

- Use a data-capable USB cable for programming. Charge-only USB cables will power the board but will not appear to `mpremote`.
- Power the ESP32-C3 from USB during setup and flashing.
- Disconnect power before changing wiring.
- Once configured a "power only" cable will be ok as no data is transferred.
- You can power this from the P1S internal USB port.
