"""Time-of-day display scheduler.

Runs as a background task in the API lifespan. It is EDGE-triggered: a rule
fires only at the moment its ``time`` (device-local ``HH:MM``) arrives, and
then switches the LED display to that rule's mode (and sub-option, e.g. sports
league).

What this deliberately does NOT do:

* It does not snap the display when you merely ENABLE the schedule. Turning the
  schedule on changes nothing until the next rule time actually arrives — so
  enabling at 18:14 with an 18:05 rule waits for the following rule, it does not
  jump back to the 18:05 mode.
* It does not fight manual switches. Switch the mode by hand (web UI, button)
  and it stays until the next rule time comes around; the schedule simply
  re-asserts at that next edge. There is no auto-off.

Firing is de-duplicated per minute: the tick runs every ``TICK_SECONDS`` so a
given ``HH:MM`` is seen on more than one tick, but a rule fires at most once per
calendar minute (tracked by ``_last_fired_stamp``).
"""

import asyncio
import logging
from datetime import datetime

from helpers.config import (
    CYCLE_ALL_OPTION,
    STOCKS_CYCLE_SYMBOL_KEY,
    read_flight,
    read_schedule,
    read_settings,
    rule_runs_on,
    set_active_cycle,
    write_flight,
    write_settings,
    write_display_brightness,
)
from helpers.process import start_display, stop_display, is_running
from helpers.wifi_state import WIFI_FLAG

logger = logging.getLogger(__name__)

# How often the loop wakes. 30s guarantees we observe every HH:MM minute at
# least once (a minute spans ~2 ticks) without busy-spinning.
TICK_SECONDS = 30

# Stamp ("YYYY-MM-DD HH:MM|mode") of the rule edge we last fired, so a rule
# fires once when its minute arrives and not again on the second tick inside
# that same minute. None until the first fire this run.
_last_fired_stamp: str | None = None


def _apply_option(mode: str, option: str | None) -> None:
    """Pin a mode's sub-option (e.g. sports league) before the display starts.

    The display reads its sub-setting from settings at launch, so writing it
    here and then calling start_display(mode) brings the display up on the
    chosen sub-option:
      sports  option -> settings["sports"]["sport"]
      flight  "airlines" / "planes" -> settings["flight"]["airlines_only"]
      weather screen -> settings["weather"]["locked_view"] ("all" unlocks)
      stocks  symbol -> settings["stocks"]["cycle_symbol"] ("all" or none clears)
    """
    if mode == "stocks":
        settings = read_settings()
        stocks = settings.setdefault("stocks", {})
        symbol = option if option and option != CYCLE_ALL_OPTION else None
        if stocks.get(STOCKS_CYCLE_SYMBOL_KEY) != symbol:
            if symbol:
                stocks[STOCKS_CYCLE_SYMBOL_KEY] = symbol
            else:
                stocks.pop(STOCKS_CYCLE_SYMBOL_KEY, None)
            write_settings(settings)
            logger.info("Schedule: stocks symbol %s", symbol or "all")
        return
    if not option:
        return
    if mode == "weather":
        settings = read_settings()
        weather = settings.setdefault("weather", {})
        view = "" if option == CYCLE_ALL_OPTION else option
        if weather.get("locked_view") != view:
            weather["locked_view"] = view
            weather.pop("locked_until", None)
            write_settings(settings)
            logger.info("Schedule: weather screen %s", view or "all")
        return
    if mode == "flight":
        flight = read_flight()
        airlines_only = option == "airlines"
        if flight["airlines_only"] != airlines_only:
            flight["airlines_only"] = airlines_only
            write_flight(flight)
            logger.info("Schedule: flights %s", option)
        return
    if mode == "mta":
        from helpers.transit import set_agency

        if set_agency(option):
            logger.info("Schedule: transit agency %s", option)
        return
    if mode == "sports":
        settings = read_settings()
        sports = settings.setdefault("sports", {})
        if sports.get("sport") != option:
            # A pending one-shot jump belongs to the old league; clear on switch
            # (mirrors the sports /settings update path).
            sports["force_event_id"] = ""
        sports["sport"] = option
        write_settings(settings)
        logger.info("Schedule: pinned sports league %r", option)


def _fire(rule: dict) -> None:
    """Carry out a schedule rule at its time, via the same paths manual controls use.

    Actions:
      mode       -> switch to a display mode (+ optional sub-option, e.g. league)
      power      -> turn the display off (stop) or on (start active mode)
      brightness -> set LED brightness, then restart the running mode so it takes
                    effect immediately (brightness is read at display start)
    """
    action = rule.get("action", "mode")
    t = rule["time"]

    if action == "power":
        if rule["power"] == "off":
            stop_display()
            logger.info("Schedule: fired %s rule -> power OFF", t)
        else:
            mode = read_settings().get("active_display", "clock")
            start_display(mode)
            logger.info("Schedule: fired %s rule -> power ON (%s)", t, mode)
        return

    if action == "brightness":
        value = write_display_brightness(rule["brightness"])
        # Brightness is applied by the matrix at display start, so restart the
        # currently-running mode to make the new level visible now. If nothing
        # is running (display powered off), just persist it for the next start.
        if is_running():
            mode = read_settings().get("active_display", "clock")
            start_display(mode)
        logger.info("Schedule: fired %s rule -> brightness %s", t, value)
        return

    if action == "cycle":
        if set_active_cycle(rule["cycle"]):
            logger.info("Schedule: fired %s rule -> cycle %s", t, rule["cycle"])
        else:
            logger.warning("Schedule: %s rule's cycle no longer exists", t)
        return

    # Default: mode switch. It ends any cycle, like a manual switch.
    set_active_cycle(None)
    mode = rule["mode"]
    option = rule.get("option")
    _apply_option(mode, option)
    start_display(mode)
    settings = read_settings()
    settings["active_display"] = mode
    write_settings(settings)
    logger.info(
        "Schedule: fired %s rule -> %r%s",
        t,
        mode,
        f" ({option})" if option else "",
    )


async def _tick() -> None:
    global _last_fired_stamp

    schedule = read_schedule()
    if not schedule["enabled"]:
        return
    rules = schedule["rules"]
    if not rules:
        return

    now = datetime.now()
    hhmm = now.strftime("%H:%M")

    # Find the rule for this exact minute that runs today. Rules may share a
    # time on different days; if their days overlap, the later rule wins.
    due = [r for r in rules if r["time"] == hhmm and rule_runs_on(r, now.weekday())]
    if not due:
        return
    rule = due[-1]

    stamp = f"{now.strftime('%Y-%m-%d %H:%M')}|{rule['time']}"
    if stamp == _last_fired_stamp:
        # Already fired this exact edge on an earlier tick this minute.
        return

    try:
        _fire(rule)
        _last_fired_stamp = stamp
    except Exception as e:
        logger.warning("Schedule: failed to fire %s rule: %s", rule["time"], e)


async def run_scheduler() -> None:
    """Background loop: fire the day's schedule rules at their times."""
    logger.info("Display scheduler started (edge-triggered, tick %ss)", TICK_SECONDS)
    while True:
        try:
            # Don't drive the matrix while the device is in WiFi-setup mode —
            # the setup display owns the panel then (mirrors main.py's guard).
            if WIFI_FLAG.exists():
                await _tick()
        except Exception:
            logger.exception("Display scheduler tick crashed (continuing)")
        await asyncio.sleep(TICK_SECONDS)
