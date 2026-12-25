"""Transit endpoints under /api/mta/transit.

Network calls use plain `def` handlers so FastAPI runs them in its threadpool
and a slow upstream API never blocks the event loop.
"""

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from helpers import ferries
from helpers.railroad import RAILROADS, RailroadError
from helpers import soundtransit as st
from helpers.config import read_settings
from helpers.transit import AGENCIES, public_view, read_transit, save_transit

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/transit", tags=["transit"])

_STATUS_HTTP = {"no_key": 400, "bad_key": 401, "unreachable": 502}


def _http(status: str) -> HTTPException:
    return HTTPException(status_code=_STATUS_HTTP.get(status, 502), detail=status)


def _positive_int_str(value: str, field: str) -> str:
    try:
        n = int(value)
        if n <= 0 or n > 3600:
            raise ValueError
    except (TypeError, ValueError):
        raise HTTPException(422, f"{field} must be a whole number from 1 to 3600")
    return str(n)


def _restart_if_showing() -> None:
    """The Transit display reads the agency at start, so restart it when the
    agency changes while it is on screen."""
    if read_settings().get("active_display") != "mta":
        return
    try:
        from helpers.system import SystemManager

        SystemManager().restart_display()
    except Exception as e:
        logger.error(f"Display restart after agency change failed: {type(e).__name__}")


# ── Shared ──────────────────────────────────────────────────────────────────


@router.get("/settings")
async def get_settings():
    return JSONResponse(public_view(read_transit()))


class AgencyUpdate(BaseModel):
    agency: str


@router.put("/settings")
def update_agency(body: AgencyUpdate):
    if body.agency not in AGENCIES:
        raise HTTPException(422, f"agency must be one of {', '.join(AGENCIES)}")
    transit = read_transit()
    changed = transit["agency"] != body.agency
    transit["agency"] = body.agency
    save_transit(transit)
    logger.info(f"Transit agency set to {body.agency}")
    if changed:
        _restart_if_showing()
    return JSONResponse(public_view(read_transit()))


# ── Commuter railroads (Metro-North, LIRR) ──────────────────────────────────
#
# The same six routes for each railroad, under /metronorth/... and /lirr/...
# They are added one railroad at a time (not as /{railroad}/...) so they never
# shadow the Sound Transit and ferry routes below.


class RailroadUpdate(BaseModel):
    cycle: Optional[bool] = None
    cycle_time: Optional[str] = None


class RailroadEnabled(BaseModel):
    station_id: str
    enabled: bool


class RailroadEnabledBulk(BaseModel):
    enabled: bool
    # Omit for every station; send the filtered list to change only those.
    station_ids: list[str] | None = None


class RailroadCurrent(BaseModel):
    station_id: str


def _add_railroad_routes(rr) -> None:
    key = rr.key

    async def stations():
        """Every station with its lines and location."""
        return JSONResponse(rr.station_list())

    async def lines():
        """Each line's path, for the website map."""
        return JSONResponse(rr.line_paths())

    def update(body: RailroadUpdate):
        transit = read_transit()
        if body.cycle is not None:
            transit[key]["cycle"] = body.cycle
        if body.cycle_time is not None:
            transit[key]["cycle_time"] = _positive_int_str(
                body.cycle_time, "cycle_time"
            )
        save_transit(transit)
        return JSONResponse(public_view(read_transit()))

    def set_enabled(body: RailroadEnabled):
        """Turn one station on or off for random cycling, like the subway."""
        if body.station_id not in rr.stations():
            raise HTTPException(404, "Unknown station")
        transit = read_transit()
        off = [s for s in transit[key]["disabled"] if s != body.station_id]
        if not body.enabled:
            off.append(body.station_id)
        transit[key]["disabled"] = off
        save_transit(transit)
        return JSONResponse(public_view(read_transit()))

    def set_enabled_bulk(body: RailroadEnabledBulk):
        """Select all / Deselect all: turn many stations on or off at once."""
        known = rr.stations()
        ids = (
            set(known)
            if body.station_ids is None
            else {s for s in body.station_ids if s in known}
        )
        transit = read_transit()
        off = [s for s in transit[key]["disabled"] if s not in ids]
        if not body.enabled:
            off += [s for s in known if s in ids]
        transit[key]["disabled"] = off
        save_transit(transit)
        return JSONResponse(public_view(read_transit()))

    def set_current(body: RailroadCurrent):
        if body.station_id not in rr.stations():
            raise HTTPException(404, "Unknown station")
        transit = read_transit()
        transit[key]["current_station"] = body.station_id
        save_transit(transit)
        return JSONResponse(public_view(read_transit()))

    def next_trains():
        """Always 200. `status` is ok | no_station | unreachable."""
        sid = read_transit()[key]["current_station"]
        payload = {
            "status": "ok",
            "station_id": sid,
            "station_name": rr.station_name(sid) if sid else "",
            "trains": [],
            "timestamp": datetime.now().isoformat(),
        }
        if not sid:
            payload["status"] = "no_station"
        else:
            try:
                payload["trains"] = rr.next_departures(sid)
            except RailroadError as e:
                payload["status"] = e.status
        return JSONResponse(payload)

    add = router.add_api_route
    add(f"/{key}/stations", stations, methods=["GET"])
    add(f"/{key}/lines", lines, methods=["GET"])
    add(f"/{key}/settings", update, methods=["PUT"])
    add(f"/{key}/enabled", set_enabled, methods=["PUT"])
    add(f"/{key}/enabled/bulk", set_enabled_bulk, methods=["PUT"])
    add(f"/{key}/current", set_current, methods=["PUT"])
    add(f"/{key}/next", next_trains, methods=["GET"])


for _rr in RAILROADS.values():
    _add_railroad_routes(_rr)


# ── Sound Transit ───────────────────────────────────────────────────────────


class SoundTransitUpdate(BaseModel):
    # None leaves the saved key alone, "" clears it.
    api_key: Optional[str] = None
    cycle: Optional[bool] = None
    cycle_time: Optional[str] = None


@router.put("/soundtransit/settings")
def update_soundtransit(body: SoundTransitUpdate):
    transit = read_transit()
    sound = transit["soundtransit"]
    if body.api_key is not None:
        key = body.api_key.strip()
        if key and not st.KEY_RE.match(key):
            raise HTTPException(422, "API key has characters that are not allowed")
        sound["api_key"] = key
    if body.cycle is not None:
        sound["cycle"] = body.cycle
    if body.cycle_time is not None:
        sound["cycle_time"] = _positive_int_str(body.cycle_time, "cycle_time")
    save_transit(transit)
    logger.info("Sound Transit settings updated")  # never log the key
    return JSONResponse(public_view(read_transit()))


class StopItem(BaseModel):
    id: str
    name: str = ""


class StopsUpdate(BaseModel):
    stops: list[StopItem]


@router.put("/soundtransit/stops")
def set_stops(body: StopsUpdate):
    if len(body.stops) > st.MAX_STOPS:
        raise HTTPException(422, f"At most {st.MAX_STOPS} stops")
    for s in body.stops:
        if not st.ID_RE.match(s.id.strip()):
            raise HTTPException(422, "Invalid stop id")
    transit = read_transit()
    transit["soundtransit"]["stops"] = [
        {"id": s.id.strip(), "name": (s.name.strip() or s.id.strip())[:60]}
        for s in body.stops
    ]
    save_transit(transit)
    return JSONResponse(public_view(read_transit()))


class CurrentStop(BaseModel):
    stop_id: str


@router.put("/soundtransit/current")
def set_current_stop(body: CurrentStop):
    transit = read_transit()
    sound = transit["soundtransit"]
    if body.stop_id not in {s["id"] for s in sound["stops"]}:
        raise HTTPException(404, "Stop is not in the saved list")
    sound["current_stop"] = body.stop_id
    save_transit(transit)
    return JSONResponse(public_view(read_transit()))


@router.post("/soundtransit/test")
def test_soundtransit():
    try:
        st.check_key(read_transit()["soundtransit"]["api_key"])
    except st.SoundTransitError as e:
        raise _http(e.status)
    return JSONResponse({"ok": True})


@router.get("/soundtransit/routes")
def soundtransit_routes():
    try:
        return JSONResponse(st.list_routes(read_transit()["soundtransit"]["api_key"]))
    except st.SoundTransitError as e:
        raise _http(e.status)


@router.get("/soundtransit/routes/{route_id}/stops")
def soundtransit_route_stops(route_id: str):
    if not st.ID_RE.match(route_id):
        raise HTTPException(422, "Invalid route id")
    try:
        key = read_transit()["soundtransit"]["api_key"]
        return JSONResponse(st.stops_for_route(key, route_id))
    except st.SoundTransitError as e:
        raise _http(e.status)


@router.get("/soundtransit/next")
def soundtransit_next():
    """Always 200. `status` is ok | no_key | no_stop | bad_key | unreachable."""
    sound = read_transit()["soundtransit"]
    stop = next((s for s in sound["stops"] if s["id"] == sound["current_stop"]), None)
    payload = {
        "status": "ok",
        "stop_id": stop["id"] if stop else "",
        "stop_name": stop["name"] if stop else "",
        "trains": [],
        "timestamp": datetime.now().isoformat(),
    }
    if not sound["api_key"]:
        payload["status"] = "no_key"
    elif not stop:
        payload["status"] = "no_stop"
    else:
        try:
            payload["trains"] = st.next_arrivals(sound["api_key"], stop["id"])
        except st.SoundTransitError as e:
            payload["status"] = e.status
    return JSONResponse(payload)


# ── Washington State Ferries ────────────────────────────────────────────────


class FerryItem(BaseModel):
    id: int
    name: str = ""


class FerryUpdate(BaseModel):
    # None leaves the saved code alone, "" clears it.
    access_code: Optional[str] = None
    view: Optional[str] = None
    boats: Optional[list[FerryItem]] = None
    terminals: Optional[list[FerryItem]] = None
    cycle: Optional[bool] = None
    cycle_time: Optional[str] = None


@router.put("/ferry/settings")
def update_ferry(body: FerryUpdate):
    transit = read_transit()
    ferry = transit["ferry"]
    if body.access_code is not None:
        code = body.access_code.strip()
        if code and not ferries.CODE_RE.match(code):
            raise HTTPException(
                422, "Access code should be letters, numbers and dashes"
            )
        if code != ferry["access_code"]:
            ferries.clear_cache()
        ferry["access_code"] = code
    if body.view is not None:
        if body.view not in ferries.VIEWS:
            raise HTTPException(422, f"view must be one of {', '.join(ferries.VIEWS)}")
        ferry["view"] = body.view
    for field in ("boats", "terminals"):
        items = getattr(body, field)
        if items is not None:
            if len(items) > ferries.MAX_ITEMS:
                raise HTTPException(422, f"At most {ferries.MAX_ITEMS} {field}")
            ferry[field] = [i.model_dump() for i in items]
            if field == "boats":
                ferry["boats_seeded"] = True  # the user chose; never refill
    if body.cycle is not None:
        ferry["cycle"] = body.cycle
    if body.cycle_time is not None:
        ferry["cycle_time"] = _positive_int_str(body.cycle_time, "cycle_time")
    save_transit(transit)
    logger.info("Ferry settings updated")  # never log the code
    return JSONResponse(public_view(_seed_boats(read_transit())))


def _seed_boats(transit: dict) -> dict:
    """Pick every boat the first time a working access code is saved.

    Runs once per device (boats_seeded). If WSF is down it tries again on the
    next call, and a user's own picks are never replaced.
    """
    ferry = transit["ferry"]
    if ferry["boats_seeded"] or not ferry["access_code"]:
        return transit
    if not ferry["boats"]:
        try:
            boats = ferries.vessels(ferry["access_code"])
        except ferries.FerryError:
            return transit
        ferry["boats"] = [{"id": b["id"], "name": b["name"]} for b in boats]
    ferry["boats_seeded"] = True
    save_transit(transit)
    logger.info(f"Ferry boats picked by default: {len(ferry['boats'])}")
    return read_transit()


class FerryCurrent(BaseModel):
    item: str


@router.put("/ferry/current")
def set_ferry_current(body: FerryCurrent):
    transit = read_transit()
    if body.item not in ferries.playlist(transit["ferry"]):
        raise HTTPException(404, "Item is not in the ferry rotation")
    transit["ferry"]["current"] = body.item
    save_transit(transit)
    return JSONResponse(public_view(read_transit()))


def _ferry_code() -> str:
    return read_transit()["ferry"]["access_code"]


@router.post("/ferry/test")
def test_ferry():
    try:
        ferries.check_key(_ferry_code())
    except ferries.FerryError as e:
        raise _http(e.status)
    return JSONResponse({"ok": True})


@router.get("/ferry/vessels")
def ferry_vessels():
    try:
        return JSONResponse(ferries.vessels(_ferry_code()))
    except ferries.FerryError as e:
        raise _http(e.status)


@router.get("/ferry/terminals")
def ferry_terminals():
    code = _ferry_code()
    try:
        terms = ferries.terminals(code)
        with_space = ferries.terminals_with_space(code)
    except ferries.FerryError as e:
        raise _http(e.status)
    for t in terms:
        t["has_space"] = t["id"] in with_space
    return JSONResponse(terms)


@router.get("/ferry/terminals/{terminal_id}/sailings")
def ferry_sailings(terminal_id: int):
    try:
        return JSONResponse(ferries.sailings(_ferry_code(), terminal_id))
    except ferries.FerryError as e:
        raise _http(e.status)


@router.get("/ferry/now")
def ferry_now():
    """What the display shows right now. Always 200.

    status is ok | no_key | no_item | bad_key | unreachable
    kind is boat | terminal
    """
    ferry = _seed_boats(read_transit())["ferry"]
    payload = {
        "status": "ok",
        "item": ferry["current"],
        "kind": "",
        "name": "",
        "boat": None,
        "sailings": [],
        "timestamp": datetime.now().isoformat(),
    }
    if not ferry["access_code"]:
        payload["status"] = "no_key"
        return JSONResponse(payload)
    if not ferry["current"]:
        payload["status"] = "no_item"
        return JSONResponse(payload)

    kind, _, raw_id = ferry["current"].partition(":")
    item_id = int(raw_id)
    saved = {
        "boat": {b["id"]: b["name"] for b in ferry["boats"]},
        "terminal": {t["id"]: t["name"] for t in ferry["terminals"]},
    }
    payload["kind"] = kind
    payload["name"] = saved.get(kind, {}).get(item_id, "")
    try:
        if kind == "boat":
            boat = next(
                (
                    v
                    for v in ferries.vessels(ferry["access_code"])
                    if v["id"] == item_id
                ),
                None,
            )
            payload["boat"] = boat
            if boat:
                payload["name"] = boat["name"]
        else:
            payload["sailings"] = ferries.sailings(
                ferry["access_code"], item_id, limit=2
            )
    except ferries.FerryError as e:
        payload["status"] = e.status
    return JSONResponse(payload)
