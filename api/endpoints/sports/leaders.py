"""Season league leaders (top players and teams) for NFL, MLB, NBA and NHL.

GET  /sports/leaders?sport=nfl    boards to show, honouring that league's settings
GET  /sports/leaders/options      every league's boards, for the Settings page
PUT  /sports/leaders/settings     {sport, enabled?, rows?, disabled?}

Settings live in settings.json under sports.leaders.<sport>. On by default.
"""

import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from helpers import league_leaders as ll
from helpers.config import read_settings, write_settings

logger = logging.getLogger(__name__)
router = APIRouter()


def _settings() -> dict:
    return ll.normalize(read_settings().get("sports", {}).get("leaders"))


@router.get("/leaders")
async def get_leaders(sport: str = Query(..., max_length=20)):
    """Always 200. Leagues without leaders answer with no boards."""
    return JSONResponse(await run_in_threadpool(ll.leaders, sport, _settings()))


@router.get("/leaders/options")
async def leader_options():
    settings = _settings()
    return JSONResponse(
        {
            sport: {
                "label": cfg["label"],
                "boards": ll.board_options(sport),
                "settings": settings[sport],
            }
            for sport, cfg in ll.LEAGUES.items()
        }
    )


class LeaderSettingsBody(BaseModel):
    sport: str
    enabled: bool | None = None
    rows: int | None = None
    disabled: list[str] | None = None


@router.put("/leaders/settings")
async def update_leader_settings(body: LeaderSettingsBody):
    if body.sport not in ll.LEAGUES:
        raise HTTPException(422, f"sport must be one of {sorted(ll.LEAGUES)}")
    if body.rows is not None and body.rows not in (3, 4):
        raise HTTPException(422, "rows must be 3 or 4")
    settings = read_settings()
    sports = settings.setdefault("sports", {})
    leaders = ll.normalize(sports.get("leaders"))
    cur = leaders[body.sport]
    if body.enabled is not None:
        cur["enabled"] = body.enabled
    if body.rows is not None:
        cur["rows"] = body.rows
    if body.disabled is not None:
        cur["disabled"] = body.disabled
    sports["leaders"] = ll.normalize(leaders)
    write_settings(settings)
    logger.info(
        f"League leader settings for {body.sport}: {sports['leaders'][body.sport]}"
    )
    return JSONResponse(sports["leaders"][body.sport])
