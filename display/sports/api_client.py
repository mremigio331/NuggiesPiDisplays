import logging
import requests
from config import API_BASE as _BASE

logger = logging.getLogger(__name__)


def _get(path: str, timeout: int = 10) -> dict | None:
    try:
        resp = requests.get(f"{_BASE}{path}", timeout=timeout)
        resp.raise_for_status()
        logger.debug(f"GET {path} ok req_id={resp.headers.get('X-Request-ID', '-')}")
        return resp.json()
    except requests.RequestException as e:
        logger.error(f"GET {path} failed: {e}")
        return None


def get_nba_scoreboard() -> dict | None:
    return _get("/sports/nba/scoreboard")


def get_nba_game_details(event_id: str) -> dict | None:
    return _get(f"/sports/nba/game/{event_id}")


def get_wnba_scoreboard() -> dict | None:
    return _get("/sports/wnba/scoreboard")


def get_wnba_game_details(event_id: str) -> dict | None:
    return _get(f"/sports/wnba/game/{event_id}")


def get_mlb_scoreboard() -> dict | None:
    return _get("/sports/mlb/scoreboard")


def get_mlb_game_details(event_id: str) -> dict | None:
    return _get(f"/sports/mlb/game/{event_id}")


def get_nhl_scoreboard() -> dict | None:
    return _get("/sports/nhl/scoreboard")


def get_nhl_game_details(event_id: str) -> dict | None:
    return _get(f"/sports/nhl/game/{event_id}")


def get_pwhl_scoreboard() -> dict | None:
    return _get("/sports/pwhl/scoreboard")


def get_pwhl_game_details(event_id: str) -> dict | None:
    return _get(f"/sports/pwhl/game/{event_id}")


def get_football_scoreboard(sport: str = "nfl") -> dict | None:
    """Scoreboard for any football sport key (nfl, ncaaf, …)."""
    return _get(f"/sports/{sport}/scoreboard")


def get_football_game_details(event_id: str, sport: str = "nfl") -> dict | None:
    """Game details for any football sport key (nfl, ncaaf, …)."""
    return _get(f"/sports/{sport}/game/{event_id}")


def get_soccer_scoreboard(sport: str = "nwsl") -> dict | None:
    """Scoreboard for any soccer sport key (nwsl, …)."""
    return _get(f"/sports/{sport}/scoreboard")


def get_soccer_game_details(event_id: str, sport: str = "nwsl") -> dict | None:
    """Game details for any soccer sport key (nwsl, …)."""
    return _get(f"/sports/{sport}/game/{event_id}")


def get_favorites_scoreboard() -> dict | None:
    """Aggregated scoreboard of games involving favourited teams.

    Spans every league the user has favourites in; each game carries a `sport`
    key naming its league so the display can route rendering per game.
    """
    return _get("/sports/favorites/scoreboard")


def get_settings() -> dict | None:
    return _get("/sports/settings", timeout=5)


def get_log_level() -> str:
    result = _get("/system/log-level", timeout=3)
    return (result or {}).get("log_level", "INFO")


def get_upcoming_extras(
    sport: str, event_id: str, home_id: str = "", away_id: str = ""
) -> dict | None:
    return _get(
        f"/sports/upcoming/{sport}/{event_id}?home_id={home_id}&away_id={away_id}"
    )


def get_leaders(sport: str) -> dict | None:
    """Season leader boards for a league (empty when switched off)."""
    return _get(f"/sports/leaders?sport={sport}", timeout=30)
