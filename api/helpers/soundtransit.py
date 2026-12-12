"""Sound Transit real-time arrivals through the OneBusAway (OBA) API.

Docs: https://developer.onebusaway.org/api/where
Key:  request one from
https://www.soundtransit.org/help-contacts/business-information/open-transit-data-otd

The API key is a query parameter, so it can show up in the text of a requests
exception. Never log an exception message from here; log only its class name or
the HTTP status.
"""

import logging
import re
import threading
import time

import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://api.pugetsound.onebusaway.org/api/where"
AGENCY_ID = "40"  # Sound Transit
TIMEOUT_S = 10
CACHE_S = 15
MAX_STOPS = 20
KEY_RE = re.compile(r"^[A-Za-z0-9._\-]{1,100}$")
ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")

# Saturated colors only: mid-level colors read as white on the LED panel.
_LINE_COLORS = {
    "1 Line": (0, 170, 60),
    "2 Line": (0, 120, 255),
    "T Line": (255, 100, 0),
    "N Line": (0, 80, 255),
    "S Line": (0, 80, 255),
}
_DEFAULT_COLOR = (0, 90, 255)

DEFAULT_SETTINGS = {
    "api_key": "",
    "stops": [],
    "current_stop": "",
    "cycle": True,
    "cycle_time": "60",
}


class SoundTransitError(Exception):
    """status is one of: no_key, bad_key, unreachable."""

    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


def normalize_soundtransit(raw) -> dict:
    """Fill in missing or malformed fields so old settings.json files load."""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_SETTINGS)
    key = raw.get("api_key")
    out["api_key"] = key.strip() if isinstance(key, str) else ""
    stops, seen = [], set()
    for s in raw.get("stops") or []:
        if not isinstance(s, dict):
            continue
        sid = s.get("id")
        if not isinstance(sid, str) or not ID_RE.match(sid) or sid in seen:
            continue
        seen.add(sid)
        name = s.get("name")
        stops.append({"id": sid, "name": name[:60] if isinstance(name, str) else sid})
    out["stops"] = stops[:MAX_STOPS]
    ids = [s["id"] for s in out["stops"]]
    cur = raw.get("current_stop")
    out["current_stop"] = cur if cur in ids else (ids[0] if ids else "")
    out["cycle"] = bool(raw.get("cycle", True))
    try:
        ct = int(str(raw.get("cycle_time", "60")))
        out["cycle_time"] = str(ct if ct > 0 else 60)
    except ValueError:
        out["cycle_time"] = "60"
    return out


def public_soundtransit(st: dict) -> dict:
    out = {k: v for k, v in st.items() if k != "api_key"}
    key = st["api_key"]
    out["has_key"] = bool(key)
    out["key_hint"] = key[-4:] if len(key) >= 12 else ""
    return out


def _get(path: str, key: str, **params) -> dict:
    if not key:
        raise SoundTransitError("no_key")
    try:
        resp = requests.get(
            f"{BASE_URL}/{path}", params={"key": key, **params}, timeout=TIMEOUT_S
        )
    except requests.RequestException as e:
        logger.warning(f"Sound Transit request failed: {type(e).__name__}")
        raise SoundTransitError("unreachable")
    if resp.status_code in (401, 403):
        raise SoundTransitError("bad_key")
    try:
        body = resp.json()
    except ValueError:
        body = {}
    code = body.get("code", resp.status_code) if isinstance(body, dict) else 0
    if code in (401, 403):
        raise SoundTransitError("bad_key")
    if resp.status_code >= 400 or code != 200:
        logger.warning(f"Sound Transit HTTP {resp.status_code} code={code}")
        raise SoundTransitError("unreachable")
    return body.get("data") or {}


def check_key(key: str) -> None:
    """Raise SoundTransitError unless the key works."""
    _get("current-time.json", key)


def list_routes(key: str) -> list:
    """Rail lines first (1, 2, T, N, S Line), then ST Express buses."""
    data = _get(f"routes-for-agency/{AGENCY_ID}.json", key)
    routes = []
    for r in data.get("list") or []:
        if not r.get("id"):
            continue
        name = r.get("shortName") or r.get("longName") or r["id"]
        routes.append(
            {
                "id": r["id"],
                "name": name,
                "long_name": r.get("longName") or "",
                "rail": name.endswith(" Line"),
            }
        )
    return sorted(routes, key=lambda r: (not r["rail"], r["name"]))


def stops_for_route(key: str, route_id: str) -> list:
    data = _get(f"stops-for-route/{route_id}.json", key)
    stops = (data.get("references") or {}).get("stops") or []
    out = [
        {
            "id": s["id"],
            "name": s.get("name") or s["id"],
            "direction": s.get("direction") or "",
        }
        for s in stops
        if s.get("id")
    ]
    return sorted(out, key=lambda s: (s["name"], s["direction"]))


def _route_label(name: str) -> str:
    """'1 Line' shows as '1', 'S Line' as 'S', ST Express '550' stays '550'."""
    return name.split(" ")[0] if name.endswith(" Line") else name


_cache: dict = {}
_cache_lock = threading.Lock()


def next_arrivals(key: str, stop_id: str, limit: int = 4) -> list:
    """Upcoming arrivals at a stop, soonest first."""
    with _cache_lock:
        hit = _cache.get(stop_id)
        if hit and hit[2] == key and time.time() - hit[0] < CACHE_S:
            return hit[1][:limit]
    data = _get(
        f"arrivals-and-departures-for-stop/{stop_id}.json",
        key,
        minutesBefore=0,
        minutesAfter=90,
    )
    now_ms = time.time() * 1000
    out = []
    for a in (data.get("entry") or {}).get("arrivalsAndDepartures") or []:
        predicted = a.get("predictedArrivalTime") or 0
        when = predicted or a.get("scheduledArrivalTime") or 0
        if not when:
            continue
        mins = int((when - now_ms) // 60000)
        if mins < 0:
            continue
        full = (a.get("routeShortName") or a.get("routeLongName") or "").strip()
        out.append(
            {
                "route": _route_label(full),
                "route_name": full,
                "color": list(_LINE_COLORS.get(full, _DEFAULT_COLOR)),
                "destination": a.get("tripHeadsign") or "",
                "arrival_minutes": mins,
                "realtime": bool(predicted),
            }
        )
    out.sort(key=lambda t: t["arrival_minutes"])
    with _cache_lock:
        _cache[stop_id] = (time.time(), out, key)
    return out[:limit]
