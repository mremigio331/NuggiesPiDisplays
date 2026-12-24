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

from helpers.config import read_settings, write_settings

logger = logging.getLogger(__name__)

_PATH = Path(__file__).resolve().parents[1] / "baby_log.json"
_LOCK = Path(str(_PATH) + ".lock")

EVENT_TYPES = ("feed", "diaper")
MAX_EVENTS = 1000
MAX_OUNCES = 20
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
    oz = event.get("ounces")
    if oz is not None and not isinstance(oz, (int, float)):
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


def clean_ounces(value) -> float | None:
    """Ounces rounded to a tenth, or None. Raises ValueError when out of range."""
    if value is None or value == "":
        return None
    oz = round(float(value), 1)
    if not 0 < oz <= MAX_OUNCES:
        raise ValueError(f"ounces must be more than 0 and at most {MAX_OUNCES}")
    return oz


def add_event(
    event_type: str, at: str | None = None, ounces: float | None = None
) -> dict:
    """Log a feed or diaper change at `at` (ISO time), or now. A feed can carry
    ounces. Raises ValueError."""
    if event_type not in EVENT_TYPES:
        raise ValueError(f"type must be one of {EVENT_TYPES}")
    when = _parse(at) if at else now()
    if when > now() + _FUTURE_SLACK:
        raise ValueError("time is in the future")
    event = {"id": uuid.uuid4().hex[:12], "type": event_type, "at": _iso(when)}
    oz = clean_ounces(ounces) if event_type == "feed" else None
    if oz is not None:
        event["ounces"] = oz
    with FileLock(_LOCK):
        events = _read()
        events.append(event)
        _write(events)
    return event


_UNSET = object()


def update_event(event_id: str, at=_UNSET, ounces=_UNSET) -> dict | None:
    """Change a logged event's time and/or a feed's ounces. Only the fields
    passed change; ounces=None clears the amount. Returns the event, or None
    if there is no such event. Raises ValueError on a bad value."""
    if at is not _UNSET:
        when = _parse(at) if at else None
        if when is None:
            raise ValueError("time is required")
        if when > now() + _FUTURE_SLACK:
            raise ValueError("time is in the future")
    oz = clean_ounces(ounces) if ounces is not _UNSET else _UNSET
    with FileLock(_LOCK):
        events = _read()
        event = next((e for e in events if e["id"] == event_id), None)
        if event is None:
            return None
        if at is not _UNSET:
            event["at"] = _iso(when)
        if oz is not _UNSET and event["type"] == "feed":
            if oz is None:
                event.pop("ounces", None)
            else:
                event["ounces"] = oz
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
    return {
        "now": _iso(now()),
        "last": last,
        "today": _today(events),
        "events": events[:limit],
    }


def _today(events: list) -> dict:
    """Counts and feed ounces since midnight in the device's time zone."""
    today = now().astimezone().date()
    out = {"feeds": 0, "diapers": 0, "ounces": 0.0}
    for e in events:
        if _parse(e["at"]).astimezone().date() != today:
            continue
        if e["type"] == "feed":
            out["feeds"] += 1
            out["ounces"] += e.get("ounces") or 0
        else:
            out["diapers"] += 1
    out["ounces"] = round(out["ounces"], 1)
    return out


# ── Settings ────────────────────────────────────────────────────────────────

# feed_alert_seconds: warn on the website when the last feed is older than
# this. None (the default) turns the alert off.
DEFAULT_SETTINGS = {"default_ounces": None, "feed_alert_seconds": None}
MAX_ALERT_SECONDS = 24 * 3600


def clean_alert_seconds(value) -> int | None:
    """Whole seconds, or None. Raises ValueError when out of range."""
    if value is None or value == "":
        return None
    seconds = int(round(float(value)))
    if not 0 < seconds <= MAX_ALERT_SECONDS:
        raise ValueError("the alert must be more than 0 and at most 24 hours")
    return seconds


def read_baby_settings() -> dict:
    raw = read_settings().get("baby")
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_SETTINGS)
    alert = raw.get("feed_alert_seconds")
    if alert is None and raw.get("feed_alert_hours") is not None:
        try:  # saved by the first version of the alert, in hours
            alert = float(raw["feed_alert_hours"]) * 3600
        except (TypeError, ValueError):
            alert = None
    for key, clean, value in (
        ("default_ounces", clean_ounces, raw.get("default_ounces")),
        ("feed_alert_seconds", clean_alert_seconds, alert),
    ):
        try:
            out[key] = clean(value)
        except (TypeError, ValueError):
            out[key] = None
    return out


def save_baby_settings(changes: dict) -> dict:
    """Save only the keys given; the rest keep their saved values."""
    settings = read_settings()
    raw = settings.get("baby") if isinstance(settings.get("baby"), dict) else {}
    keep = {k: raw[k] for k in ("alert_ack", "alert_woke") if k in raw}
    settings["baby"] = {**keep, **read_baby_settings(), **changes}
    write_settings(settings)
    return read_baby_settings()


# ── Feed alert takeover ─────────────────────────────────────────────────────
#
# Like a done timer, an overdue feed takes over the LED panel until someone
# acknowledges it: a Button 1/2 tap, "Got it" on the website, or logging a
# feed. The acknowledgement is for that one feed (by id), so the next overdue
# feed alerts again. Settings keep it under baby.alert_ack (feed id) and
# baby.alert_woke (feed id the display was last woken for).


def _last_feed() -> dict | None:
    with FileLock(_LOCK):
        events = _read()
    feeds = [e for e in events if e["type"] == "feed"]
    return max(feeds, key=lambda e: e["at"]) if feeds else None


def overdue_feed(settings: dict | None = None) -> dict | None:
    """The last feed when it is older than the alert time, else None."""
    settings = settings if settings is not None else read_settings()
    raw = settings.get("baby") if isinstance(settings.get("baby"), dict) else {}
    limit = read_baby_settings()["feed_alert_seconds"]
    if not limit:
        return None
    last = _last_feed()
    if not last:
        return None
    if (now() - _parse(last["at"])).total_seconds() <= limit:
        return None
    return {**last, "acked": raw.get("alert_ack") == last["id"], "limit": limit}


def feed_overlay(settings: dict | None = None) -> dict | None:
    """Full-screen overlay for an overdue feed that nobody acknowledged."""
    feed = overdue_feed(settings)
    if not feed or feed["acked"]:
        return None
    return {
        "kind": "feed",
        "last_at": _parse(feed["at"]).timestamp(),
        "ounces": feed.get("ounces"),
        "limit": feed["limit"],
    }


def _set_baby_key(key: str, value) -> None:
    settings = read_settings()
    baby = settings.get("baby") if isinstance(settings.get("baby"), dict) else {}
    baby[key] = value
    settings["baby"] = baby
    write_settings(settings)


def ack_feed_alert() -> bool:
    """Acknowledge the current overdue feed. False when nothing was showing."""
    overlay_feed = overdue_feed()
    if not overlay_feed or overlay_feed["acked"]:
        return False
    _set_baby_key("alert_ack", overlay_feed["id"])
    logger.info("Feed alert acknowledged")
    return True


def feed_alert_due_to_wake() -> bool:
    """True once per overdue feed: the moment to turn the display on for it."""
    settings = read_settings()
    feed = overdue_feed(settings)
    if not feed or feed["acked"]:
        return False
    baby = settings.get("baby") if isinstance(settings.get("baby"), dict) else {}
    if baby.get("alert_woke") == feed["id"]:
        return False
    _set_baby_key("alert_woke", feed["id"])
    return True
