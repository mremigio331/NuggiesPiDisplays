"""Baby feed and diaper log.

Events live in api/baby_log.json (not in settings.json), so the log survives a
settings reset. Times are stored in UTC; the display and website convert.
Writes are atomic (temp file, fsync, rename) so a power loss can't leave a
half-written log.
"""

import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from filelock import FileLock

logger = logging.getLogger(__name__)

_PATH = Path(__file__).resolve().parents[1] / "baby_log.json"
_LOCK = Path(str(_PATH) + ".lock")

EVENT_TYPES = ("feed", "diaper")
MAX_EVENTS = 1000
_FUTURE_SLACK = timedelta(minutes=5)


def _iso(dt: datetime) -> str:
    return (
        dt.astimezone(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _parse(value: str) -> datetime:
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _valid(event) -> bool:
    if not isinstance(event, dict):
        return False
    if event.get("type") not in EVENT_TYPES or not isinstance(event.get("id"), str):
        return False
    try:
        _parse(event.get("at", ""))
    except (ValueError, AttributeError):
        return False
    return True


def _read() -> list:
    try:
        raw = _PATH.read_text()
    except FileNotFoundError:
        return []
    except OSError:
        logger.exception("Could not read the baby log")
        return []
    try:
        data = json.loads(raw)
        events = data["events"]
        if not isinstance(events, list):
            raise ValueError("events is not a list")
    except (ValueError, KeyError, TypeError):
        # Keep the bad file for a look, start a fresh log.
        aside = _PATH.with_suffix(".json.corrupt")
        logger.error(f"Baby log is unreadable, moved to {aside.name}")
        try:
            os.replace(_PATH, aside)
        except OSError:
            pass
        return []
    return [e for e in events if _valid(e)]


def _write(events: list) -> None:
    events = sorted(events, key=lambda e: e["at"])[-MAX_EVENTS:]
    tmp = _PATH.with_suffix(".json.tmp")
    with open(tmp, "w") as f:
        json.dump({"events": events}, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, _PATH)


def now() -> datetime:
    return datetime.now(timezone.utc)


def add_event(event_type: str, at: str | None = None) -> dict:
    """Log a feed or diaper change at `at` (ISO time), or now. Raises ValueError."""
    if event_type not in EVENT_TYPES:
        raise ValueError(f"type must be one of {EVENT_TYPES}")
    when = _parse(at) if at else now()
    if when > now() + _FUTURE_SLACK:
        raise ValueError("time is in the future")
    event = {"id": uuid.uuid4().hex[:12], "type": event_type, "at": _iso(when)}
    with FileLock(_LOCK):
        events = _read()
        events.append(event)
        _write(events)
    return event


def delete_event(event_id: str) -> bool:
    with FileLock(_LOCK):
        events = _read()
        kept = [e for e in events if e["id"] != event_id]
        if len(kept) == len(events):
            return False
        _write(kept)
    return True


def snapshot(limit: int = 50) -> dict:
    """Latest event per type, plus the most recent events, newest first."""
    with FileLock(_LOCK):
        events = _read()
    events.sort(key=lambda e: e["at"], reverse=True)
    last = {t: next((e for e in events if e["type"] == t), None) for t in EVENT_TYPES}
    return {"now": _iso(now()), "last": last, "events": events[:limit]}
