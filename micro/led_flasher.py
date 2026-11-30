import time

from machine import Pin
from periodic_timer import PeriodicTimer

OFF = (0, 0, 0)
RED = (255, 0, 0)
ORANGE = (255, 60, 0)
BLUE = (0, 0, 255)
GREEN = (0, 255, 0)
SOLID = 0
BLINK = 1
PULSE = 2  # fade in, fade out, then PULSE_PAUSE_MS dark
PULSE_PAUSE_MS = 250


class RgbStatusLed:
    """Single WS2812 driven by state_fn() -> (color, mode, period_ms[, pause_ms])."""

    def __init__(self, pin_number, state_fn, brightness=64, rgb_order=False):
        import neopixel

        self._pixel = neopixel.NeoPixel(Pin(pin_number, Pin.OUT), 1)
        if rgb_order:
            self._pixel.ORDER = (0, 1, 2, 3)
        self._state_fn = state_fn
        self._brightness = brightness
        self._shown = None

    def start(self):
        # A thread keeps animating while the main loop waits in socket recv;
        # machine.Timer callbacks would stall for the whole HTTP request.
        import _thread

        _thread.start_new_thread(self._run, ())

    def _run(self):
        while True:
            try:
                self._tick()
            except Exception:
                pass
            time.sleep_ms(20)

    def on(self):
        pass

    def _tick(self):
        state = self._state_fn()
        color, mode, period = state[:3]
        pause = state[3] if len(state) > 3 else PULSE_PAUSE_MS
        level = 255
        if mode != SOLID:
            phase = time.ticks_ms() % period
            half = period // 2
            if mode == BLINK:
                level = 255 if phase < half else 0
            else:
                ramp_ms = (period - pause) // 2
                if phase >= 2 * ramp_ms:
                    ramp = 0
                elif phase < ramp_ms:
                    ramp = phase
                else:
                    ramp = 2 * ramp_ms - phase
                level = ramp * 255 // ramp_ms
                level = level * level // 255
        shown = tuple(c * level * self._brightness // 65025 for c in color)
        if shown != self._shown:
            self._shown = shown
            self._pixel[0] = shown
            self._pixel.write()


class LedFlasher:
    def __init__(
        self,
        pin_number,
        should_flash,
        interval_ms=250,
        inactive_value=0,
        fast_should_flash=None,
    ):
        self.led = Pin(pin_number, Pin.OUT)
        self.should_flash = should_flash
        self.fast_should_flash = fast_should_flash
        self.interval_ms = interval_ms
        self.inactive_value = inactive_value
        self._normal_flash_phase = False
        timer_interval_ms = (
            max(1, self.interval_ms // 2)
            if self.fast_should_flash is not None
            else self.interval_ms
        )
        self.timer = PeriodicTimer(timer_interval_ms, self._tick)

    def start(self):
        self.timer.start()

    def stop(self, led_value=None):
        self.timer.stop()

        if led_value is not None:
            self.led.value(led_value)

    def on(self):
        self.led.value(1)

    def off(self):
        self.led.value(0)

    def _tick(self):
        if self.fast_should_flash is None:
            if self.should_flash():
                self._toggle()
            else:
                self._set_inactive()
            return

        if self.fast_should_flash():
            self._normal_flash_phase = False
            self._toggle()
        elif self.should_flash():
            if self._normal_flash_phase:
                self._toggle()
            self._normal_flash_phase = not self._normal_flash_phase
        else:
            self._normal_flash_phase = False
            self._set_inactive()

    def _toggle(self):
        self.led.value(not self.led.value())

    def _set_inactive(self):
        if callable(self.inactive_value):
            self.led.value(self.inactive_value())
        else:
            self.led.value(self.inactive_value)
