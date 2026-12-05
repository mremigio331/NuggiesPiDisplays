from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .common import _client, game_details_or_404, sort_games

router = APIRouter()


@router.get("/pwhl/scoreboard")
async def pwhl_scoreboard():
    games = sort_games(_client.get_pwhl_scoreboard())
    return JSONResponse({"sport": "pwhl", "games": games})


@router.get("/pwhl/game/{event_id}")
async def pwhl_game_details(event_id: str):
    details = game_details_or_404(_client.get_pwhl_game_details, event_id)
    return JSONResponse(details)
