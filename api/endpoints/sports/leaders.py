"""Season league leaders (top players and teams) for NFL, MLB, NBA and NHL.

GET  /sports/leaders?sport=nfl    boards to show, honouring that league's settings
GET  /sports/leaders/options      every league's boards, for the Settings page
PUT  /sports/leaders/settings     {sport, enabled?, rows?, disabled?}
PUT  /sports/leaders/show         {sport, key}: show that board now (30 s)
PUT  /sports/leaders/lock         {sport, key, locked}: keep boards on the matrix
DELETE /sports/leaders/lock?sport=  unlock every board of a league

A locked board replaces games until it is unlocked. Several locked boards
cycle. Both answer with the sports settings, like the game locks do.

Settings live in settings.json under sports.leaders.<sport>. On by default.
"""

import logging
import re
import time

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from helpers import league_leaders as ll
from helpers.config import read_settings, write_settings

logger = logging.getLogger(__name__)
router = APIRouter()

_KEY_RE = re.compile(r"^[a-z0-9_-]{1,40}$")


def _check(sport: str, key: str) -> None:
    if sport not in ll.LEAGUES:
        raise HTTPException(422, f"sport must be one of {sorted(ll.LEAGUES)}")
    if not _KEY_RE.match(key) or key not in {b["key"] for b in ll.board_options(sport)}:
        raise HTTPException(404, "Unknown board")


async def _sports_settings():
    from .get_settings import get_sports_settings

    return await get_sports_settings()


class BoardBody(BaseModel):
    sport: str
    key: str


class BoardLockBody(BoardBody):
    locked: bool = True


@router.put("/leaders/show")
async def show_board(body: BoardBody):
    _check(body.sport, body.key)
    settings = read_settings()
    sports = settings.setdefault("sports", {})
    sports["force_leader"] = {"sport": body.sport, "key": body.key, "at": time.time()}
    write_settings(settings)
    return await _sports_settings()


@router.put("/leaders/lock")
async def lock_board(body: BoardLockBody):
    _check(body.sport, body.key)
    settings = read_settings()
    sports = settings.setdefault("sports", {})
    locks = [
        e
        for e in sports.get("locked_leaders") or []
        if isinstance(e, dict)
        and not (e.get("sport") == body.sport and e.get("key") == body.key)
    ]
    if body.locked:
        locks.append({"sport": body.sport, "key": body.key})
    sports["locked_leaders"] = locks
    write_settings(settings)
    return await _sports_settings()


@router.delete("/leaders/lock")
async def clear_board_locks(sport: str = Query(..., max_length=20)):
    settings = read_settings()
    sports = settings.setdefault("sports", {})
    sports["locked_leaders"] = [
        e
        for e in sports.get("locked_leaders") or []
        if isinstance(e, dict) and e.get("sport") != sport
    ]
    write_settings(settings)
    return await _sports_settings()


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
