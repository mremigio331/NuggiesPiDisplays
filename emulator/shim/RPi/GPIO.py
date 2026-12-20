"""Emulator stand-in for RPi.GPIO.

Only on PYTHONPATH inside the emulator container. helpers/buttons.py and
helpers/power_led.py import it exactly as on the Pi, so the button monitors,
hold timers and LED pulse code all run unchanged.

  - Inputs: the hub sends {"pin": N, "level": 0|1} to 127.0.0.1:GPIO_PORT
    when an on-screen button is pressed or let go. Edges fire the callbacks
    registered with add_event_detect, one at a time on one thread like the
    real library, honouring bouncetime.
  - Outputs and software PWM: every change is reported to the hub, which
    works out the power-button LED colour.
The error checks the real library makes (setmode first, setup before
input/output, one edge detect per pin) raise the same RuntimeError text.
"""

import os
import queue
import socket
import threading
import time
import json

import _nuggies_emu

VERSION = "0.7.1-emulator"
RPI_INFO = {
    "P1_REVISION": 3,
    "REVISION": "emulator",
    "TYPE": "Emulator",
    "MANUFACTURER": "Nuggies",
    "PROCESSOR": "BCM2835",
    "RAM": "512M",
}
RPI_REVISION = 3

HIGH = 1
LOW = 0
OUT = 0
IN = 1
HARD_PWM = 43
SERIAL = 40
I2C = 42
SPI = 41
UNKNOWN = -1
BOARD = 10
BCM = 11
PUD_OFF = 20
PUD_DOWN = 21
PUD_UP = 22
RISING = 31
FALLING = 32
BOTH = 33

_lock = threading.RLock()
_mode = None
_warnings = True
_pins: dict[int, dict] = {}  # pin -> {"dir", "level", "pull", "duty"}
_external: dict[int, int] = {}  # input level driven by the hub
_edges: dict[int, dict] = {}  # pin -> {"edge", "callbacks", "bounce", "last"}
_events = queue.Queue()
_listener_started = False
_last_report = 0.0
_report_pending = False


def _check_mode():
    if _mode is None:
        raise RuntimeError(
            "Please set pin numbering mode using GPIO.setmode(GPIO.BOARD) or "
            "GPIO.setmode(GPIO.BCM)"
        )


def _channels(channel):
    return list(channel) if isinstance(channel, (list, tuple)) else [channel]


def setmode(mode):
    global _mode
    if mode not in (BOARD, BCM):
        raise ValueError("An invalid mode was passed to setmode()")
    if _mode is not None and _mode != mode:
        raise ValueError("A different mode has already been set!")
    _mode = mode


def getmode():
    return _mode


def setwarnings(flag):
    global _warnings
    _warnings = bool(flag)


def setup(channel, direction, pull_up_down=PUD_OFF, initial=-1):
    _check_mode()
    for pin in _channels(channel):
        pin = int(pin)
        with _lock:
            if direction == OUT:
                level = HIGH if initial == HIGH else LOW
                _pins[pin] = {"dir": OUT, "level": level, "pull": PUD_OFF, "duty": None}
            elif direction == IN:
                idle = HIGH if pull_up_down == PUD_UP else LOW
                _pins[pin] = {
                    "dir": IN,
                    "level": idle,
                    "pull": pull_up_down,
                    "duty": None,
                }
                _external.setdefault(pin, idle)
                _pins[pin]["level"] = _external[pin]
            else:
                raise ValueError("An invalid direction was passed to setup()")
    _report()


def input(channel):
    with _lock:
        p = _pins.get(int(channel))
        if p is None:
            raise RuntimeError("You must setup() the GPIO channel first")
        return p["level"]


def output(channel, value):
    _check_mode()
    chans = _channels(channel)
    values = (
        _channels(value) if isinstance(value, (list, tuple)) else [value] * len(chans)
    )
    with _lock:
        for pin, v in zip(chans, values):
            p = _pins.get(int(pin))
            if p is None or p["dir"] != OUT:
                raise RuntimeError("The GPIO channel has not been set up as an OUTPUT")
            p["level"] = HIGH if v else LOW
    _report()


def gpio_function(channel):
    p = _pins.get(int(channel))
    return p["dir"] if p else IN


def cleanup(channel=None):
    with _lock:
        pins = list(_pins) if channel is None else [int(c) for c in _channels(channel)]
        for pin in pins:
            _pins.pop(pin, None)
            _edges.pop(pin, None)
    _report(full=True)


# --- edge detection ---------------------------------------------------------


def add_event_detect(channel, edge, callback=None, bouncetime=None):
    pin = int(channel)
    with _lock:
        p = _pins.get(pin)
        if p is None or p["dir"] != IN:
            raise RuntimeError("You must setup() the GPIO channel as an input first")
        if edge not in (RISING, FALLING, BOTH):
            raise ValueError("The edge must be set to RISING, FALLING or BOTH")
        if pin in _edges:
            raise RuntimeError(
                "Conflicting edge detection already enabled for this GPIO channel"
            )
        _edges[pin] = {
            "edge": edge,
            "callbacks": [callback] if callback else [],
            "bounce": (bouncetime or 0) / 1000.0,
            "last": 0.0,
            "detected": False,
        }
    _start_listener()


def add_event_callback(channel, callback):
    with _lock:
        e = _edges.get(int(channel))
        if e is None:
            raise RuntimeError("Add event detection using add_event_detect first")
        e["callbacks"].append(callback)


def remove_event_detect(channel):
    with _lock:
        _edges.pop(int(channel), None)


def event_detected(channel):
    with _lock:
        e = _edges.get(int(channel))
        if not e:
            return False
        hit, e["detected"] = e["detected"], False
        return hit


def wait_for_edge(channel, edge, bouncetime=None, timeout=None):
    pin = int(channel)
    want = {RISING: (LOW, HIGH), FALLING: (HIGH, LOW)}
    start = time.monotonic()
    prev = input(pin)
    while timeout is None or (time.monotonic() - start) * 1000 < timeout:
        cur = input(pin)
        if cur != prev and (edge == BOTH or (prev, cur) == want.get(edge)):
            return pin
        prev = cur
        time.sleep(0.005)
    return None


def _set_external(pin: int, level: int) -> None:
    with _lock:
        _external[pin] = level
        p = _pins.get(pin)
        if p is None or p["dir"] != IN:
            return
        old, p["level"] = p["level"], level
        e = _edges.get(pin)
        if e is None or old == level:
            return
        rising = level == HIGH
        if e["edge"] == BOTH or (e["edge"] == RISING) == rising:
            now = time.monotonic()
            if now - e["last"] < e["bounce"]:
                return
            e["last"] = now
            e["detected"] = True
            for cb in list(e["callbacks"]):
                _events.put((cb, pin))


def _dispatch_loop():
    while True:
        cb, pin = _events.get()
        try:
            cb(pin)
        except Exception:
            import traceback

            traceback.print_exc()


def _listen_loop(sock):
    while True:
        try:
            data, _ = sock.recvfrom(2048)
            msg = json.loads(data)
            _set_external(int(msg["pin"]), HIGH if msg["level"] else LOW)
        except Exception:
            continue


def _start_listener():
    """Bind the input port the first time a pin gets edge detection, so only
    the process that watches buttons (the API) takes it."""
    global _listener_started
    with _lock:
        if _listener_started:
            return
        _listener_started = True
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", _nuggies_emu.GPIO_PORT))
    except OSError as e:
        print(f"[emulator GPIO] input port busy, buttons not wired here: {e}")
        return
    threading.Thread(target=_listen_loop, args=(sock,), daemon=True).start()
    threading.Thread(target=_dispatch_loop, daemon=True).start()
    _nuggies_emu.send_json({"t": "gpio_ready", "pid": os.getpid()})


# --- reporting outputs to the hub ------------------------------------------


def _report(full: bool = False) -> None:
    """Send pin state to the hub, at most ~60 times a second plus a trailing
    send so the last change is never lost."""
    global _last_report, _report_pending
    now = time.monotonic()
    if now - _last_report < 1 / 60:
        if not _report_pending:
            _report_pending = True
            threading.Timer(1 / 60, _flush_report).start()
        return
    _last_report = now
    _send_state()


def _flush_report():
    global _report_pending, _last_report
    _report_pending = False
    _last_report = time.monotonic()
    _send_state()


def _send_state():
    with _lock:
        pins = {
            str(pin): {"dir": p["dir"], "level": p["level"], "duty": p["duty"]}
            for pin, p in _pins.items()
            if p["dir"] == OUT
        }
    _nuggies_emu.send_json({"t": "pins", "pid": os.getpid(), "pins": pins})


class PWM:
    def __init__(self, channel, frequency):
        pin = int(channel)
        p = _pins.get(pin)
        if p is None or p["dir"] != OUT:
            raise RuntimeError("You must setup() the GPIO channel as an output first")
        self._pin = pin
        self._freq = float(frequency)
        self._running = False

    def start(self, dutycycle):
        self._set(dutycycle)
        self._running = True

    def ChangeDutyCycle(self, dutycycle):
        self._set(dutycycle)

    def ChangeFrequency(self, frequency):
        self._freq = float(frequency)

    def stop(self):
        self._running = False
        with _lock:
            p = _pins.get(self._pin)
            if p is not None:
                p["duty"] = None
        _report()

    def _set(self, dutycycle):
        d = float(dutycycle)
        if not 0.0 <= d <= 100.0:
            raise ValueError("dutycycle must have a value from 0.0 to 100.0")
        with _lock:
            p = _pins.get(self._pin)
            if p is not None:
                p["duty"] = d
        _report()
