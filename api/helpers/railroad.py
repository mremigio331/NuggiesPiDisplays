"""Real-time departures for the MTA commuter railroads (Metro-North, LIRR).

Both run the same way: one public GTFS-realtime feed per railroad, no API key,
and a station list built from the static GTFS by
scripts/build_railroad_stations.py into api/data/<key>_stations.json and
api/data/<key>_lines.json.

The feed covers every train at once, so one fetch is cached and shared by
every request for CACHE_S seconds.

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

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FEED_BASE = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/"
TIMEOUT_S = 10
CACHE_S = 20
_WHITE = (255, 255, 255)


class RailroadError(Exception):
    """status is unreachable."""

    def __init__(self, status: str = "unreachable"):
        super().__init__(status)
        self.status = status


# ── Feed parsing (shared) ───────────────────────────────────────────────────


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


# ── One railroad ────────────────────────────────────────────────────────────


class Railroad:
    def __init__(
        self,
        key: str,
        label: str,
        feed_path: str,
        default_station: str,
        routes: dict,
    ):
        """routes: route_id -> {"name": ..., "color": (r, g, b)}. Colours are
        the railroad's own, brightened where they read too dark on LEDs."""
        self.key = key
        self.label = label
        self.feed_url = FEED_BASE + feed_path
        self.default_station = default_station
        self.routes = routes
        self.unknown_route = {"name": label, "color": _WHITE}
        self.default_settings = {
            "disabled": [],  # every station is in rotation unless switched off
            "current_station": default_station,
            "cycle": True,
            "cycle_time": "300",
        }
        self._stations: dict | None = None
        self._lines: list | None = None
        self._cache = {"at": 0.0, "feed": None}
        self._lock = threading.Lock()

    def _route(self, route_id: str) -> dict:
        return self.routes.get(route_id, self.unknown_route)

    # Stations ---------------------------------------------------------------

    def stations(self) -> dict:
        """id -> {id, name, lat, lon, lines}. Loaded once."""
        if self._stations is None:
            try:
                data = json.loads((DATA_DIR / f"{self.key}_stations.json").read_text())
                self._stations = {s["id"]: s for s in data}
            except (OSError, ValueError) as e:
                logger.error(
                    f"Could not load {self.label} stations: {type(e).__name__}"
                )
                self._stations = {}
        return self._stations

    def station_list(self) -> list:
        """Every station, with its lines named, for the website."""
        out = [
            {
                "id": s["id"],
                "name": s["name"],
                "lines": [self._route(r)["name"] for r in s["lines"]],
                "lat": s["lat"],
                "lon": s["lon"],
                "color": list(self._route(s["lines"][0])["color"]),
            }
            for s in self.stations().values()
        ]
        return sorted(out, key=lambda s: s["name"])

    def line_paths(self) -> list:
        """Each line's paths (enough to reach all its stations), for the map."""
        if self._lines is None:
            try:
                raw = json.loads((DATA_DIR / f"{self.key}_lines.json").read_text())
            except (OSError, ValueError) as e:
                logger.error(f"Could not load {self.label} lines: {type(e).__name__}")
                raw = []
            self._lines = [
                {
                    "route_id": l["route_id"],
                    "name": self._route(l["route_id"])["name"],
                    "color": list(self._route(l["route_id"])["color"]),
                    "paths": l.get("paths") or [l["path"]],
                }
                for l in raw
            ]
        return self._lines

    def station_name(self, station_id: str) -> str:
        s = self.stations().get(station_id)
        return s["name"] if s else station_id

    # Settings ---------------------------------------------------------------

    def normalize(self, raw) -> dict:
        """Fill in missing or malformed fields so old settings.json files load.

        Like the subway, every station is on by default; settings keep only
        the ones switched off, so a station added later starts on too.
        """
        raw = raw if isinstance(raw, dict) else {}
        known = self.stations()
        out = dict(self.default_settings)
        off = []
        for sid in raw.get("disabled") or []:
            sid = str(sid)
            if sid not in off and (not known or sid in known):
                off.append(sid)
        out["disabled"] = off
        cur = str(raw.get("current_station", ""))
        ok = cur and (cur in known or not known)
        out["current_station"] = cur if ok else self.default_station
        out["cycle"] = bool(raw.get("cycle", True))
        try:
            ct = int(str(raw.get("cycle_time", "300")))
            out["cycle_time"] = str(ct if ct > 0 else 300)
        except ValueError:
            out["cycle_time"] = "300"
        return out

    def enabled_ids(self, settings: dict) -> list:
        off = set(settings["disabled"])
        return [sid for sid in self.stations() if sid not in off]

    def public(self, settings: dict) -> dict:
        """Settings plus the enabled list, for the website and display."""
        out = dict(settings)
        out["enabled"] = self.enabled_ids(settings)
        out["current_name"] = self.station_name(settings["current_station"])
        return out

    # Feed -------------------------------------------------------------------

    def _fetch_feed(self) -> gtfs_realtime_pb2.FeedMessage:
        with self._lock:
            feed = self._cache["feed"]
            if feed is not None and time.time() - self._cache["at"] < CACHE_S:
                return feed
        try:
            resp = requests.get(self.feed_url, timeout=TIMEOUT_S)
            resp.raise_for_status()
            feed = gtfs_realtime_pb2.FeedMessage()
            feed.ParseFromString(resp.content)
        except requests.RequestException as e:
            logger.warning(f"{self.label} feed request failed: {type(e).__name__}")
            raise RailroadError()
        except Exception as e:  # bad protobuf
            logger.warning(f"{self.label} feed could not be read: {type(e).__name__}")
            raise RailroadError()
        with self._lock:
            self._cache["at"], self._cache["feed"] = time.time(), feed
        return feed

    def next_departures(self, station_id: str, limit: int = 4) -> list:
        """Trains leaving this station, soonest first.

        A train whose last stop is this station is arriving, not leaving, so
        it is left out (for example trains ending at Grand Central or Penn).
        """
        feed = self._fetch_feed()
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
                route = self._route(tu.trip.route_id)
                track, status = _rail_extension(stu)
                out.append(
                    {
                        "route_name": route["name"],
                        "color": list(route["color"]),
                        "destination": self.station_name(updates[-1].stop_id),
                        "arrival_minutes": max(0, int((when - now) // 60)),
                        "departure_time": datetime.fromtimestamp(when).strftime(
                            "%-I:%M"
                        ),
                        "track": track,
                        "status": status,
                    }
                )
                break
        out.sort(key=lambda t: t["arrival_minutes"])
        return out[:limit]


# ── The railroads ───────────────────────────────────────────────────────────

METRO_NORTH = Railroad(
    key="metronorth",
    label="Metro-North",
    feed_path="mnr%2Fgtfs-mnr",
    default_station="1",  # Grand Central
    routes={
        "1": {"name": "Hudson", "color": (0, 160, 60)},
        "2": {"name": "Harlem", "color": (0, 90, 255)},
        "3": {"name": "New Haven", "color": (238, 0, 52)},
        "4": {"name": "New Canaan", "color": (238, 0, 52)},
        "5": {"name": "Danbury", "color": (238, 0, 52)},
        "6": {"name": "Waterbury", "color": (238, 0, 52)},
    },
)

LIRR = Railroad(
    key="lirr",
    label="LIRR",
    feed_path="lirr%2Fgtfs-lirr",
    default_station="237",  # Penn Station
    routes={
        "1": {"name": "Babylon", "color": (0, 152, 95)},
        "2": {"name": "Hempstead", "color": (230, 160, 0)},
        "3": {"name": "Oyster Bay", "color": (0, 175, 63)},
        "4": {"name": "Ronkonkoma", "color": (166, 38, 170)},
        "5": {"name": "Montauk", "color": (0, 178, 169)},
        "6": {"name": "Long Beach", "color": (255, 99, 25)},
        "7": {"name": "Far Rockaway", "color": (170, 90, 40)},
        "8": {"name": "West Hempstead", "color": (0, 161, 222)},
        "9": {"name": "Port Washington", "color": (220, 20, 60)},
        "10": {"name": "Port Jefferson", "color": (0, 110, 199)},
        "11": {"name": "Belmont Park", "color": (130, 60, 200)},
        "12": {"name": "City Terminal", "color": (150, 160, 170)},
        "13": {"name": "Greenport", "color": (166, 38, 170)},
    },
)

RAILROADS = {r.key: r for r in (METRO_NORTH, LIRR)}
