import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace


LED_FLASHER_PATH = Path(__file__).parents[1] / "micro" / "led_flasher.py"


def load_led_flasher_module(monkeypatch):
    class FakePin:
        OUT = "out"

        def __init__(self, pin_number, mode):
            self.pin_number = pin_number
            self.mode = mode
            self.state = 0

        def value(self, value=None):
            if value is not None:
                self.state = value
            return self.state

    class FakePeriodicTimer:
        def __init__(self, period_ms, callback):
            self.period_ms = period_ms
            self.callback = callback

        def start(self):
            pass

        def stop(self):
            pass

    monkeypatch.setitem(sys.modules, "machine", SimpleNamespace(Pin=FakePin))
    monkeypatch.setitem(
        sys.modules,
        "periodic_timer",
        SimpleNamespace(PeriodicTimer=FakePeriodicTimer),
    )

    spec = importlib.util.spec_from_file_location(
        "test_led_flasher_module", LED_FLASHER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_connection_failure_flashes_twice_as_fast_as_plate_clear(monkeypatch):
    led_flasher_module = load_led_flasher_module(monkeypatch)
    flasher = led_flasher_module.LedFlasher(
        pin_number=3,
        should_flash=lambda: False,
        fast_should_flash=lambda: True,
        interval_ms=250,
    )

    assert flasher.timer.period_ms == 125
    flasher._tick()
    assert flasher.led.value() == 1
    flasher._tick()
    assert flasher.led.value() == 0


def test_plate_clear_keeps_the_normal_flash_rate(monkeypatch):
    led_flasher_module = load_led_flasher_module(monkeypatch)
    flasher = led_flasher_module.LedFlasher(
        pin_number=3,
        should_flash=lambda: True,
        fast_should_flash=lambda: False,
        interval_ms=250,
    )

    assert flasher.timer.period_ms == 125
    flasher._tick()
    assert flasher.led.value() == 0
    flasher._tick()
    assert flasher.led.value() == 1
    flasher._tick()
    assert flasher.led.value() == 1
    flasher._tick()
    assert flasher.led.value() == 0


def test_flasher_without_fast_mode_keeps_its_existing_interval(monkeypatch):
    led_flasher_module = load_led_flasher_module(monkeypatch)
    flasher = led_flasher_module.LedFlasher(
        pin_number=3,
        should_flash=lambda: True,
        interval_ms=250,
    )

    assert flasher.timer.period_ms == 250
    flasher._tick()
    assert flasher.led.value() == 1


def load_rgb_led(monkeypatch, state, now_ms, order_rgb=False):
    led_flasher_module = load_led_flasher_module(monkeypatch)
    writes = []

    class FakeNeoPixel:
        ORDER = (1, 0, 2, 3)

        def __init__(self, pin, count):
            self.pixels = [(0, 0, 0)] * count

        def __setitem__(self, index, color):
            self.pixels[index] = color

        def write(self):
            writes.append(self.pixels[0])

    monkeypatch.setitem(sys.modules, "neopixel", SimpleNamespace(NeoPixel=FakeNeoPixel))
    monkeypatch.setattr(led_flasher_module.time, "ticks_ms", lambda: now_ms[0], raising=False)
    led = led_flasher_module.RgbStatusLed(
        48, lambda: state[0], brightness=255, rgb_order=order_rgb
    )
    return led_flasher_module, led, writes


def test_rgb_led_solid_blink_and_pulse(monkeypatch):
    state = [None]
    now = [0]
    m, led, writes = load_rgb_led(monkeypatch, state, now)

    state[0] = (m.RED, m.SOLID, 0)
    led._tick()
    assert writes[-1] == (255, 0, 0)

    state[0] = (m.BLUE, m.BLINK, 2000)
    now[0] = 500
    led._tick()
    assert writes[-1] == (0, 0, 255)
    now[0] = 1500
    led._tick()
    assert writes[-1] == (0, 0, 0)

    state[0] = (m.ORANGE, m.PULSE, 2250)
    now[0] = 1000
    led._tick()
    assert writes[-1] == (255, 60, 0)
    now[0] = 500
    led._tick()
    assert 0 < writes[-1][0] < 255
    now[0] = 1500
    led._tick()
    assert 0 < writes[-1][0] < 255
    now[0] = 2100
    led._tick()
    assert writes[-1] == (0, 0, 0)


def test_rgb_led_skips_redundant_writes_and_supports_rgb_order(monkeypatch):
    state = [None]
    now = [0]
    m, led, writes = load_rgb_led(monkeypatch, state, now, order_rgb=True)
    state[0] = (m.GREEN, m.SOLID, 0)
    led._tick()
    led._tick()
    assert writes == [(0, 255, 0)]
    assert led._pixel.ORDER == (0, 1, 2, 3)


def test_rgb_led_pulse_uses_per_state_pause(monkeypatch):
    state = [None]
    now = [0]
    m, led, writes = load_rgb_led(monkeypatch, state, now)
    state[0] = (m.BLUE, m.PULSE, 4500, 500)
    now[0] = 2000
    led._tick()
    assert writes[-1] == (0, 0, 255)
    now[0] = 4100
    led._tick()
    assert writes[-1] == (0, 0, 0)
