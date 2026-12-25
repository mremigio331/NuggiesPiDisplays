import os, sys

try:
    os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(90))
except Exception:
    pass  # not root or unsupported
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import json
import logging
import time

import api_client
import renderer
import overlay as overlay_mod
from matrix import build_matrix

_DEBUG_DIR = Path("/var/log/nuggies")
_DEBUG_FILE = _DEBUG_DIR / "mlb_debug.json"
_STATE_FILE = _DEBUG_DIR / "sports_now.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

SCOREBOARD_REFRESH = 60  # re-fetch scoreboard when no live game
LIVE_REFRESH = 5  # re-fetch scoreboard when a game is live
UPCOMING_TTL = 300  # re-fetch records/leaders for upcoming games
DETAILS_TTL = 15  # re-fetch game details (players/fouls)
# Focus mode shows every stat screen of a game once, in this many seconds in
# all (Sports Settings: 60 by default, or 30).
GAME_SECONDS_DEFAULT = 60
GAME_SECONDS_CHOICES = (30, 60)
OVERVIEW_CYCLE = 20  # seconds per game pair (overview mode)
PEEK_SECONDS = 30  # "show now" on a game the locks exclude
LEADERS_REFRESH = 300  # re-fetch league leader boards
LEADER_SECONDS = 8  # one leader board between games
LEADER_SHOW_SECONDS = 30  # "Show" on a leader board from the website

_NBA_PANEL_VIEWS = ["pts", "ast", "reb", "fouls"]
_MLB_POST_VIEWS = ["hits", "rbi"]
_NHL_PANEL_VIEWS = ["stats", "goals", "assists", "hits", "scoring", "penalties"]
_SOCCER_PANEL_VIEWS = ["stats", "goals"]
_FOOTBALL_PANEL_VIEWS = ["stats", "scoring", "pass", "rush", "recv"]


def _football_config(label: str, sport: str) -> dict:
    """Build a sport config for any football league (NFL, NCAAF, …).

    Every football league shares the same fetchers and renderers — only the
    sport key (which maps to an API route and an ESPN league slug server-side)
    changes. Adding NCAA football is one more _SPORT_CONFIG entry built here.
    """
    return {
        "label": label,
        "fetch_scoreboard": lambda: api_client.get_football_scoreboard(sport),
        "fetch_details": lambda eid: api_client.get_football_game_details(eid, sport),
        "panel_views": _FOOTBALL_PANEL_VIEWS,
        "live_details": True,
        "render_focus": renderer.render_football_game,
        "render_overview": renderer.render_football_overview,
    }


def _soccer_config(label: str, sport: str) -> dict:
    """Build a sport config for any soccer league (NWSL, …).

    Every soccer league shares the same fetchers and renderers — only the sport
    key (which maps to an API route and an ESPN league slug server-side)
    changes. Adding a league is one more _SPORT_CONFIG entry built here plus a
    matching entry in api/endpoints/sports/soccer.py SOCCER_SPORTS.
    """
    return {
        "label": label,
        "fetch_scoreboard": lambda: api_client.get_soccer_scoreboard(sport),
        "fetch_details": lambda eid: api_client.get_soccer_game_details(eid, sport),
        "panel_views": _SOCCER_PANEL_VIEWS,
        "live_details": True,
        "render_focus": renderer.render_soccer_game,
        "render_overview": renderer.render_soccer_overview,
    }


# Adding a new sport: add one entry here + ESPN client methods + API endpoints.
# Keyed alphabetically, matching the league order in the web UI.
_SPORT_CONFIG: dict[str, dict] = {
    "mlb": {
        "label": "MLB",
        "fetch_scoreboard": api_client.get_mlb_scoreboard,
        "fetch_details": api_client.get_mlb_game_details,
        "panel_views": _MLB_POST_VIEWS,
        "live_details": True,  # fetch details for live games to get last_pitch from plays
        "render_focus": renderer.render_baseball_game,
        "render_overview": renderer.render_baseball_overview,
    },
    "nba": {
        "label": "NBA",
        "fetch_scoreboard": api_client.get_nba_scoreboard,
        "fetch_details": api_client.get_nba_game_details,
        "panel_views": _NBA_PANEL_VIEWS,
        "live_details": True,  # fetch detail endpoint for live games (stat leaders)
        "render_focus": renderer.render_game,
        "render_overview": renderer.render_game_overview,
    },
    # WNBA is basketball and shares NBA's payload shape, panel views, and
    # renderers — only the fetchers (API routes / ESPN slug) differ.
    "wnba": {
        "label": "WNBA",
        "fetch_scoreboard": api_client.get_wnba_scoreboard,
        "fetch_details": api_client.get_wnba_game_details,
        "panel_views": _NBA_PANEL_VIEWS,
        "live_details": True,  # fetch detail endpoint for live games (stat leaders)
        "render_focus": renderer.render_game,
        "render_overview": renderer.render_game_overview,
    },
    "nfl": _football_config("NFL", "nfl"),
    "ncaaf": _football_config("NCAAF", "ncaaf"),
    "nhl": {
        "label": "NHL",
        "fetch_scoreboard": api_client.get_nhl_scoreboard,
        "fetch_details": api_client.get_nhl_game_details,
        "panel_views": _NHL_PANEL_VIEWS,
        "live_details": True,
        "render_focus": renderer.render_hockey_game,
        "render_overview": renderer.render_hockey_overview,
    },
    # PWHL is hockey and shares NHL's payload shape, panel views and renderers.
    "pwhl": {
        "label": "PWHL",
        "fetch_scoreboard": api_client.get_pwhl_scoreboard,
        "fetch_details": api_client.get_pwhl_game_details,
        "panel_views": _NHL_PANEL_VIEWS,
        "live_details": True,
        "render_focus": renderer.render_hockey_game,
        "render_overview": renderer.render_hockey_overview,
    },
    "nwsl": _soccer_config("NWSL", "nwsl"),
    "epl": _soccer_config("EPL", "epl"),
    "laliga": _soccer_config("La Liga", "laliga"),
    "bundesliga": _soccer_config("Bundesliga", "bundesliga"),
    # More soccer leagues: add "<key>": _soccer_config("<Label>", "<key>") here
    # plus a matching entry in api/endpoints/sports/soccer.py SOCCER_SPORTS.
}

# The "favorites" feed is not a league: it merges games from every league the
# user has favourites in. Its scoreboard fetch is the aggregated endpoint, and
# each game carries its own `sport` tag, so rendering/detail/panel-view are
# resolved per game via _cfg_for_game() rather than from this entry. The
# fetch_details/render_* here are only safety fallbacks for an untagged game.
_FAVORITES_CONFIG: dict = {
    "label": "Favorites",
    "fetch_scoreboard": lambda: api_client.get_favorites_scoreboard(),
    "fetch_details": lambda eid: None,
    "panel_views": _NBA_PANEL_VIEWS,
    "live_details": True,
    "render_focus": renderer.render_game,
    "render_overview": renderer.render_game_overview,
    "aggregated": True,  # games span leagues; route per game by its sport tag
}


def _cfg_for(sport: str) -> dict:
    """Config for a sport key, including the aggregated favourites feed."""
    if sport == "favorites":
        return _FAVORITES_CONFIG
    return _SPORT_CONFIG.get(sport, _SPORT_CONFIG["nba"])


def _cfg_for_game(game: dict, fallback: dict) -> dict:
    """Config for a single game.

    In the favourites feed each game carries a `sport` tag naming its league, so
    the matrix renders it with that league's renderer and fetches its details
    from that league's endpoint — this is what makes favourites self aware. For
    a normal single-league feed games have no tag and `fallback` (the loop's
    sport config) is used unchanged.
    """
    game_sport = game.get("sport")
    if game_sport and game_sport in _SPORT_CONFIG:
        return _SPORT_CONFIG[game_sport]
    return fallback


def _write_state(
    sport: str,
    display_mode: str,
    event_ids: list[str],
    locked_event_ids: list[str] | None = None,
) -> None:
    """Publish what the matrix is showing for GET /sports/now."""
    try:
        _DEBUG_DIR.mkdir(exist_ok=True)
        _STATE_FILE.write_text(
            json.dumps(
                {
                    "sport": sport,
                    "display_mode": display_mode,
                    "active_event_ids": [e for e in event_ids if e],
                    "locked_event_ids": locked_event_ids or [],
                }
            )
        )
    except Exception:
        pass


def _apply_log_level() -> None:
    level = api_client.get_log_level()
    logging.getLogger().setLevel(getattr(logging, level, logging.INFO))


def _has_live_game(games: list[dict]) -> bool:
    return any(g.get("state") == "in" for g in games)


def _overview_pairs(
    games: list[dict], aggregated: bool
) -> list[tuple[dict, dict | None]]:
    """Group a slate into the (game_a, game_b) pairs overview shows at once.

    Normal league: consecutive games two at a time — [(g0,g1), (g2,g3), …],
    a trailing odd game paired with None.

    Favourites feed (``aggregated``): one pair per favourited team, keyed by
    each game's ``favorite_id`` so a team's last + live/next games stay side by
    side. Insertion order is preserved (the API already emits a team's games
    adjacently), and a team contributing a single game is paired with None so
    it still renders in its own panel rather than next to another team's game.
    """
    if not games:
        return []
    if not aggregated:
        pairs: list[tuple[dict, dict | None]] = []
        for i in range(0, len(games), 2):
            a = games[i]
            b = games[i + 1] if i + 1 < len(games) else None
            pairs.append((a, b))
        return pairs

    # Favourites: bucket by favorite_id, preserving first-seen order.
    grouped: dict[str, list[dict]] = {}
    order: list[str] = []
    for g in games:
        key = str(g.get("favorite_id") or g.get("event_id") or "")
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(g)

    pairs = []
    for key in order:
        team_games = grouped[key]
        a = team_games[0]
        b = team_games[1] if len(team_games) > 1 else None
        pairs.append((a, b))
    return pairs


def _find_event(games: list[dict], event_id: str | None) -> int | None:
    """Index of event_id in games, or None when blank or not on today's slate."""
    if not event_id:
        return None
    for i, game in enumerate(games):
        if game.get("event_id") == event_id:
            return i
    return None


def _locked_ids(settings: dict, sport: str) -> list[str]:
    """Event ids locked for this sport.

    The API prunes expired locks before we see them, so anything here is live.
    Entries carry their own sport so locks in other leagues are ignored rather
    than blanking the display.
    """
    ids: list[str] = []
    for entry in settings.get("locked_games") or []:
        if not isinstance(entry, dict):
            continue
        event_id = str(entry.get("event_id") or "")
        entry_sport = str(entry.get("sport") or "") or sport
        if event_id and entry_sport == sport:
            ids.append(event_id)
    return ids


def run() -> None:
    matrix = build_matrix()
    canvas = matrix.CreateFrameCanvas()
    logger.info("Sports display starting")
    _apply_log_level()

    games: list[dict] = []
    details_cache: dict[str, tuple[float, dict | None]] = {}
    _debug_dumped: set[str] = set()  # event_ids already written to debug file

    last_scoreboard_fetch = 0.0
    last_panel_flip = 0.0
    last_game_flip = 0.0
    game_idx = 0
    panel_idx = 0
    panel_flip_count = 0
    active_sport: str = ""  # tracks last seen sport to detect changes
    last_forced: str = ""  # force_event_id already honoured (one-shot jump)
    peek_event_id: str = ""  # game being shown outside the locked rotation
    peek_until = 0.0
    # League leaders: one board slots in after each game (or pair), and they
    # cycle on their own when there are no games.
    leader_boards: list[dict] = []
    last_leaders_fetch = 0.0
    leader_idx = -1
    leader_until = 0.0
    leader_shown_at = None  # force_leader already honoured (one-shot)
    leader_show_until = 0.0  # a "Show"n board beats locks until then

    while True:
        now = time.time()
        settings = api_client.get_settings() or {}

        # Full-screen overlay (e.g. factory-reset countdown / "Factory Reset")
        # takes over the whole matrix and short-circuits normal rendering.
        if overlay_mod.active(canvas):
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(0.25)
            continue

        sport = settings.get("sport", "nba")
        cfg = _cfg_for(sport)

        # Reset on sport change so we fetch the new league immediately
        if sport != active_sport:
            logger.info(f"Sport changed: {active_sport!r} → {sport!r}")
            active_sport = sport
            games = []
            last_scoreboard_fetch = 0.0
            game_idx = 0
            panel_idx = 0
            panel_flip_count = 0
            last_forced = ""
            peek_event_id = ""
            peek_until = 0.0
            details_cache.clear()
            leader_boards = []
            last_leaders_fetch = 0.0
            leader_idx = -1
            leader_until = 0.0

        fetch_scoreboard = cfg["fetch_scoreboard"]
        fetch_details = cfg["fetch_details"]

        # Refresh scoreboard
        refresh_interval = LIVE_REFRESH if _has_live_game(games) else SCOREBOARD_REFRESH
        if (now - last_scoreboard_fetch) >= refresh_interval:
            logger.info(f"Fetching {cfg['label']} scoreboard…")
            fresh = fetch_scoreboard()
            if fresh is not None:
                games = fresh.get("games", [])
                last_scoreboard_fetch = now
                logger.info(f"Scoreboard updated: {len(games)} games")
            elif not games:
                logger.warning("No scoreboard data, retrying in 30s")
                renderer.render_no_games(canvas, cfg["label"])
                canvas = matrix.SwapOnVSync(canvas)
                time.sleep(30)
                continue

        leaders_on = bool(
            ((settings.get("leaders") or {}).get(sport) or {}).get("enabled")
        )
        if not leaders_on:
            leader_boards = []
        elif (now - last_leaders_fetch) >= LEADERS_REFRESH:
            fresh_leaders = api_client.get_leaders(sport)
            last_leaders_fetch = now
            if fresh_leaders is not None:
                leader_boards = fresh_leaders.get("boards") or []

        # "Show" a board from the website: jump to it for LEADER_SHOW_SECONDS.
        force_leader = settings.get("force_leader") or {}
        if (
            isinstance(force_leader, dict)
            and force_leader.get("at") != leader_shown_at
            and force_leader.get("sport") == sport
            and leader_boards
        ):
            leader_shown_at = force_leader.get("at")
            keys = [b.get("key") for b in leader_boards]
            try:
                fresh = now - float(force_leader.get("at") or 0) < LEADER_SHOW_SECONDS
            except (TypeError, ValueError):
                fresh = False
            # A stale request (e.g. from before a restart) is not replayed.
            if fresh and force_leader.get("key") in keys:
                leader_idx = keys.index(force_leader["key"])
                leader_until = leader_show_until = now + LEADER_SHOW_SECONDS
                logger.info(f"Showing leader board {force_leader['key']}")

        # Locked leader boards replace games (and other boards) until unlocked.
        locked_keys = {
            str(e.get("key"))
            for e in settings.get("locked_leaders") or []
            if isinstance(e, dict) and e.get("sport") == sport
        }
        locked_boards = [b for b in leader_boards if b.get("key") in locked_keys]
        if leader_boards and now < leader_show_until:
            renderer.render_leaders(
                canvas, leader_boards[leader_idx % len(leader_boards)]
            )
            last_panel_flip = now
            last_game_flip = now
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(1)
            continue
        if locked_boards:
            if now >= leader_until:
                leader_idx += 1
                leader_until = now + LEADER_SECONDS
            renderer.render_leaders(
                canvas, locked_boards[leader_idx % len(locked_boards)]
            )
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(1)
            continue

        if not games:
            if leader_boards:
                # No games today: the leader boards are the show.
                if now >= leader_until:
                    leader_idx += 1
                    leader_until = now + LEADER_SECONDS
                renderer.render_leaders(
                    canvas, leader_boards[leader_idx % len(leader_boards)]
                )
                canvas = matrix.SwapOnVSync(canvas)
                time.sleep(1)
                continue
            renderer.render_no_games(canvas, cfg["label"])
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(1)
            continue

        # ── Which games are on deck ──────────────────────────────────────────
        # Locked games (if any are on today's slate) replace the full slate, so
        # the rest of the loop cycles through them exactly as it would normally.
        locked_ids = _locked_ids(settings, sport)
        rotation = [g for g in games if g.get("event_id") in locked_ids]
        if locked_ids and not rotation:
            logger.debug("No locked game on today's slate; cycling all games")
        if not rotation:
            rotation = games

        # Favourites in FOCUS mode cycles current games first, then past/future.
        # The feed arrives grouped by team (each team's last, then its
        # live/next), which is what overview wants for its side-by-side pairs —
        # but focus shows one game at a time, so a live game should lead. Pull
        # live ("in") games to the front, keeping the feed's existing order
        # within each band. Overview keeps the team-grouped order untouched.
        #
        # This MUST happen before the "Show now" lookup below: that lookup sets
        # game_idx to a position IN this rotation, so reordering afterwards would
        # make the index point at the wrong game (the bug where Show landed on
        # the past game instead of the requested one).
        display_mode = settings.get("display_mode", "focus")
        game_seconds = settings.get("game_seconds", GAME_SECONDS_DEFAULT)
        if game_seconds not in GAME_SECONDS_CHOICES:
            game_seconds = GAME_SECONDS_DEFAULT
        if display_mode == "focus" and cfg.get("aggregated"):
            live = [g for g in rotation if g.get("state") == "in"]
            rest = [g for g in rotation if g.get("state") != "in"]
            rotation = live + rest

        # "Show now": jump inside the rotation, or briefly peek at a game the
        # locks are filtering out — otherwise the button would do nothing.
        force_event_id = (settings.get("force_event_id") or "").strip()
        if force_event_id and force_event_id != last_forced:
            forced_idx = _find_event(rotation, force_event_id)
            if forced_idx is not None:
                logger.info(f"Jumping to requested game {force_event_id}")
                game_idx = forced_idx
                panel_idx = 0
                panel_flip_count = 0
                last_panel_flip = now
                last_game_flip = now
                last_forced = force_event_id  # consume only once applied
            elif _find_event(games, force_event_id) is not None:
                logger.info(f"Showing {force_event_id} for {PEEK_SECONDS}s")
                peek_event_id = force_event_id
                peek_until = now + PEEK_SECONDS
                panel_idx = 0
                last_panel_flip = now
                last_forced = force_event_id

        peek_idx = _find_event(games, peek_event_id) if now < peek_until else None
        if peek_idx is None:
            peek_event_id = ""
        else:
            rotation = [games[peek_idx]]

        # One game cannot fill a split view — show it full screen instead of
        # leaving half the matrix blank.
        if len(rotation) < 2:
            display_mode = "focus"

        state_locked = [i for i in locked_ids if _find_event(games, i) is not None]

        # A leader board between games. Locked games and "show now" skip them.
        if (
            leader_boards
            and now < leader_until
            and not peek_event_id
            and not locked_ids
        ):
            renderer.render_leaders(
                canvas, leader_boards[leader_idx % len(leader_boards)]
            )
            # Hold the game timers so the next game gets its full time.
            last_panel_flip = now
            last_game_flip = now
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(1)
            continue

        if display_mode == "overview":
            # Group the slate into the (game_a, game_b) pairs overview shows one
            # at a time. For a normal league that's just consecutive games two
            # at a time. For the favourites feed each pair is ONE team's games
            # (its last + its live/next), kept together by favorite_id so a
            # team's two cards always appear side by side — even when a team
            # contributes only one game (season just started / already over).
            pairs = _overview_pairs(rotation, cfg.get("aggregated", False))
            pair_count = max(len(pairs), 1)

            # Advance one pair (= one team, for favourites) per cycle.
            if (now - last_game_flip) >= OVERVIEW_CYCLE:
                if last_game_flip > 0:
                    game_idx = (game_idx + 1) % pair_count
                    if leader_boards and not locked_ids:
                        leader_idx += 1
                        leader_until = now + LEADER_SECONDS
                last_game_flip = now

            game_a, game_b = pairs[game_idx % pair_count]
            logger.debug(
                f"{cfg['label']} overview {game_idx + 1}/{pair_count}"
                f"{f' of {len(state_locked)} locked' if state_locked else ''}: "
                f"{game_a.get('away_team')} @ {game_a.get('home_team')} [{game_a.get('state')}]"
            )
            _write_state(
                sport,
                display_mode,
                [
                    game_a.get("event_id", ""),
                    *(([game_b.get("event_id", "")] if game_b else [])),
                ],
                state_locked,
            )
            if cfg.get("aggregated"):
                # Each panel may be a different league — route per game.
                renderer.render_favorites_overview(canvas, game_a, game_b)
            else:
                cfg["render_overview"](canvas, game_a, game_b)

        else:  # focus
            # In the favourites feed each game may come from a different league,
            # so resolve the config (panel views, detail fetcher, renderer) from
            # the game's own `sport` tag. For a single-league feed this is just
            # the loop's cfg.
            game = rotation[game_idx % len(rotation)]
            game_cfg = _cfg_for_game(game, cfg)
            panel_views = game_cfg["panel_views"]

            # Sports without live detail endpoints (e.g. MLB) keep one panel when
            # live, but still move on to the next game on the same timer.
            skip_cycle = not game_cfg["live_details"] and game.get("state") == "in"

            screen_seconds = game_seconds / max(len(panel_views), 1)
            if (now - last_panel_flip) >= screen_seconds:
                if last_panel_flip > 0:
                    if not skip_cycle:
                        panel_idx = (panel_idx + 1) % len(panel_views)
                    panel_flip_count += 1
                    if panel_flip_count >= len(panel_views):
                        game_idx = (game_idx + 1) % max(len(rotation), 1)
                        panel_flip_count = 0
                        if leader_boards and not locked_ids:
                            leader_idx += 1
                            leader_until = now + LEADER_SECONDS
                last_panel_flip = now
                renderer.SCREEN["start"] = now
                renderer.SCREEN["seconds"] = screen_seconds

            # Advancing game_idx above may have moved us to a game from another
            # league — re-resolve so the renderer and panels match this game.
            game = rotation[game_idx % len(rotation)]
            game_cfg = _cfg_for_game(game, cfg)
            panel_views = game_cfg["panel_views"]
            skip_cycle = not game_cfg["live_details"] and game.get("state") == "in"
            event_id = game.get("event_id", "")
            state = game.get("state", "pre")

            details: dict | None = None
            should_fetch_details = event_id and (
                state == "post" or (game_cfg["live_details"] and state == "in")
            )
            if should_fetch_details:
                cached = details_cache.get(event_id)
                if not cached or (now - cached[0]) >= DETAILS_TTL:
                    logger.debug(
                        f"Fetching {game_cfg['label']} game details for {event_id}…"
                    )
                    details = game_cfg["fetch_details"](event_id)
                    details_cache[event_id] = (now, details)
                    # Dump raw data to file once per event for debugging
                    if event_id not in _debug_dumped:
                        _debug_dumped.add(event_id)
                        try:
                            _DEBUG_DIR.mkdir(exist_ok=True)
                            payload = {"game": game, "details": details}
                            _DEBUG_FILE.write_text(json.dumps(payload, indent=2))
                            logger.info(f"Debug dump written to {_DEBUG_FILE}")
                        except Exception as exc:
                            logger.warning(f"Debug dump failed: {exc}")
                else:
                    details = cached[1]

            panel_view = (
                "live" if skip_cycle else panel_views[panel_idx % len(panel_views)]
            )
            if peek_event_id:
                scope = " [showing]"
            elif state_locked:
                scope = f" [locked {len(state_locked)}]"
            else:
                scope = ""
            logger.debug(
                f"{cfg['label']} focus {game_idx + 1}/{len(rotation)}{scope}: "
                f"{game.get('away_team')} @ {game.get('home_team')} "
                f"[{state}] panel={panel_view}"
            )
            _write_state(sport, display_mode, [game.get("event_id", "")], state_locked)
            # Upcoming favourites games have no real-game details yet, but ESPN
            # gives each team's SEASON leaders (attached by the API as
            # game["leaders"]). Render those as a leaders panel — whatever
            # categories ESPN provided — cycling one category per panel flip.
            if not cfg.get("aggregated") and state == "pre" and event_id:
                # Single-league feed: scoreboard games carry no records or
                # season leaders, so fetch them (cached) like favourites gets.
                key = f"pre:{event_id}"
                cached = details_cache.get(key)
                if not cached or (now - cached[0]) >= UPCOMING_TTL:
                    extras = api_client.get_upcoming_extras(
                        sport,
                        event_id,
                        str(game.get("home_id") or ""),
                        str(game.get("away_id") or ""),
                    )
                    # Keep the last good answer if this fetch failed.
                    if extras is None and cached:
                        extras = cached[1]
                    cached = (now, extras)
                    details_cache[key] = cached
                if cached[1]:
                    game = {**game, **cached[1], "sport": sport}
            # Tell the renderer which league this game is, so the focus left
            # panel can alternate the league name with the time/clock.
            game = {**game, "league_label": game_cfg["label"]}
            leaders = game.get("leaders")
            has_leaders = isinstance(leaders, dict) and (
                leaders.get("home") or leaders.get("away")
            )
            if state == "pre" and has_leaders:
                renderer.render_favorites_upcoming_focus(canvas, game, panel_idx)
            else:
                game_cfg["render_focus"](canvas, game, details, panel_view)

        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(1)


if __name__ == "__main__":
    run()
