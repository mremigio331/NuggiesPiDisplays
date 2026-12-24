import asyncio
import logging
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from helpers import baby
from helpers.config import active_cycle, read_settings, write_settings
from helpers.process import is_running, start_display

logger = logging.getLogger(__name__)
router = APIRouter()

# Showing the Baby screen after a log is temporary. Remember what was on, and
# put it back when the time is up.
_revert_task: asyncio.Task | None = None
_previous_mode: str | None = None


class LogBody(BaseModel):
    type: Literal["feed", "diaper"]
    at: str | None = None  # ISO time; omit for now
    # Feed only. Omit to use the default from Baby settings (Siri, shortcuts);
    # send null to log a feed with no amount.
    ounces: float | None = None
    show_seconds: int = Field(0, ge=0, le=120)  # 0 = leave the display alone


def _switch(mode: str) -> None:
    """Change the running display without touching cycles or the weather lock."""
    start_display(mode)
    settings = read_settings()
    settings["active_display"] = mode
    write_settings(settings)


async def _revert_after(seconds: int) -> None:
    global _previous_mode
    # If this task is cancelled (logged again), the new timer keeps _previous_mode.
    await asyncio.sleep(seconds)
    try:
        # Only go back if nobody changed the display in the meantime.
        if (
            _previous_mode
            and read_settings().get("active_display") == "baby"
            and active_cycle() is None
            and is_running()
        ):
            _switch(_previous_mode)
            logger.info(f"Baby screen done, back to {_previous_mode}")
    except Exception:
        logger.exception("Could not return to the previous display")
    _previous_mode = None


def _show_baby(seconds: int) -> bool:
    global _revert_task, _previous_mode
    pending = _revert_task is not None and not _revert_task.done()
    if pending:
        _revert_task.cancel()  # logged again: restart the timer, same previous mode
    else:
        settings = read_settings()
        current = settings.get("active_display")
        # Leave a stopped display, a running cycle, or a chosen Baby screen alone.
        if not is_running() or active_cycle() is not None or current == "baby":
            return False
        try:
            _switch("baby")
        except Exception:
            # Baby could not start (e.g. sudo rules not updated yet). Put the
            # old screen back so the panel is not left dark.
            logger.exception("Baby screen failed to start, restoring %s", current)
            try:
                _switch(current)
            except Exception:
                logger.exception("Could not restore %s either", current)
            return False
        _previous_mode = current
    _revert_task = asyncio.create_task(_revert_after(seconds))
    return True


@router.get("/log")
async def get_log(limit: int = Query(50, ge=1, le=500)):
    return JSONResponse(baby.snapshot(limit))


@router.post("/log")
async def add_log(body: LogBody):
    try:
        ounces = body.ounces
        if "ounces" not in body.model_fields_set:
            ounces = baby.read_baby_settings()["default_ounces"]
        event = baby.add_event(body.type, body.at, ounces)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    logger.info(f"Baby log: {event['type']} at {event['at']}")
    shown = False
    if body.show_seconds:
        try:
            shown = _show_baby(body.show_seconds)
        except Exception:
            # The log is saved. A display hiccup must not fail the request.
            logger.exception("Could not show the Baby screen")
    return JSONResponse({"event": event, "shown": shown})


class EditBody(BaseModel):
    # Send only what changes. ounces null clears a feed's amount.
    at: str | None = None
    ounces: float | None = None


@router.patch("/log/{event_id}")
async def edit_log(event_id: str, body: EditBody):
    fields = {}
    if "at" in body.model_fields_set:
        fields["at"] = body.at
    if "ounces" in body.model_fields_set:
        fields["ounces"] = body.ounces
    try:
        event = baby.update_event(event_id, **fields)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if event is None:
        raise HTTPException(status_code=404, detail="no such event")
    logger.info(f"Baby log edited: {event}")
    return JSONResponse({"event": event})


@router.delete("/log/{event_id}")
async def delete_log(event_id: str):
    if not baby.delete_event(event_id):
        raise HTTPException(status_code=404, detail="no such event")
    return JSONResponse({"deleted": event_id})


class BabySettingsBody(BaseModel):
    # Send only what changes. null clears a value.
    default_ounces: float | None = None
    feed_alert_seconds: int | None = None


@router.post("/alert/ack")
async def ack_alert():
    """Acknowledge the overdue-feed alert, clearing it from the LED panel."""
    return JSONResponse({"acknowledged": baby.ack_feed_alert()})


@router.get("/alert")
async def get_alert():
    """The overdue feed (with acked true/false), or null."""
    return JSONResponse({"alert": baby.overdue_feed()})


@router.get("/settings")
async def get_settings():
    return JSONResponse(baby.read_baby_settings())


@router.put("/settings")
async def update_settings(body: BabySettingsBody):
    changes = {}
    try:
        if "default_ounces" in body.model_fields_set:
            changes["default_ounces"] = baby.clean_ounces(body.default_ounces)
        if "feed_alert_seconds" in body.model_fields_set:
            changes["feed_alert_seconds"] = baby.clean_alert_seconds(
                body.feed_alert_seconds
            )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return JSONResponse(baby.save_baby_settings(changes))
