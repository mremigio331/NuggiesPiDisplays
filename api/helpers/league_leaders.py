"""Season league leaders for the sports display: top players and top teams.

Two public ESPN feeds, no key, for NFL, MLB, NBA, WNBA and NHL:
    players  site.api.espn.com/apis/site/v3/sports/<path>/leaders
    teams    site.web.api.espn.com/apis/common/v3/sports/<path>/statistics/byteam

ESPN has no PWHL stats, so PWHL comes from HockeyTech, the league's own stats
service (the feed thepwhl.com uses), with the public client key that site
ships with.

ESPN ranks the player lists itself (qualified players only for ratio stats
like AVG or ERA). Team lists come as every team's season numbers, so they are
sorted here.

Each board is one stat. Its key is stable, so a board switched off in Settings
stays off when this list changes.
"""

import json
import logging
import threading
import time

import requests

logger = logging.getLogger(__name__)

TIMEOUT_S = 15
CACHE_S = 600  # season stats move slowly
MAX_ROWS = 4

_PLAYERS_URL = "https://site.api.espn.com/apis/site/v3/sports/{path}/leaders"
_TEAMS_URL = (
    "https://site.web.api.espn.com/apis/common/v3/sports/{path}/statistics/byteam"
)

# fmt: "int", "1" (one decimal), "avg" (.312), "2" (two decimals), "pct" (45.2%),
# "pm" (+12), "sv" (.915)
#
# Player board: ("p", key, title, espn leader category, fmt)
# Team board:   ("t", key, title, [(espn category, stat), ...] summed,
#                fmt, lowest_first)
LEAGUES = {
    "nfl": {
        "label": "NFL",
        "path": "football/nfl",
        "boards": [
            (
                "t",
                "team_td",
                "TEAM TD",
                [("passing", "passingTouchdowns"), ("rushing", "rushingTouchdowns")],
                "int",
                False,
            ),
            (
                "t",
                "team_ppg",
                "TEAM PPG",
                [("passing", "totalPointsPerGame")],
                "1",
                False,
            ),
            ("t", "team_yds", "TEAM YDS", [("passing", "totalYards")], "int", False),
            (
                "t",
                "takeaways",
                "TAKEAWAYS",
                [("miscellaneous", "totalTakeaways")],
                "int",
                False,
            ),
            ("p", "pass_td", "PASS TD", "passingTouchdowns", "int"),
            ("p", "pass_yds", "PASS YDS", "passingYards", "int"),
            ("p", "rush_yds", "RUSH YDS", "rushingYards", "int"),
            ("p", "rec_yds", "REC YDS", "receivingYards", "int"),
            ("p", "sacks", "SACKS", "sacks", "1"),
            ("p", "int", "INT", "interceptions", "int"),
        ],
    },
    "mlb": {
        "label": "MLB",
        "path": "baseball/mlb",
        "boards": [
            ("t", "team_hr", "TEAM HR", [("batting", "homeRuns")], "int", False),
            ("t", "team_runs", "TEAM RUNS", [("batting", "runs")], "int", False),
            ("t", "team_era", "TEAM ERA", [("pitching", "ERA")], "2", True),
            ("t", "team_avg", "TEAM AVG", [("batting", "avg")], "avg", False),
            ("p", "hr", "HR", "homeRuns", "int"),
            ("p", "avg", "AVG", "avg", "avg"),
            ("p", "rbi", "RBI", "RBIs", "int"),
            ("p", "sb", "SB", "stolenBases", "int"),
            ("p", "wins", "WINS", "wins", "int"),
            ("p", "k", "K", "strikeouts", "int"),
            ("p", "era", "ERA", "ERA", "2"),
            ("p", "saves", "SAVES", "saves", "int"),
        ],
    },
    "nba": {
        "label": "NBA",
        "path": "basketball/nba",
        "boards": [
            ("t", "team_ppg", "TEAM PPG", [("offensive", "avgPoints")], "1", False),
            (
                "t",
                "team_3p",
                "TEAM 3P%",
                [("offensive", "threePointFieldGoalPct")],
                "pct",
                False,
            ),
            ("t", "team_reb", "TEAM REB", [("general", "avgRebounds")], "1", False),
            ("p", "ppg", "PPG", "pointsPerGame", "1"),
            ("p", "rpg", "RPG", "reboundsPerGame", "1"),
            ("p", "apg", "APG", "assistsPerGame", "1"),
            ("p", "spg", "SPG", "stealsPerGame", "1"),
            ("p", "bpg", "BPG", "blocksPerGame", "1"),
            ("p", "3pm", "3PM", "3PointsMadePerGame", "1"),
        ],
    },
    "wnba": {
        "label": "WNBA",
        "path": "basketball/wnba",
        "boards": [
            ("t", "team_ppg", "TEAM PPG", [("offensive", "avgPoints")], "1", False),
            (
                "t",
                "team_3p",
                "TEAM 3P%",
                [("offensive", "threePointFieldGoalPct")],
                "pct",
                False,
            ),
            ("t", "team_reb", "TEAM REB", [("general", "avgRebounds")], "1", False),
            ("p", "ppg", "PPG", "pointsPerGame", "1"),
            ("p", "rpg", "RPG", "reboundsPerGame", "1"),
            ("p", "apg", "APG", "assistsPerGame", "1"),
            ("p", "spg", "SPG", "stealsPerGame", "1"),
            ("p", "bpg", "BPG", "blocksPerGame", "1"),
            ("p", "3pm", "3PM", "3PointsMadePerGame", "1"),
        ],
    },
    "nhl": {
        "label": "NHL",
        "path": "hockey/nhl",
        "boards": [
            ("t", "team_goals", "TEAM GOALS", [("offensive", "goals")], "int", False),
            ("t", "team_pp", "TEAM PP%", [("offensive", "powerPlayPct")], "pct", False),
            ("t", "team_ga", "TEAM GA", [("defensive", "avgGoalsAgainst")], "2", True),
            ("p", "pts", "PTS", "points", "int"),
            ("p", "goals", "GOALS", "goals", "int"),
            ("p", "ast", "AST", "assists", "int"),
            ("p", "pm", "+/-", "plusMinus", "pm"),
            ("p", "sv", "SV%", "savePct", "sv"),
            ("p", "g_wins", "G WINS", "wins", "int"),
        ],
    },
    # HockeyTech boards: ("h", key, title, view, position, sort field, fmt,
    # lowest_first, qualified only)
    "pwhl": {
        "label": "PWHL",
        "source": "hockeytech",
        "boards": [
            ("h", "team_pts", "TEAM PTS", "teams", "", "points", "int", False, False),
            (
                "h",
                "team_goals",
                "TEAM GOALS",
                "teams",
                "",
                "goals_for",
                "int",
                False,
                False,
            ),
            (
                "h",
                "team_ga",
                "TEAM GA",
                "teams",
                "",
                "goals_against",
                "int",
                True,
                False,
            ),
            ("h", "pts", "PTS", "players", "skaters", "points", "int", False, False),
            ("h", "goals", "GOALS", "players", "skaters", "goals", "int", False, False),
            ("h", "ast", "AST", "players", "skaters", "assists", "int", False, False),
            ("h", "pm", "+/-", "players", "skaters", "plus_minus", "pm", False, False),
            (
                "h",
                "sv",
                "SV%",
                "players",
                "goalies",
                "save_percentage",
                "sv",
                False,
                True,
            ),
            (
                "h",
                "g_wins",
                "G WINS",
                "players",
                "goalies",
                "wins",
                "int",
                False,
                False,
            ),
        ],
    },
}


def _kind(board: tuple) -> str:
    if board[0] == "h":
        return "team" if board[3] == "teams" else "player"
    return "team" if board[0] == "t" else "player"


def board_options(sport: str) -> list:
    """[{key, title, kind}] for the Settings page."""
    league = LEAGUES.get(sport)
    if not league:
        return []
    return [{"key": b[1], "title": b[2], "kind": _kind(b)} for b in league["boards"]]


# ── Settings ────────────────────────────────────────────────────────────────

DEFAULT_SETTINGS = {"enabled": True, "rows": MAX_ROWS, "disabled": []}


def normalize(raw) -> dict:
    """Leader settings per league: {sport: {enabled, rows, disabled}}."""
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for sport in LEAGUES:
        cur = raw.get(sport) if isinstance(raw.get(sport), dict) else {}
        keys = {b[1] for b in LEAGUES[sport]["boards"]}
        try:
            rows = int(cur.get("rows", MAX_ROWS))
        except (TypeError, ValueError):
            rows = MAX_ROWS
        out[sport] = {
            "enabled": bool(cur.get("enabled", True)),
            "rows": rows if rows in (3, 4) else MAX_ROWS,
            "disabled": [k for k in cur.get("disabled") or [] if k in keys],
        }
    return out


# ── Fetch ───────────────────────────────────────────────────────────────────

_cache: dict = {}
_lock = threading.Lock()


def _get(url: str) -> dict:
    with _lock:
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < CACHE_S:
            return hit[1]
    resp = requests.get(url, timeout=TIMEOUT_S)
    resp.raise_for_status()
    data = resp.json()
    with _lock:
        _cache[url] = (time.time(), data)
    return data


def _fmt(value, fmt: str) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "-"
    if fmt == "int":
        return str(int(round(v)))
    if fmt == "1":
        return f"{v:.1f}"
    if fmt == "2":
        return f"{v:.2f}"
    if fmt in ("avg", "sv"):
        if v > 1:  # some feeds give 91.5 for .915
            v /= 100
        return f"{v:.3f}".lstrip("0")
    if fmt == "pct":
        return f"{v:.1f}%"
    if fmt == "pm":
        return f"{int(round(v)):+d}"
    return str(value)


def _season_tag(data: dict) -> str:
    """'26 when the season shown is over, so last year's numbers are clear."""
    current = (data.get("currentSeason") or {}).get("type") or {}
    if current.get("type") == 4:  # off season
        year = (data.get("requestedSeason") or {}).get("year")
        if year:
            return f" '{int(year) % 100:02d}"
    return ""


def _player_board(data: dict, category: str, fmt: str, rows: int) -> list:
    cats = (data.get("leaders") or {}).get("categories") or []
    cat = next((c for c in cats if c.get("name") == category), None)
    out = []
    for i, ld in enumerate((cat or {}).get("leaders") or []):
        if len(out) >= rows:
            break
        athlete = ld.get("athlete") or {}
        team = ld.get("team") or athlete.get("team") or {}
        out.append(
            {
                "rank": i + 1,
                "name": (
                    athlete.get("lastName") or athlete.get("shortName") or ""
                ).upper(),
                "team": (team.get("abbreviation") or "").upper(),
                "value": _fmt(ld.get("value"), fmt),
            }
        )
    return out


def _team_values(data: dict, stats: list) -> list:
    """[(abbr, summed value)] for every team."""
    names = {}
    for c in data.get("categories") or []:
        if c.get("names") and c.get("name") not in names:
            names[c["name"]] = c["names"]
    out = []
    for t in data.get("teams") or []:
        abbr = ((t.get("team") or {}).get("abbreviation") or "").upper()
        seen, total, ok = set(), 0.0, True
        cats = {}
        for c in t.get("categories") or []:
            if c.get("name") not in seen:  # first copy is the team's own
                seen.add(c.get("name"))
                cats[c.get("name")] = c.get("values") or []
        for cat, stat in stats:
            try:
                total += float(cats[cat][names[cat].index(stat)])
            except (KeyError, ValueError, IndexError, TypeError):
                ok = False
        if ok and abbr:
            out.append((abbr, total))
    return out


# ── PWHL (HockeyTech) ───────────────────────────────────────────────────────

_HT_URL = "https://lscluster.hockeytech.com/feed/index.php"
_HT_KEY = {"key": "694cfeed58c932ee", "client_code": "pwhl", "fmt": "json"}


def _ht_get(params: dict):
    """HockeyTech answers JSON, sometimes wrapped in ( )."""
    query = {**params, **_HT_KEY}
    url = _HT_URL + "?" + "&".join(f"{k}={v}" for k, v in sorted(query.items()))
    with _lock:
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < CACHE_S:
            return hit[1]
    resp = requests.get(_HT_URL, params=query, timeout=TIMEOUT_S)
    resp.raise_for_status()
    text = resp.text.strip()
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1]
    data = json.loads(text)
    with _lock:
        _cache[url] = (time.time(), data)
    return data


def _ht_rows(data) -> list:
    try:
        return [d["row"] for d in data[0]["sections"][0]["data"]]
    except (KeyError, IndexError, TypeError):
        return []


def _ht_board_data(season, view, position, field, qualified):
    if view == "teams":
        return _ht_get(
            {
                "feed": "statviewfeed",
                "view": "teams",
                "groupTeamsBy": "league",
                "context": "overall",
                "season": season,
                "special": "false",
            }
        )
    return _ht_get(
        {
            "feed": "statviewfeed",
            "view": "players",
            "season": season,
            "team": "all",
            "position": position,
            "rookies": 0,
            "statsType": "standard",
            "league_id": 1,
            "limit": 20,
            "sort": field,
            "qualified": "qualified" if qualified else "all",
        }
    )


def _hockeytech_boards(league: dict, off: set, rows: int) -> list:
    seasons = _ht_get({"feed": "modulekit", "view": "seasons"})
    season = ((seasons.get("SiteKit") or {}).get("Parameters") or {}).get("season_id")
    if not season:
        return []
    boards = []
    for b in league["boards"]:
        _, key, title, view, position, field, fmt, low_first, qualified = b
        if key in off:
            continue
        try:
            data = _ht_board_data(season, view, position, field, qualified)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"PWHL {key} fetch failed: {type(e).__name__}")
            continue

        def num(r, field=field):
            try:
                return float(r.get(field))
            except (TypeError, ValueError):
                return None

        found = [r for r in _ht_rows(data) if num(r) is not None]
        found.sort(key=num, reverse=not low_first)
        items = []
        for i, r in enumerate(found[:rows]):
            if view == "teams":
                name, team = (r.get("team_code") or "").upper(), ""
            else:
                name = (r.get("name") or "").split(" ")[-1].upper()
                team = (r.get("team_code") or "").upper()
            items.append(
                {"rank": i + 1, "name": name, "team": team, "value": _fmt(num(r), fmt)}
            )
        if items:
            boards.append(
                {
                    "key": key,
                    "title": f"{league['label']} {title}",
                    "kind": "team" if view == "teams" else "player",
                    "rows": items,
                }
            )
    return boards


def leaders(sport: str, settings: dict) -> dict:
    """Boards to show for a league, honouring its settings. Never raises."""
    league = LEAGUES.get(sport)
    cfg = normalize(settings).get(sport) if league else None
    out = {"sport": sport, "enabled": bool(cfg and cfg["enabled"]), "boards": []}
    if not league or not cfg["enabled"]:
        return out
    off = set(cfg["disabled"])
    rows = cfg["rows"]
    if league.get("source") == "hockeytech":
        try:
            out["boards"] = _hockeytech_boards(league, off, rows)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"PWHL leaders fetch failed: {type(e).__name__}")
        return out
    path = league["path"]
    feeds = {}
    for kind, url in (("p", _PLAYERS_URL), ("t", _TEAMS_URL)):
        try:
            feeds[kind] = _get(url.format(path=path))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{sport} {kind} leaders fetch failed: {type(e).__name__}")
    for b in league["boards"]:
        kind, key, title = b[0], b[1], b[2]
        data = feeds.get(kind)
        if key in off or not data:
            continue
        if kind == "p":
            items = _player_board(data, b[3], b[4], rows)
        else:
            vals = sorted(
                _team_values(data, b[3]), key=lambda v: v[1], reverse=not b[5]
            )
            items = [
                {"rank": i + 1, "name": abbr, "team": "", "value": _fmt(v, b[4])}
                for i, (abbr, v) in enumerate(vals[:rows])
            ]
        if items:
            out["boards"].append(
                {
                    "key": key,
                    "title": f"{league['label']} {title}{_season_tag(data)}",
                    "kind": "team" if kind == "t" else "player",
                    "rows": items,
                }
            )
    return out
