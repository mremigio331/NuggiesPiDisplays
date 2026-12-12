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

POLL_S = 5  # stats and settings refresh
FRAME_S = 0.05  # ~20 fps while the name scrolls
IDLE_S = 0.5  # nothing moving

_info: dict = {}
_lock = threading.Lock()


def _apply_log_level() -> None:
    level = api_client.get_log_level()
    logging.getLogger().setLevel(getattr(logging, level, logging.INFO))


def _poll_thread():
    while True:
        data = api_client.get_info()
        if data is not None:  # keep the last good data if the API is down
            with _lock:
                _info.clear()
                _info.update(data)
        time.sleep(POLL_S)


def run():
    matrix = build_matrix()
    canvas = matrix.CreateFrameCanvas()
    logger.info("Device info display starting")
    _apply_log_level()

    threading.Thread(target=_poll_thread, daemon=True).start()
    start = time.monotonic()

    while True:
        # Full-screen overlay (e.g. brightness change) takes over the matrix.
        if overlay_mod.active(canvas):
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(0.25)
            continue

        with _lock:
            info = dict(_info)
        moving = renderer.render(canvas, info, time.monotonic() - start)
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(FRAME_S if moving else IDLE_S)


if __name__ == "__main__":
    run()
