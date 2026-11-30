import machine
import time
import bambuddy_api
import config_loader
import gpio_button
import led_flasher
import ota_manager
import wifi
import periodic_timer
import web_config


config = config_loader.load_config()

# -- Runtime Flags ---
PRINTER_AWAITING_PLATE_CLEAR = False
PENDING_BUTTON_PRESS = False
BUTTON_PRESS_NEEDS_RECONCILIATION = False
BUTTON_PRESS_RETRY_AT_MS = None
CHAMBER_LIGHT_IS_ON = True
BAMBUDDY_FAILING = False
LAST_BAMBUDDY_OK_MS = None
BAMBUDDY_GRACE_MS = 30_000
status_stream = None
PRINTER_CONNECTED = True
PRINTER_IS_PRINTING = False
ACTIVE_PRINT_STATES = ("PREPARE", "SLICING", "RUNNING", "PAUSE")
PRINTER_STATUS_UPDATE_REQUIRED = True
network = None
BUTTON_PRESS_RETRY_DELAY_MS = 5_000
AP_RETRY_INTERVAL_MS = wifi.AP_RETRY_INTERVAL_SECONDS * 1000


def should_flash_connection_failure():
    # Keep the connection failure indication active during boot, before the
    # Wi-Fi helper has been created, and whenever the interface drops later.
    return network is None or not network.is_connected()


def should_flash_plate_clear():
    return PRINTER_AWAITING_PLATE_CLEAR or PENDING_BUTTON_PRESS


# Feed this from the main loop and during each bounded Wi-Fi attempt/backoff.
# If a request or the networking stack blocks, the board will reboot.
watchdog = machine.WDT(timeout=60_000)


def bambuddy_reachable():
    # One slow or failed request is not an outage: show red only after
    # BAMBUDDY_GRACE_MS without any successful answer or live push stream.
    if status_stream is not None and status_stream.alive():
        return True
    if LAST_BAMBUDDY_OK_MS is None:
        return False
    return not BAMBUDDY_FAILING or time.ticks_diff(
        time.ticks_ms(), LAST_BAMBUDDY_OK_MS) < BAMBUDDY_GRACE_MS


def mark_bambuddy_ok():
    global BAMBUDDY_FAILING, LAST_BAMBUDDY_OK_MS
    BAMBUDDY_FAILING = False
    LAST_BAMBUDDY_OK_MS = time.ticks_ms()


# -- Initialize LED flasher ---
def rgb_led_state():
    L = led_flasher
    if network is None or not network.is_connected():
        return L.RED, L.SOLID, 0
    if not bambuddy_reachable():
        return L.RED, L.BLINK, 250
    if not PRINTER_CONNECTED:
        return L.OFF, L.SOLID, 0
    if PENDING_BUTTON_PRESS:
        return L.GREEN, L.BLINK, 250
    if should_flash_plate_clear():
        return L.ORANGE, L.PULSE, 2250
    if PRINTER_IS_PRINTING:
        return L.BLUE, L.PULSE, 4500, 500
    if CHAMBER_LIGHT_IS_ON:
        return L.GREEN, L.SOLID, 0
    return L.OFF, L.SOLID, 0


if config["led"].get("type", "gpio") == "neopixel":
    flasher = led_flasher.RgbStatusLed(
        pin_number=config["led"]["pin"],
        state_fn=rgb_led_state,
        brightness=config["led"].get("brightness", 64),
        rgb_order=config["led"].get("order", "grb") == "rgb",
    )
else:
    flasher = led_flasher.LedFlasher(
        pin_number=config["led"]["pin"],
        should_flash=should_flash_plate_clear,
        interval_ms=config["led"]["flash_interval_ms"],
        inactive_value=lambda: CHAMBER_LIGHT_IS_ON,
        fast_should_flash=should_flash_connection_failure,
    )
flasher.start()


# -- Button handler ---
def IRQ_button_press(pin):
    global PENDING_BUTTON_PRESS
    global PRINTER_AWAITING_PLATE_CLEAR
    global BUTTON_PRESS_NEEDS_RECONCILIATION, BUTTON_PRESS_RETRY_AT_MS

    # Keep the interrupt allocation-free and retain one intent until confirmed.
    if PRINTER_AWAITING_PLATE_CLEAR:
        PRINTER_AWAITING_PLATE_CLEAR = False
        PENDING_BUTTON_PRESS = True
        BUTTON_PRESS_NEEDS_RECONCILIATION = False
        BUTTON_PRESS_RETRY_AT_MS = None


button = gpio_button.GPIOButton(
    pin_number=config["button"]["pin"],
    on_press=IRQ_button_press,
    debounce_ms=config["button"]["debounce_ms"],
    pull=config["button"]["pull"],
    trigger=config["button"]["trigger"],
)
button.start()


# -- Connect to Wi-Fi --
network = wifi.WiFi(
    ssid=config["wifi"]["ssid"],
    password=config["wifi"]["password"],
    hostname=config["wifi"].get("hostname", wifi.DEFAULT_HOSTNAME),
    ap_password=config["wifi"].get("ap_password", wifi.DEFAULT_AP_PASSWORD),
    status_led=None,
    timeout_seconds=config["wifi"]["timeout_seconds"],
)
printer_api_ready = config_loader.is_runtime_config_ready(config)
if printer_api_ready:
    network.connect_with_fallback(watchdog_feed=watchdog.feed)
else:
    # Keep the setup UI reachable until a complete, explicit printer
    # configuration has been saved. In particular, do not poll or clear the
    # baked-in/default printer ID while settings are incomplete.
    network.start_access_point()
if network.is_ap_mode():
    print("Wi-Fi unavailable; connect to the setup access point to update settings")
    flasher.on()
last_ap_retry_ms = time.ticks_ms()

# -- Initialize API client --
api = bambuddy_api.BambuddyAPI(
    config["api"]["key"],
    config["api"]["base_url"],
    config["api"]["request_timeout_seconds"],
)


# Push updates from Bambuddy's websocket; polling is the fallback.
if (
    printer_api_ready
    and config["api"].get("push") is True
    and config["api"]["base_url"].startswith("http://")
):
    import api as api_module

    status_stream = api_module.StatusStream(
        config["api"]["base_url"], config["api"]["key"], config["printer"]["id"]
    )
STREAM_RETRY_MS = 30_000
last_stream_attempt_ms = time.ticks_add(time.ticks_ms(), -STREAM_RETRY_MS)


# --- Setup Polling Loop ---
def IRQ_printer_update_tick():
    global PRINTER_STATUS_UPDATE_REQUIRED
    if status_stream is not None and status_stream.alive():
        return
    PRINTER_STATUS_UPDATE_REQUIRED = True


def handle_status_stream():
    global last_stream_attempt_ms
    if status_stream.sock is not None and not status_stream.alive():
        status_stream.close()
        print("Bambuddy push silent for 60 s; reconnecting")
        last_stream_attempt_ms = time.ticks_add(time.ticks_ms(), -STREAM_RETRY_MS)
    if status_stream.sock is None:
        if time.ticks_diff(time.ticks_ms(), last_stream_attempt_ms) < STREAM_RETRY_MS:
            return
        last_stream_attempt_ms = time.ticks_ms()
        try:
            status_stream.connect(config["api"]["request_timeout_seconds"])
            print("Bambuddy push connected")
        except Exception as exc:
            print("Bambuddy push unavailable:", exc)
            return
    try:
        data = status_stream.poll()
    except Exception as exc:
        status_stream.close()
        print("Bambuddy push dropped:", exc)
        return
    if data is not None:
        apply_printer_status(data)
        mark_bambuddy_ok()
        print(
            "Push: awaiting plate clear:", PRINTER_AWAITING_PLATE_CLEAR,
            "Chamber light is on:", CHAMBER_LIGHT_IS_ON,
        )


poll_timer = periodic_timer.PeriodicTimer(
    period_ms=config["printer"]["poll_interval_seconds"] * 1000,
    callback=IRQ_printer_update_tick,
)
poll_timer.start()


# --- Main loop handlers ---
def with_network_connection(request):
    if network.is_ap_mode():
        raise RuntimeError("Wi-Fi setup access point is active")

    network.ensure_connected(watchdog_feed=watchdog.feed, fallback_to_ap=True)
    if network.is_ap_mode():
        raise RuntimeError("Wi-Fi setup access point is active")
    return request()


def handle_pending_button_press():
    global PENDING_BUTTON_PRESS, BUTTON_PRESS_NEEDS_RECONCILIATION
    global BUTTON_PRESS_RETRY_AT_MS
    global PRINTER_AWAITING_PLATE_CLEAR, PRINTER_STATUS_UPDATE_REQUIRED

    if not PENDING_BUTTON_PRESS:
        return
    if (
        BUTTON_PRESS_RETRY_AT_MS is not None
        and time.ticks_diff(BUTTON_PRESS_RETRY_AT_MS, time.ticks_ms()) > 0
    ):
        return

    if not printer_api_ready:
        PENDING_BUTTON_PRESS = False
        return

    try:
        if BUTTON_PRESS_NEEDS_RECONCILIATION:
            response = with_network_connection(
                lambda: api.get_printer_status(config["printer"]["id"])
            )
            apply_printer_status(response)
            BUTTON_PRESS_NEEDS_RECONCILIATION = False
            if not PENDING_BUTTON_PRESS:
                return

        started_ms = time.ticks_ms()
        outcome = with_network_connection(
            lambda: api.clear_plate_with_reconciliation(config["printer"]["id"])
        )
        print(
            "Plate clear took", time.ticks_diff(time.ticks_ms(), started_ms),
            "ms, resolved:", outcome["resolved"],
        )
        if outcome["status"] is not None:
            apply_printer_status(outcome["status"])
        if outcome["resolved"]:
            PENDING_BUTTON_PRESS = False
            PRINTER_AWAITING_PLATE_CLEAR = False
            BUTTON_PRESS_NEEDS_RECONCILIATION = False
            BUTTON_PRESS_RETRY_AT_MS = None
            PRINTER_STATUS_UPDATE_REQUIRED = outcome["status"] is None
            return

        print("Plate-clear request was not applied:", outcome["request_error"])
        BUTTON_PRESS_RETRY_AT_MS = time.ticks_add(
            time.ticks_ms(), BUTTON_PRESS_RETRY_DELAY_MS
        )

    except Exception as exc:
        print("Failed to send plate clear request:", exc)
        BUTTON_PRESS_NEEDS_RECONCILIATION = True
        BUTTON_PRESS_RETRY_AT_MS = time.ticks_add(
            time.ticks_ms(), BUTTON_PRESS_RETRY_DELAY_MS
        )
        PRINTER_STATUS_UPDATE_REQUIRED = True


def apply_printer_status(response):
    global PRINTER_AWAITING_PLATE_CLEAR, CHAMBER_LIGHT_IS_ON
    global PENDING_BUTTON_PRESS, BUTTON_PRESS_NEEDS_RECONCILIATION
    global PRINTER_CONNECTED, PRINTER_IS_PRINTING

    PRINTER_AWAITING_PLATE_CLEAR = response["awaiting_plate_clear"]
    CHAMBER_LIGHT_IS_ON = response["chamber_light"]
    PRINTER_CONNECTED = response.get("connected", True)
    PRINTER_IS_PRINTING = response.get("state") in ACTIVE_PRINT_STATES
    if PENDING_BUTTON_PRESS:
        if PRINTER_AWAITING_PLATE_CLEAR:
            BUTTON_PRESS_NEEDS_RECONCILIATION = False
        else:
            PENDING_BUTTON_PRESS = False
            BUTTON_PRESS_NEEDS_RECONCILIATION = False


def handle_printer_status_update():
    global PRINTER_STATUS_UPDATE_REQUIRED, BAMBUDDY_FAILING

    if not printer_api_ready:
        PRINTER_STATUS_UPDATE_REQUIRED = False
        return

    try:
        response = with_network_connection(
            lambda: api.get_printer_status(config["printer"]["id"])
        )
        apply_printer_status(response)
        mark_bambuddy_ok()

        print(
            "Printer awaiting plate clear:",
            PRINTER_AWAITING_PLATE_CLEAR,
            "Chamber light is on:",
            CHAMBER_LIGHT_IS_ON,
        )

    except Exception as exc:
        BAMBUDDY_FAILING = True
        print("Failed to fetch printer status:", exc)

    PRINTER_STATUS_UPDATE_REQUIRED = False


def debug_status():
    try:
        network_config = network.ifconfig()
    except Exception as exc:
        network_config = ("unavailable: {}".format(exc),)

    status = {
        "Network mode": network.mode(),
        "Wi-Fi connected": network.is_connected(),
        "IP address": network_config[0] if network_config else "unavailable",
        "Awaiting plate clear": PRINTER_AWAITING_PLATE_CLEAR,
        "Button press pending": PENDING_BUTTON_PRESS,
        "Chamber light on": CHAMBER_LIGHT_IS_ON,
        "Status update pending": PRINTER_STATUS_UPDATE_REQUIRED,
    }
    status.update({
        "Application version": ota_manager.OTAUpdateManager().status().get(
            "current_version", "legacy"
        ),
    })
    return status


try:
    update_manager = ota_manager.OTAUpdateManager(reset=machine.reset)
    web_server = web_config.WebConfigServer(
        config=config,
        api=api,
        status_provider=debug_status,
        update_manager=update_manager,
    )
    print("Web configuration available at http://{}/".format(network.ifconfig()[0]))
except Exception as exc:
    update_manager = ota_manager.OTAUpdateManager(reset=machine.reset)
    web_server = None
    print("Web configuration server unavailable:", exc)

# -- Main loop --
boot_confirmed = False
while True:
    watchdog.feed()

    restart_requested = web_server is not None and web_server.poll()

    if (
        network.is_ap_mode()
        and time.ticks_diff(time.ticks_ms(), last_ap_retry_ms)
        >= AP_RETRY_INTERVAL_MS
    ):
        network.retry_station_from_access_point(watchdog_feed=watchdog.feed)
        last_ap_retry_ms = time.ticks_ms()

    # Push button press to API if pending
    if not restart_requested and not network.is_ap_mode() and PENDING_BUTTON_PRESS:
        handle_pending_button_press()

    # Check printer status
    if (
        not restart_requested
        and not network.is_ap_mode()
        and PRINTER_STATUS_UPDATE_REQUIRED
    ):
        handle_printer_status_update()

    if (
        status_stream is not None
        and not restart_requested
        and network.is_connected()
    ):
        handle_status_stream()

    # Confirm only after services have initialized and the first complete main
    # loop pass has run. An early runtime exception or watchdog reset remains
    # eligible for bootloader rollback.
    if web_server is not None and not boot_confirmed:
        update_manager.confirm_boot()
        boot_confirmed = True

    if restart_requested:
        print("Restart requested")
        time.sleep_ms(100)
        machine.reset()

    time.sleep_ms(25)
