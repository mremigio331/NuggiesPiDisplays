"""The device's time zone, set from the System page.

This changes the Pi's own zone (timedatectl set-timezone), so everything that
uses local time follows it: baby log times, sports start times, schedules and
the weather clock. The zone also becomes the clock's default (first) zone.

setup.sh grants exactly `timedatectl set-timezone *` in sudoers. The name is
checked against the IANA list here before it is passed on.
"""

import asyncio
import logging
import subprocess
import time
from zoneinfo import ZoneInfo, available_timezones

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from endpoints.clock.get_settings import local_timezone, normalize_clock
from helpers.config import read_settings, write_settings
from helpers.system import SystemManager, _privileged_command

logger = logging.getLogger(__name__)
router = APIRouter()

_ZONES = available_timezones()


class TimezoneRequest(BaseModel):
    timezone: str


def _current() -> dict:
    return {"timezone": local_timezone(), "local_time": time.strftime("%-I:%M %p")}


def _make_clock_default(tz: str) -> None:
    settings = read_settings()
    clock = normalize_clock(settings.get("clock", {}))
    clock["timezones"] = [tz] + [z for z in clock["timezones"] if z != tz]
    settings["clock"] = clock
    write_settings(settings)


@router.get("/timezone")
async def get_timezone():
    return JSONResponse(_current())


@router.put("/timezone")
async def set_timezone(req: TimezoneRequest):
    tz = req.timezone.strip()
    if tz not in _ZONES:
        return JSONResponse({"error": f"Unknown time zone: {tz}"}, status_code=400)
    ZoneInfo(tz)  # loads, so the zone file exists on this device

    if tz != local_timezone():
        cmd = _privileged_command("timedatectl", "set-timezone", tz)

        def _run():
            return subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        try:
            result = await asyncio.get_running_loop().run_in_executor(None, _run)
        except Exception as e:  # noqa: BLE001
            logger.error("Setting time zone to %s failed to run: %r", tz, e)
            return JSONResponse({"error": "Could not set the time zone."}, 500)
        if result.returncode != 0:
            err = (result.stderr or result.stdout or "").strip()
            logger.error("Setting time zone to %s failed: %s", tz, err)
            return JSONResponse({"error": "Could not set the time zone."}, 500)
        time.tzset()  # this API process now uses the new zone too
        logger.info("Device time zone set to %s", tz)

    _make_clock_default(tz)
    # Display processes read the zone when they start.
    try:
        SystemManager().restart_display()
    except Exception as e:  # noqa: BLE001
        logger.error("Display restart after time zone change failed: %r", e)
    return JSONResponse(_current())
