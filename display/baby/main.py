import os, sys

try:
    os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(90))
except Exception:
    pass  # not root or unsupported
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import logging
import threading
import time

import api_client
import renderer
import overlay as overlay_mod
from matrix import build_matrix

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

POLL_S = 5  # how often to ask the API for the log
FRAME_S = 0.5  # ages only change by the minute, so a slow redraw is plenty

_last: dict = {}
_today: dict = {}
_use_24h = False
_lock = threading.Lock()


def _apply_log_level() -> None:
    level = api_client.get_log_level()
    logging.getLogger().setLevel(getattr(logging, level, logging.INFO))


def _poll_thread():
    global _use_24h
    while True:
        data = api_client.get_log()
        use_24h = api_client.get_use_24h()
        with _lock:
            _use_24h = use_24h
            if data is not None:  # keep the last good data if the API is down
                _last.clear()
                _last.update(data.get("last") or {})
                _today.clear()
                _today.update(data.get("today") or {})
        time.sleep(POLL_S)


def run():
    matrix = build_matrix()
    canvas = matrix.CreateFrameCanvas()
    logger.info("Baby display starting")
    _apply_log_level()

    threading.Thread(target=_poll_thread, daemon=True).start()

    while True:
        # Full-screen overlay (e.g. brightness change) takes over the matrix.
        if overlay_mod.active(canvas):
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(0.25)
            continue

        with _lock:
            last = dict(_last)
            today = dict(_today)
            use_24h = _use_24h
        tick = int(time.monotonic() // renderer.SWAP_SECONDS)
        view = renderer.view_for(tick, today)
        renderer.render(canvas, last, use_24h=use_24h, view=view, today=today)
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(FRAME_S)


if __name__ == "__main__":
    run()
