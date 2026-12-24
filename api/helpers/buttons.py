import asyncio
import logging
import threading
import time

from constants import (
    DISPLAY_MODES,
    SPORTS_CYCLE,
    BUTTON_1_PIN,
    BUTTON_2_PIN,
    POWER_BUTTON_PIN,
)
from helpers.config import (
    clear_weather_lock,
    read_settings,
    set_active_cycle,
    write_settings,
    write_overlay,
)
from helpers.power_led import power_led
from helpers.process import start_display, stop_display, is_running
from helpers.system import SystemManager
from helpers.timers import dismiss_oldest_done
from helpers.wifi_state import WIFI_FLAG

logger = logging.getLogger(__name__)

FACTORY_RESET_HOLD_SECONDS = 10
# Both-button hold bands:
#   < PROMPT               -> nothing (let go and nothing happens)
#   PROMPT .. RESET        -> show "Hold Ns for Factory Reset" countdown overlay
#   >= RESET               -> factory reset
BOTH_PROMPT_SECONDS = 5
# Button 1 / Button 2: a tap goes to the previous / next page; holding this
# long goes to the previous / next item inside the page (sports: the league).
ITEM_HOLD_SECONDS = 2
# Power button bands:
#   tap (< SHUTDOWN)              -> display on/off
#   let go SHUTDOWN .. RESTART    -> shut down (LED pulses red from SHUTDOWN)
#   held to RESTART               -> restart (LED pulses blue)
POWER_SHUTDOWN_HOLD_SECONDS = 5
POWER_RESTART_HOLD_SECONDS = 10
# Shorter than this is contact noise, not a press.
POWER_MIN_PRESS_SECONDS = 0.05


class ButtonManager:
    def __init__(self):
        self._gpio = None
        # Both-buttons hold (factory reset)
        self._hold_start: float | None = None
        self._hold_lock = threading.Lock()
        # Button 1 / Button 2 solo press monitors (tap = page, hold = item)
        self._solo_monitoring: dict[int, bool] = {}
        self._solo_lock = threading.Lock()
        # Power button press monitor — one at a time
        self._power_monitoring = False
        self._power_lock = threading.Lock()

    def _init_power_button(self):
        """Power button: tap toggles the display, a hold shuts down or restarts.

        Set up on its own so a failure here (e.g. a leftover
        `dtoverlay=gpio-shutdown` still claiming GPIO 3 until the next reboot)
        never takes Buttons 1 and 2 down with it.
        """
        GPIO = self._gpio
        try:
            GPIO.setup(POWER_BUTTON_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(
                POWER_BUTTON_PIN, GPIO.FALLING, callback=self._on_power, bouncetime=300
            )
            logger.info(f"Power button initialized (pin {POWER_BUTTON_PIN})")
        except Exception as e:
            logger.warning(f"Power button not available: {e}")

    def _init_gpio(self):
        try:
            import RPi.GPIO as GPIO

            GPIO.setmode(GPIO.BCM)
            GPIO.setup(BUTTON_1_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.setup(BUTTON_2_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(
                BUTTON_1_PIN, GPIO.FALLING, callback=self._on_btn1, bouncetime=200
            )
            GPIO.add_event_detect(
                BUTTON_2_PIN, GPIO.FALLING, callback=self._on_btn2, bouncetime=200
            )
            self._gpio = GPIO
            logger.info(
                f"GPIO buttons initialized (pins {BUTTON_1_PIN}, {BUTTON_2_PIN})"
            )
        except Exception as e:
            logger.warning(f"GPIO buttons not available: {e}")
            return
        self._init_power_button()

    # --- GPIO interrupt callbacks (run in GPIO's internal thread) ---

    def _on_power(self, channel):
        with self._power_lock:
            if self._power_monitoring:
                return
            self._power_monitoring = True
        threading.Thread(target=self._monitor_power_press, daemon=True).start()

    # --- Power button press monitor (tap = display, hold = shutdown/restart) ---

    def _monitor_power_press(self):
        """Tap toggles the display. From POWER_SHUTDOWN_HOLD_SECONDS the LED
        pulses red and letting go shuts down; holding on to
        POWER_RESTART_HOLD_SECONDS restarts instead (LED pulses blue). Shutdown
        waits for the release so a restart hold can pass through it.

        Shutdown and restart work in WiFi setup mode too: a power button must
        always be able to turn the device off.
        """
        GPIO = self._gpio
        press_time = time.monotonic()
        warned = False  # LED switched to the shutdown warning
        try:
            while True:
                time.sleep(0.05)
                elapsed = time.monotonic() - press_time

                if GPIO.input(POWER_BUTTON_PIN) != GPIO.LOW:
                    if elapsed >= POWER_SHUTDOWN_HOLD_SECONDS:
                        self._shutdown()
                    elif elapsed >= POWER_MIN_PRESS_SECONDS:
                        self._toggle_display()
                    return

                if not warned and elapsed >= POWER_SHUTDOWN_HOLD_SECONDS:
                    warned = True
                    logger.info(
                        "Power button held — let go to shut down, "
                        f"keep holding to {POWER_RESTART_HOLD_SECONDS}s to restart"
                    )
                    power_led.latch("red", pulse=True)

                if elapsed >= POWER_RESTART_HOLD_SECONDS:
                    power_led.latch("blue", pulse=True)
                    self._restart()
                    while GPIO.input(POWER_BUTTON_PIN) == GPIO.LOW:
                        time.sleep(0.05)
                    return
        except Exception:
            logger.exception("Power button monitor crashed")
            power_led.unlatch()
        finally:
            with self._power_lock:
                self._power_monitoring = False

    def _toggle_display(self) -> None:
        if not WIFI_FLAG.exists():
            logger.info("Power button tapped — ignored (WiFi setup mode)")
            return
        try:
            if is_running():
                logger.info("Power button tapped — display OFF")
                stop_display()
                power_led.set_color("red")
            else:
                mode = read_settings().get("active_display", DISPLAY_MODES[0])
                logger.info(f"Power button tapped — display ON ({mode})")
                start_display(mode)
                power_led.set_color("green")
        except Exception as e:
            logger.error(f"Power button toggle failed: {e}")

    def _on_btn1(self, channel):
        self._on_solo(BUTTON_1_PIN, BUTTON_2_PIN, -1)

    def _on_btn2(self, channel):
        self._on_solo(BUTTON_2_PIN, BUTTON_1_PIN, +1)

    def _on_solo(self, pin: int, other: int, step: int) -> None:
        if self._gpio.input(other) == self._gpio.LOW:
            self._start_both_hold()
            return
        # A both-buttons hold is already counting down — a re-fired edge from
        # contact chatter must not start a solo press (which would switch the
        # display mid-hold and confuse the user).
        with self._hold_lock:
            if self._hold_start is not None:
                return
        with self._solo_lock:
            if self._solo_monitoring.get(pin):
                return
            self._solo_monitoring[pin] = True
        threading.Thread(
            target=self._monitor_solo_press, args=(pin, other, step), daemon=True
        ).start()

    # --- Button 1 / Button 2 solo press monitor (tap = page, hold = item) ---

    def _monitor_solo_press(self, pin: int, other: int, step: int) -> None:
        """Tap: previous (-1) or next (+1) page, or dismiss a done timer.
        Held to ITEM_HOLD_SECONDS: previous / next item inside the page, fired
        once while still held so the change shows under your finger.
        """
        GPIO = self._gpio
        name = "Button 1" if step < 0 else "Button 2"
        press_time = time.monotonic()
        try:
            while True:
                time.sleep(0.05)

                # Other button also pressed, or a both-buttons hold is armed —
                # hand off to the factory-reset monitor.
                if GPIO.input(other) == GPIO.LOW:
                    return
                with self._hold_lock:
                    if self._hold_start is not None:
                        return

                elapsed = time.monotonic() - press_time

                if GPIO.input(pin) != GPIO.LOW:
                    if self._dismiss_timer():
                        return
                    if not WIFI_FLAG.exists():
                        logger.info(f"{name} pressed — ignored (WiFi setup mode)")
                        return
                    logger.info(
                        f"{name} pressed (page {'left' if step < 0 else 'right'})"
                    )
                    current = read_settings().get("active_display", DISPLAY_MODES[0])
                    idx = (
                        DISPLAY_MODES.index(current) if current in DISPLAY_MODES else 0
                    )
                    self._switch(DISPLAY_MODES[(idx + step) % len(DISPLAY_MODES)])
                    return

                if elapsed >= ITEM_HOLD_SECONDS:
                    if WIFI_FLAG.exists():
                        self._cycle_item(step, name)
                    else:
                        logger.info(f"{name} held — ignored (WiFi setup mode)")
                    while GPIO.input(pin) == GPIO.LOW:
                        time.sleep(0.05)
                    return
        except Exception:
            logger.exception(f"{name} monitor crashed")
        finally:
            with self._solo_lock:
                self._solo_monitoring[pin] = False

    def _cycle_item(self, step: int, name: str) -> None:
        """Previous / next item inside the current page. Sports only for now."""
        active = read_settings().get("active_display", DISPLAY_MODES[0])
        if active == "sports":
            self._cycle_sport(step)
        else:
            logger.info(f"{name} held in {active!r} — no items to cycle in this page")

    # --- Both-buttons hold monitor (factory reset) ---

    def _start_both_hold(self):
        with self._hold_lock:
            if self._hold_start is not None:
                return
            self._hold_start = time.monotonic()
            logger.info("Both buttons held — starting both-hold monitor")
        threading.Thread(target=self._monitor_both_hold, daemon=True).start()

    def _monitor_both_hold(self):
        """State machine for a both-buttons hold.

        Actions happen WHILE held (not on release) so the user gets immediate
        feedback that a threshold was crossed:
          >= BOTH_PROMPT_SECONDS     show the "Hold Ns for Factory Reset" overlay
                                     countdown while still held
          >= FACTORY_RESET_HOLD      blank the display ("Factory Reset") and fire
                                     the reset
        Let go before the reset and nothing happens. (Changing the sport moved
        to a single-button hold, see _monitor_solo_press.)

        Mechanical buttons chatter, so a single sampled HIGH is not treated as a
        release — both must read released continuously for RELEASE_DEBOUNCE
        before the hold is considered broken.
        """
        GPIO = self._gpio
        RELEASE_DEBOUNCE_SECONDS = 0.3
        released_since: float | None = None
        last_progress_log = 0.0
        prompt_shown_for = -1  # last whole-second value pushed to the overlay
        try:
            while True:
                time.sleep(0.05)

                b1 = GPIO.input(BUTTON_1_PIN) == GPIO.LOW
                b2 = GPIO.input(BUTTON_2_PIN) == GPIO.LOW
                both_down = b1 and b2

                if both_down:
                    released_since = None
                else:
                    now = time.monotonic()
                    if released_since is None:
                        released_since = now
                    elif now - released_since >= RELEASE_DEBOUNCE_SECONDS:
                        with self._hold_lock:
                            held = (
                                time.monotonic() - self._hold_start
                                if self._hold_start
                                else 0.0
                            )
                            self._hold_start = None
                        # Any countdown overlay we put up must be cleared on
                        # release so the display resumes normal rendering.
                        if prompt_shown_for >= 0:
                            self._set_overlay(None)
                        logger.info(f"Both-hold released after {held:.1f}s")
                        return
                    continue

                with self._hold_lock:
                    if self._hold_start is None:
                        return
                    elapsed = time.monotonic() - self._hold_start

                if elapsed - last_progress_log >= 1.0:
                    logger.info(
                        f"Both-hold: {elapsed:.0f}s / {FACTORY_RESET_HOLD_SECONDS}s"
                    )
                    last_progress_log = elapsed

                # From PROMPT_SECONDS on, show a live countdown overlay so the
                # user sees how long is left before the reset fires.
                if elapsed >= BOTH_PROMPT_SECONDS:
                    seconds_left = max(
                        0, int(round(FACTORY_RESET_HOLD_SECONDS - elapsed))
                    )
                    if seconds_left != prompt_shown_for:
                        prompt_shown_for = seconds_left
                        self._set_overlay(
                            {"kind": "reset_prompt", "seconds_left": seconds_left}
                        )

                if elapsed >= FACTORY_RESET_HOLD_SECONDS:
                    logger.info("Both-hold reached factory-reset threshold — firing")
                    with self._hold_lock:
                        self._hold_start = None
                    # Blank the display with the running banner, then reset.
                    self._set_overlay({"kind": "reset_running"})
                    self._factory_reset()
                    while (
                        GPIO.input(BUTTON_1_PIN) == GPIO.LOW
                        or GPIO.input(BUTTON_2_PIN) == GPIO.LOW
                    ):
                        time.sleep(0.05)
                    return
        except Exception:
            logger.exception("Both-hold monitor crashed")
            with self._hold_lock:
                self._hold_start = None
            self._set_overlay(None)

    def _cycle_sport(self, step: int = 1) -> None:
        """Move sports mode to the previous (-1) or next (+1) sport in SPORTS_CYCLE."""
        settings = read_settings()
        sports = settings.setdefault("sports", {})
        current = sports.get("sport", SPORTS_CYCLE[0])
        idx = SPORTS_CYCLE.index(current) if current in SPORTS_CYCLE else 0
        nxt = SPORTS_CYCLE[(idx + step) % len(SPORTS_CYCLE)]
        sports["sport"] = nxt
        # A pending one-shot jump belongs to the old league; clear it on switch.
        if nxt != current:
            sports["force_event_id"] = ""
        write_settings(settings)
        logger.info(f"Button hold cycled sport: {current!r} → {nxt!r}")

    def _set_overlay(self, overlay: dict | None) -> None:
        try:
            write_overlay(overlay)
        except Exception as e:
            logger.error(f"Failed to set display overlay: {e}")

    # --- Actions ---

    def _dismiss_timer(self) -> bool:
        """While a timer alert shows, a Button 1 or 2 tap dismisses it instead of
        cycling. Returns True if a done timer was dismissed."""
        try:
            if dismiss_oldest_done() is not None:
                return True
        except Exception as e:
            logger.error(f"Timer dismiss failed: {e}")
        # Same tap acknowledges an overdue-feed alert.
        try:
            from helpers.baby import ack_feed_alert

            return ack_feed_alert()
        except Exception as e:
            logger.error(f"Feed alert acknowledge failed: {e}")
            return False

    def _switch(self, mode: str) -> None:
        set_active_cycle(None)  # a button press ends any cycle
        start_display(mode)
        settings = read_settings()
        settings["active_display"] = mode
        clear_weather_lock(settings)  # a hand-picked display ends the lock
        write_settings(settings)
        logger.info(f"Button switched display to {mode}")

    def _restart(self) -> None:
        logger.info(
            f"Restart triggered — power button held for {POWER_RESTART_HOLD_SECONDS} seconds"
        )
        try:
            SystemManager().reboot()
        except Exception as e:
            logger.error(f"Restart failed: {e}")
            power_led.unlatch()

    def _shutdown(self) -> None:
        logger.info(
            "Shutdown triggered — power button released after "
            f"{POWER_SHUTDOWN_HOLD_SECONDS}+ seconds"
        )
        try:
            SystemManager().shutdown()
        except Exception as e:
            logger.error(f"Shutdown failed: {e}")
            power_led.unlatch()

    def _factory_reset(self) -> None:
        logger.info("Factory reset triggered — both buttons held for 10 seconds")
        try:
            SystemManager().factory_reset_wifi()
        except Exception as e:
            logger.error(f"Factory reset failed: {e}")

    async def poll(self) -> None:
        self._init_gpio()
        if self._gpio is None:
            return
        while True:
            await asyncio.sleep(3600)


async def poll_buttons() -> None:
    await ButtonManager().poll()
