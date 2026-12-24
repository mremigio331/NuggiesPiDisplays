"""Render loops for the Metro-North, LIRR, Sound Transit and ferry agencies.

They run inside the Transit ("mta") display process. main.py picks the loop
from the saved agency at start, and the API restarts the display when the
agency changes, so these loops never need to hand the panel back.
"""

import logging
import random
import time

import api_client
import overlay as overlay_mod

# Imported at load time, before the matrix starts: rgbmatrix drops root
# privileges on init, and after that /home/pi may not be readable.
import ferry_renderer
import railroad_renderer
import soundtransit_renderer

logger = logging.getLogger(__name__)

FRAME_S = 0.05  # ~20 fps
SCROLL_STEP_S = 0.5  # seconds per scrolled pixel, same as MTA
SETTINGS_INTERVAL = 10  # local API, cheap
RETRY_INTERVAL = 10
MIN_CYCLE_S = 5


def _cycle_seconds(section: dict, default: int) -> int:
    try:
        return max(MIN_CYCLE_S, int(section.get("cycle_time", default)))
    except (TypeError, ValueError):
        return default


def _next_in(items: list, current: str) -> str:
    if len(items) < 2:
        return current
    return (
        items[(items.index(current) + 1) % len(items)] if current in items else items[0]
    )


def run_ferry(matrix, canvas) -> None:
    logger.info("Ferry display starting")
    fetch_s = 15
    data = None
    step = 0
    cycle, cycle_s, items, current = False, 20, [], ""
    last_fetch = last_settings = 0.0
    last_cycle = last_step = time.time()

    while True:
        now = time.time()
        if overlay_mod.active(canvas):
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(0.25)
            continue

        if now - last_settings >= SETTINGS_INTERVAL:
            last_settings = now
            cfg = api_client.get_transit_settings()
            if cfg:
                ferry = cfg.get("ferry", {})
                cycle = bool(ferry.get("cycle"))
                cycle_s = _cycle_seconds(ferry, 20)
                items = ferry.get("playlist", [])
                if ferry.get("current", "") != current:
                    current = ferry.get("current", "")
                    last_fetch, last_cycle, step = 0.0, now, 0

        if cycle and len(items) > 1 and now - last_cycle >= cycle_s:
            last_cycle = now
            nxt = _next_in(items, current)
            if nxt != current and api_client.set_ferry_current(nxt):
                current, last_fetch, step = nxt, 0.0, 0

        ok = data is not None and data.get("status") == "ok"
        if now - last_fetch >= (fetch_s if ok else RETRY_INTERVAL):
            last_fetch = now
            data = api_client.get_ferry_now() or {"status": "unreachable"}

        if now - last_step >= SCROLL_STEP_S:
            last_step, step = now, step + 1

        ferry_renderer.render(canvas, data, step)
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(FRAME_S)


def run_soundtransit(matrix, canvas) -> None:
    logger.info("Sound Transit display starting")
    fetch_s = 30
    pair_s = 10
    data = None
    step = 0
    show_first = True
    cycle, cycle_s, stops, current = False, 60, [], ""
    last_fetch = last_settings = 0.0
    last_cycle = last_step = last_pair = time.time()

    while True:
        now = time.time()
        if overlay_mod.active(canvas):
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(0.25)
            continue

        if now - last_settings >= SETTINGS_INTERVAL:
            last_settings = now
            cfg = api_client.get_transit_settings()
            if cfg:
                sound = cfg.get("soundtransit", {})
                cycle = bool(sound.get("cycle"))
                cycle_s = _cycle_seconds(sound, 60)
                stops = [s.get("id") for s in sound.get("stops", [])]
                if sound.get("current_stop", "") != current:
                    current = sound.get("current_stop", "")
                    last_fetch, last_cycle, step = 0.0, now, 0

        if cycle and len(stops) > 1 and now - last_cycle >= cycle_s:
            last_cycle = now
            nxt = _next_in(stops, current)
            if nxt != current and api_client.set_soundtransit_stop(nxt):
                current, last_fetch, step = nxt, 0.0, 0

        ok = data is not None and data.get("status") == "ok"
        if now - last_fetch >= (fetch_s if ok else RETRY_INTERVAL):
            last_fetch = now
            data = api_client.get_soundtransit_next() or {"status": "unreachable"}

        trains = (data or {}).get("trains") or []
        if now - last_pair >= pair_s:
            last_pair = now
            show_first = not show_first if len(trains) > 2 else True
        if now - last_step >= SCROLL_STEP_S:
            last_step, step = now, step + 1

        pair = trains[:2] if show_first else trains[2:4]
        soundtransit_renderer.render(canvas, data, pair, step)
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(FRAME_S)


def run_railroad(matrix, canvas, railroad: str) -> None:
    """Metro-North or LIRR: one train at a time, stations cycled at random."""
    logger.info(f"{railroad} display starting")
    fetch_s = 30
    idx = 0
    train_until = 0.0
    data = None
    step = tick = 0
    cycle, cycle_s, stations, current = False, 60, [], ""
    last_fetch = last_settings = 0.0
    last_cycle = last_step = time.time()

    while True:
        now = time.time()
        if overlay_mod.active(canvas):
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(0.25)
            continue

        if now - last_settings >= SETTINGS_INTERVAL:
            last_settings = now
            cfg = api_client.get_transit_settings()
            if cfg:
                north = cfg.get(railroad, {})
                cycle = bool(north.get("cycle"))
                cycle_s = _cycle_seconds(north, 60)
                stations = list(north.get("enabled", []))
                if north.get("current_station", "") != current:
                    current = north.get("current_station", "")
                    last_fetch, last_cycle, step = 0.0, now, 0
                    idx, train_until = 0, 0.0

        if cycle and len(stations) > 1 and now - last_cycle >= cycle_s:
            last_cycle = now
            # Random, like the subway: any enabled station but the current one.
            nxt = random.choice([s for s in stations if s != current] or stations)
            if nxt != current and api_client.set_railroad_station(railroad, nxt):
                current, last_fetch, step = nxt, 0.0, 0
                idx, train_until = 0, 0.0

        ok = data is not None and data.get("status") == "ok"
        if now - last_fetch >= (fetch_s if ok else RETRY_INTERVAL):
            last_fetch = now
            data = api_client.get_railroad_next(railroad) or {"status": "unreachable"}

        # One train at a time. A train stays up until its time is over, which
        # is longer when its destination has to slide; then the next one.
        trains = (data or {}).get("trains") or []
        if trains and now >= train_until:
            idx = (idx + 1) % len(trains) if train_until else 0
            step = 0
            train_until = now + railroad_renderer.train_seconds(
                trains[idx], SCROLL_STEP_S
            )
        train = trains[idx % len(trains)] if trains else None
        if now - last_step >= SCROLL_STEP_S:
            last_step, step, tick = now, step + 1, tick + 1

        railroad_renderer.render(canvas, data, train, step, tick, railroad)
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(FRAME_S)
