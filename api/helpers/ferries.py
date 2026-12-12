"""Washington State Ferries (WSF) data through the WSDOT Traveler API.

Docs: https://wsdot.wa.gov/traffic/api/Documentation/index.html
Access code: https://wsdot.wa.gov/traffic/api (free, sent by email).

The access code is a query parameter, so it can appear in the text of a requests
exception. Never log an exception message from here; log only its class name or
the HTTP status.

WSF times are Pacific time no matter where the device is, so they are always
shown in America/Los_Angeles.
"""

import logging
import re
import threading
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://www.wsdot.wa.gov/Ferries/API"
TIMEOUT_S = 10
PACIFIC = ZoneInfo("America/Los_Angeles")
CODE_RE = re.compile(r"^[A-Za-z0-9\-]{8,64}$")
MAX_ITEMS = 40  # WSF runs 21 boats and 20 terminals
VIEWS = ("boat", "terminal", "both")

# Saturated colors only: mid-level colors read as white on the LED panel.
GREEN = [0, 200, 60]
ORANGE = [237, 132, 40]
RED = [238, 53, 46]

DEFAULT_SETTINGS = {
    "access_code": "",
    "view": "both",
    "boats": [],
    # False until every boat has been picked once by default (on the first
    # working access code). After that, an empty list means "none".
    "boats_seeded": False,
    "terminals": [],
    "current": "",
    "cycle": True,
    "cycle_time": "20",
}


class FerryError(Exception):
    """status is one of: no_key, bad_key, unreachable."""

    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


# ── Settings ────────────────────────────────────────────────────────────────


def clean_items(raw) -> list:
    """[{id:int, name:str}], no repeats, at most MAX_ITEMS."""
    out, seen = [], set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        iid = item.get("id")
        if not isinstance(iid, int) or isinstance(iid, bool) or iid in seen:
            continue
        seen.add(iid)
        name = item.get("name")
        out.append(
            {"id": iid, "name": name.strip()[:40] if isinstance(name, str) else ""}
        )
    return out[:MAX_ITEMS]


def playlist(ferry: dict) -> list:
    """Item keys the display rotates through, e.g. ['boat:2', 'terminal:1']."""
    items = []
    if ferry["view"] in ("boat", "both"):
        items += [f"boat:{b['id']}" for b in ferry["boats"]]
    if ferry["view"] in ("terminal", "both"):
        items += [f"terminal:{t['id']}" for t in ferry["terminals"]]
    return items


def normalize_ferry(raw) -> dict:
    """Fill in missing or malformed fields so old settings.json files load."""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_SETTINGS)
    code = raw.get("access_code")
    out["access_code"] = code.strip() if isinstance(code, str) else ""
    out["view"] = raw.get("view") if raw.get("view") in VIEWS else "both"
    out["boats"] = clean_items(raw.get("boats"))
    # Older files have no flag; boats already picked count as seeded.
    out["boats_seeded"] = bool(raw.get("boats_seeded")) or bool(out["boats"])
    out["terminals"] = clean_items(raw.get("terminals"))
    items = playlist(out)
    cur = raw.get("current")
    out["current"] = cur if cur in items else (items[0] if items else "")
    out["cycle"] = bool(raw.get("cycle", True))
    try:
        ct = int(str(raw.get("cycle_time", "20")))
        out["cycle_time"] = str(ct if ct > 0 else 20)
    except ValueError:
        out["cycle_time"] = "20"
    return out


def public_ferry(ferry: dict) -> dict:
    """The settings as the website sees them. The code is never included."""
    out = {k: v for k, v in ferry.items() if k != "access_code"}
    code = ferry["access_code"]
    out["has_key"] = bool(code)
    out["key_hint"] = code[-4:] if len(code) >= 12 else ""
    out["playlist"] = playlist(ferry)
    return out


# ── Time helpers ────────────────────────────────────────────────────────────

_DATE_RE = re.compile(r"/Date\((-?\d+)")


def parse_date(value) -> datetime | None:
    """WSF dates look like /Date(1797111000000-0800)/ (epoch milliseconds)."""
    m = _DATE_RE.match(value) if isinstance(value, str) else None
    if not m:
        return None
    ts = datetime.fromtimestamp(int(m.group(1)) / 1000, tz=timezone.utc)
    return ts.astimezone(PACIFIC)


def clock_label(dt: datetime | None) -> str:
    """3:15p style, Pacific time."""
    if not dt:
        return ""
    hour = dt.hour % 12 or 12
    return f"{hour}:{dt.minute:02d}{'a' if dt.hour < 12 else 'p'}"


def _minutes_until(dt: datetime | None) -> int | None:
    if not dt:
        return None
    return int((dt - datetime.now(tz=PACIFIC)).total_seconds() // 60)


# ── HTTP ────────────────────────────────────────────────────────────────────


def _get(path: str, code: str):
    if not code:
        raise FerryError("no_key")
    try:
        resp = requests.get(
            f"{BASE_URL}/{path}",
            params={"apiaccesscode": code},
            headers={"Accept": "application/json"},
            timeout=TIMEOUT_S,
        )
    except requests.RequestException as e:
        logger.warning(f"WSF request failed: {type(e).__name__}")
        raise FerryError("unreachable")
    if resp.status_code in (400, 401, 403):
        # WSDOT answers a wrong access code with a 4xx.
        raise FerryError("bad_key")
    if resp.status_code >= 400:
        logger.warning(f"WSF HTTP {resp.status_code}")
        raise FerryError("unreachable")
    try:
        data = resp.json()
    except ValueError:
        raise FerryError("bad_key")
    if not isinstance(data, list):
        # Errors come back as a JSON string or object, not a list.
        raise FerryError("bad_key")
    return data


_cache: dict = {}
_cache_lock = threading.Lock()


def _cached(path: str, ttl: float, code: str) -> list:
    """Shared cache so the website and display together stay well under any
    WSF rate limit."""
    with _cache_lock:
        hit = _cache.get(path)
        if hit and hit[2] == code and time.time() - hit[0] < ttl:
            return hit[1]
    data = _get(path, code)
    with _cache_lock:
        _cache[path] = (time.time(), data, code)
    return data


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def check_key(code: str) -> None:
    """Raise FerryError unless the code works."""
    _get("Terminals/rest/terminallocations", code)


# ── Data ────────────────────────────────────────────────────────────────────


def terminals(code: str) -> list:
    data = _cached("Terminals/rest/terminallocations", 3600, code)
    out = [
        {
            "id": t["TerminalID"],
            "name": t.get("TerminalName") or "",
            "abbrev": t.get("TerminalAbbrev") or "",
            "lat": t.get("Latitude"),
            "lon": t.get("Longitude"),
        }
        for t in data
        if isinstance(t, dict) and isinstance(t.get("TerminalID"), int)
    ]
    return sorted(out, key=lambda t: t["name"])


def _vessel_status(v: dict) -> tuple:
    if not v.get("InService"):
        return "Out of service", RED
    if v.get("AtDock"):
        return "At dock", ORANGE
    return "Underway", GREEN


def _vessel(v: dict) -> dict:
    status, color = _vessel_status(v)
    eta = parse_date(v.get("Eta"))
    departs = parse_date(v.get("ScheduledDeparture"))
    left = parse_date(v.get("LeftDock")) or departs
    speed = v.get("Speed")
    # Share of the crossing done, 0..1, for the panel's trip bar.
    progress = None
    if v.get("AtDock"):
        progress = 0.0
    elif left and eta and eta > left:
        now = datetime.now(tz=PACIFIC)
        done = (now - left).total_seconds() / (eta - left).total_seconds()
        progress = round(max(0.0, min(1.0, done)), 3)
    return {
        "id": v["VesselID"],
        "name": v.get("VesselName") or "",
        "lat": v.get("Latitude"),
        "lon": v.get("Longitude"),
        "speed": round(speed) if isinstance(speed, (int, float)) else None,
        "heading": v.get("Heading"),
        "in_service": bool(v.get("InService")),
        "at_dock": bool(v.get("AtDock")),
        "from": v.get("DepartingTerminalName") or "",
        "to": v.get("ArrivingTerminalName") or "",
        "from_abbrev": v.get("DepartingTerminalAbbrev") or "",
        "to_abbrev": v.get("ArrivingTerminalAbbrev") or "",
        "progress": progress,
        "eta": clock_label(eta),
        "eta_minutes": _minutes_until(eta),
        "departs": clock_label(departs),
        "departs_minutes": _minutes_until(departs),
        "status": status,
        "color": color,
    }


def vessels(code: str) -> list:
    data = _cached("Vessels/rest/vessellocations", 10, code)
    out = [
        _vessel(v)
        for v in data
        if isinstance(v, dict) and isinstance(v.get("VesselID"), int)
    ]
    return sorted(out, key=lambda v: v["name"])


def _hex_to_rgb(value) -> list | None:
    h = (value or "").lstrip("#") if isinstance(value, str) else ""
    try:
        return [int(h[i : i + 2], 16) for i in (0, 2, 4)] if len(h) == 6 else None
    except ValueError:
        return None


def sailings(code: str, terminal_id: int, limit: int = 4) -> list:
    """Upcoming departures from a terminal with drive-up space left.

    Only the 13 terminals with vehicle space data are in this feed; any other
    terminal returns an empty list.
    """
    data = _cached("Terminals/rest/terminalsailingspace", 30, code)
    now = datetime.now(tz=PACIFIC)
    out = []
    for t in data:
        if not isinstance(t, dict) or t.get("TerminalID") != terminal_id:
            continue
        for d in t.get("DepartingSpaces") or []:
            when = parse_date(d.get("Departure"))
            if not when or when < now:
                continue
            first = (d.get("SpaceForArrivalTerminals") or [{}])[0] or {}
            # Either "Anacortes -> Friday Harbor" or just "Bremerton".
            parts = [p.strip() for p in (first.get("TerminalName") or "").split("->")]
            dest = parts[1] if len(parts) > 1 else parts[0]
            show = bool(first.get("DisplayDriveUpSpace"))
            spaces = first.get("DriveUpSpaceCount") if show else None
            cancelled = bool(d.get("IsCancelled"))
            color = _hex_to_rgb(first.get("DriveUpSpaceHexColor")) or GREEN
            out.append(
                {
                    "time": clock_label(when),
                    "minutes": int((when - now).total_seconds() // 60),
                    "destination": dest,
                    "boat": d.get("VesselName") or "",
                    "spaces": spaces if isinstance(spaces, int) else None,
                    "max_spaces": d.get("MaxSpaceCount"),
                    "cancelled": cancelled,
                    "color": RED if cancelled else color,
                }
            )
        break
    out.sort(key=lambda s: s["minutes"])
    return out[:limit]


def terminals_with_space(code: str) -> set:
    data = _cached("Terminals/rest/terminalsailingspace", 30, code)
    return {t.get("TerminalID") for t in data if isinstance(t, dict)}
