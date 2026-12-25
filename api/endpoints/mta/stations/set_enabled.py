import logging
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from ._stations_store import load, save

logger = logging.getLogger(__name__)
router = APIRouter()


class EnabledBody(BaseModel):
    enabled: bool


@router.put("/{station_id}/enabled")
async def set_station_enabled(station_id: str, body: EnabledBody):
    stations = load()
    if station_id not in stations:
        raise HTTPException(status_code=404, detail=f"Station not found: {station_id}")
    stations[station_id]["enabled"] = body.enabled
    save(stations)
    logger.info(f"Station {station_id} enabled={body.enabled}")
    return JSONResponse({"station": station_id, "enabled": body.enabled})


class BulkEnabledBody(BaseModel):
    enabled: bool
    # Omit for every station; send the filtered list to change only those.
    station_ids: list[str] | None = None


@router.put("/enabled")
async def set_stations_enabled(body: BulkEnabledBody):
    """Select all / Deselect all: turn many stations on or off at once."""
    stations = load()
    ids = stations.keys() if body.station_ids is None else body.station_ids
    changed = 0
    for sid in ids:
        if sid in stations:
            stations[sid]["enabled"] = body.enabled
            changed += 1
    save(stations)
    logger.info(f"{changed} stations enabled={body.enabled}")
    return JSONResponse({"changed": changed, "enabled": body.enabled})
