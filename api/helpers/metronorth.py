"""Metro-North real-time departures from the MTA's public GTFS-realtime feed.

No API key is needed. The feed covers every Metro-North train at once, so one
fetch is cached and shared by every request for CACHE_S seconds.

Station list: api/data/metronorth_stations.json, built from the static GTFS by
scripts/build_metronorth_stations.py.

Track and train status ("On-Time", "Late") ride in an MTA extension on each
StopTimeUpdate (field 1005, MtaRailroadStopTimeUpdate). The standard bindings
keep it as unknown bytes, so _rail_extension() reads those bytes directly.
"""

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

import requests
from google.transit import gtfs_realtime_pb2

logger = logging.getLogger(__name__)

FEED_URL = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/mnr%2Fgtfs-mnr"
STATIONS_FILE = (
    Path(__file__).resolve().parent.parent / "data" / "metronorth_stations.json"
)
LINES_FILE = STATIONS_FILE.with_name("metronorth_lines.json")
TIMEOUT_S = 10
CACHE_S = 20
GRAND_CENTRAL = "1"

# route_id -> name, panel letter, colour. Colours are the MTA line colours,
# brightened where the real one reads too dark on the LED panel.
ROUTES = {
    "1": {"name": "Hudson", "letter": "H", "color": (0, 160, 60)},
    "2": {"name": "Harlem", "letter": "H", "color": (0, 90, 255)},
    "3": {"name": "New Haven", "letter": "N", "color": (238, 0, 52)},
    "4": {"name": "New Canaan", "letter": "C", "color": (238, 0, 52)},
    "5": {"name": "Danbury", "letter": "D", "color": (238, 0, 52)},
    "6": {"name": "Waterbury", "letter": "W", "color": (238, 0, 52)},
}
_UNKNOWN_ROUTE = {"name": "Metro-North", "letter": "M", "color": (255, 255, 255)}

DEFAULT_SETTINGS = {
    "disabled": [],  # every station is in rotation unless switched off here
    "current_station": GRAND_CENTRAL,
    "cycle": True,
    "cycle_time": "300",
}


class MetroNorthError(Exception):
    """status is unreachable."""

    def __init__(self, status: str = "unreachable"):
        super().__init__(status)
        self.status = status


# ── Stations ────────────────────────────────────────────────────────────────

_stations: dict | None = None


def stations() -> dict:
    """id -> {id, name, lat, lon, lines}. Loaded once."""
    global _stations
    if _stations is None:
        try:
            data = json.loads(STATIONS_FILE.read_text())
            _stations = {s["id"]: s for s in data}
        except (OSError, ValueError) as e:
            logger.error(f"Could not load Metro-North stations: {type(e).__name__}")
            _stations = {}
    return _stations


def station_list() -> list:
    """Every station, with its lines named, for the website picker."""
    out = []
    for s in stations().values():
        out.append(
            {
                "id": s["id"],
                "name": s["name"],
                "lines": [ROUTES.get(r, _UNKNOWN_ROUTE)["name"] for r in s["lines"]],
                "lat": s["lat"],
                "lon": s["lon"],
                "color": list(ROUTES.get(s["lines"][0], _UNKNOWN_ROUTE)["color"]),
            }
        )
    return sorted(out, key=lambda s: s["name"])


_lines: list | None = None


def line_paths() -> list:
    """One path per line, for the website map. Loaded once."""
    global _lines
    if _lines is None:
        try:
            raw = json.loads(LINES_FILE.read_text())
        except (OSError, ValueError) as e:
            logger.error(f"Could not load Metro-North lines: {type(e).__name__}")
            raw = []
        _lines = [
            {
                "route_id": l["route_id"],
                "name": ROUTES.get(l["route_id"], _UNKNOWN_ROUTE)["name"],
                "color": list(ROUTES.get(l["route_id"], _UNKNOWN_ROUTE)["color"]),
                "path": l["path"],
            }
            for l in raw
        ]
    return _lines


def station_name(station_id: str) -> str:
    s = stations().get(station_id)
    return s["name"] if s else station_id


# ── Settings ────────────────────────────────────────────────────────────────


def normalize_metronorth(raw) -> dict:
    """Fill in missing or malformed fields so old settings.json files load.

    Like the subway, every station is on by default; settings keep only the
    ones switched off, so a station Metro-North adds later starts on too.
    """
    raw = raw if isinstance(raw, dict) else {}
    known = stations()
    out = dict(DEFAULT_SETTINGS)
    off = []
    for sid in raw.get("disabled") or []:
        sid = str(sid)
        if sid not in off and (not known or sid in known):
            off.append(sid)
    out["disabled"] = off
    cur = str(raw.get("current_station", ""))
    out["current_station"] = (
        cur if (cur in known or not known) and cur else GRAND_CENTRAL
    )
    out["cycle"] = bool(raw.get("cycle", True))
    try:
        ct = int(str(raw.get("cycle_time", "300")))
        out["cycle_time"] = str(ct if ct > 0 else 300)
    except ValueError:
        out["cycle_time"] = "300"
    return out


def enabled_ids(mn: dict) -> list:
    off = set(mn["disabled"])
    return [sid for sid in stations() if sid not in off]


def public_metronorth(mn: dict) -> dict:
    """Settings plus the enabled list, for the website and display."""
    out = dict(mn)
    out["enabled"] = enabled_ids(mn)
    out["current_name"] = station_name(mn["current_station"])
    return out


# ── Feed ────────────────────────────────────────────────────────────────────

_cache: dict = {"at": 0.0, "feed": None}
_cache_lock = threading.Lock()


def _fetch_feed() -> gtfs_realtime_pb2.FeedMessage:
    with _cache_lock:
        if _cache["feed"] is not None and time.time() - _cache["at"] < CACHE_S:
            return _cache["feed"]
    try:
        resp = requests.get(FEED_URL, timeout=TIMEOUT_S)
        resp.raise_for_status()
        feed = gtfs_realtime_pb2.FeedMessage()
        feed.ParseFromString(resp.content)
    except requests.RequestException as e:
        logger.warning(f"Metro-North feed request failed: {type(e).__name__}")
        raise MetroNorthError()
    except Exception as e:  # bad protobuf
        logger.warning(f"Metro-North feed could not be read: {type(e).__name__}")
        raise MetroNorthError()
    with _cache_lock:
        _cache["at"], _cache["feed"] = time.time(), feed
    return feed


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    n = shift = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            return n, i
        shift += 7


def _fields(buf: bytes):
    """Yield (field_number, wire_type, value) for one protobuf message."""
    i = 0
    while i < len(buf):
        key, i = _varint(buf, i)
        num, wire = key >> 3, key & 7
        if wire == 0:
            val, i = _varint(buf, i)
        elif wire == 2:
            size, i = _varint(buf, i)
            val, i = buf[i : i + size], i + size
        elif wire == 1:
            val, i = buf[i : i + 8], i + 8
        elif wire == 5:
            val, i = buf[i : i + 4], i + 4
        else:
            return
        yield num, wire, val


def _rail_extension(stu) -> tuple[str, str]:
    """(track, status) from the MTA extension on a StopTimeUpdate."""
    track = status = ""
    try:
        for num, wire, val in _fields(stu.SerializeToString()):
            if num != 1005 or wire != 2:
                continue
            for n, w, v in _fields(val):
                if w != 2:
                    continue
                if n == 1:
                    track = v.decode("utf-8", "replace").strip()
                elif n == 2:
                    status = v.decode("utf-8", "replace").strip()
    except (IndexError, ValueError):
        pass
    return track, status


def next_departures(station_id: str, limit: int = 4) -> list:
    """Trains leaving this station, soonest first.

    A train whose last stop is this station is arriving, not leaving, so it
    is left out (for example New Haven trains ending at Grand Central).
    """
    feed = _fetch_feed()
    now = time.time()
    out = []
    for entity in feed.entity:
        if not entity.HasField("trip_update"):
            continue
        tu = entity.trip_update
        updates = list(tu.stop_time_update)
        if not updates or updates[-1].stop_id == station_id:
            continue
        for stu in updates[:-1]:
            if stu.stop_id != station_id:
                continue
            when = stu.departure.time or stu.arrival.time
            if not when or when < now - 30:
                break
            route = ROUTES.get(tu.trip.route_id, _UNKNOWN_ROUTE)
            track, status = _rail_extension(stu)
            out.append(
                {
                    "route": route["letter"],
                    "route_name": route["name"],
                    "color": list(route["color"]),
                    "destination": station_name(updates[-1].stop_id),
                    "arrival_minutes": max(0, int((when - now) // 60)),
                    "departure_time": datetime.fromtimestamp(when).strftime("%-I:%M"),
                    "track": track,
                    "status": status,
                }
            )
            break
    out.sort(key=lambda t: t["arrival_minutes"])
    return out[:limit]
