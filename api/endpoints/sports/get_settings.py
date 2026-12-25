from fastapi import APIRouter
from fastapi.responses import JSONResponse
from helpers.config import read_settings

from helpers import league_leaders

from . import _favorites, _locks

router = APIRouter()


@router.get("/settings")
async def get_sports_settings():
    """Sports settings, normalised for the client.

    Expired game locks are filtered out and favourite teams are returned as
    {sport: [team_id, …]} whatever shape is on disk. Filtering here rather than
    writing back keeps this a pure read — the display polls it every second.
    Both are persisted in normal form on the next settings write.
    """
    all_settings = read_settings()
    sports = dict(all_settings.get("sports", {}))
    sports["locked_games"] = _locks.read(sports)
    sports["favorite_teams"] = _favorites.read_all(sports)
    if sports.get("game_seconds") not in (30, 60):
        sports["game_seconds"] = 60
    sports.pop("locked_event_id", None)  # superseded by locked_games
    sports["leaders"] = league_leaders.normalize(sports.get("leaders"))
    sports["locked_leaders"] = [
        e for e in sports.get("locked_leaders") or [] if isinstance(e, dict)
    ]
    # Surface the global display overlay (factory-reset messaging) so the sports
    # display — which polls only this endpoint — can render it over its content.
    sports["overlay"] = all_settings.get("overlay")
    return JSONResponse(sports)
