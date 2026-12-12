import logging
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from helpers import device_info

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/device-info")

Stat = Literal["temp", "cpu", "memory", "disk", "uptime"]


class DeviceInfoSettings(BaseModel):
    stats: list[Stat] | None = None
    temp_unit: Literal["fahrenheit", "celsius"] | None = None


@router.get("")
async def get_device_info():
    """Name, .local address, IP and live stats, plus the panel settings."""
    return JSONResponse(await device_info.current())


@router.get("/settings")
async def get_settings():
    return JSONResponse(device_info.read())


@router.put("/settings")
async def update_settings(body: DeviceInfoSettings):
    update = body.model_dump(exclude_none=True)
    if "stats" in update and len(set(update["stats"])) != device_info.PANEL_SLOTS:
        raise HTTPException(
            status_code=400,
            detail=f"pick {device_info.PANEL_SLOTS} different stats",
        )
    saved = device_info.write(update)
    logger.info(f"Device info settings updated: {saved}")
    return JSONResponse(saved)
