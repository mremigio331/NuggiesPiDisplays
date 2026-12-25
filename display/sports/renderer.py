"""
Basketball display renderer — 64×32 RGB matrix.

Layout:
  Left panel  (x=0..27, 28px):
    Away section (y=0..9):    team-color bg, white team abbr + score (2px pad each side)
    Home section (y=10..19):  team-color bg, white team abbr + score (2px pad each side)
    Status zone  (y=20..31):  black bg, Q3 4:42, or date above Final / tip time
  Divider     (x=28):         dim vertical line, full height
  Right panel (x=29..63, 35px): cycles every 15s between —
    "players" view: top 5 scorers (both teams), name + pts, colored by team
    "fouls"   view: top 4 scorers with personal foul counts + team foul totals

Colors:
  Left backgrounds: team color normalized to _BG_PEAK brightness so white text
                    is always legible regardless of team color.
  Right text:       team color boosted to _MIN_BRIGHTNESS floor for text legibility.
  Foul counts:      green→yellow→orange→red as fouls accumulate.
"""

import time
from datetime import datetime
from pathlib import Path
from matrix import USING_HARDWARE

MATRIX_W = 64
MATRIX_H = 32
LEFT_W = 28  # left panel pixel width (x=0..27)
DIVIDER_X = 28  # vertical divider column
RIGHT_X = 29  # right panel start
RIGHT_W = 35  # right panel pixel width (x=29..63)

_FONT_DIR = Path(__file__).parent.parent / "fonts"
_BDF_SM = _FONT_DIR / "4x6.bdf"
_CW = 4  # character width for 4x6 font
_CH = 6  # character height

_gfx = _hw_sm = None
if USING_HARDWARE:
    try:
        from rgbmatrix import graphics as _gfx

        if _BDF_SM.exists():
            _hw_sm = _gfx.Font()
            _hw_sm.LoadFont(str(_BDF_SM))
    except Exception:
        _gfx = None

try:
    from PIL import ImageFont

    _pil_sm = ImageFont.load_default()
except Exception:
    _pil_sm = None


_MIN_BRIGHTNESS = 120  # text: boost dark colors so they're legible
_BG_PEAK = 100  # background: normalize all team colors to this peak


def _color(r: int, g: int, b: int):
    return _gfx.Color(r, g, b) if _gfx else (r, g, b)


def _parse_hex(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# ── Team color-clash resolution ───────────────────────────────────────────────
#
# When the two teams in a game have primary colors that are too similar, the
# away/home score rows (which fill with the team's primary color) become hard to
# tell apart. We detect that case perceptually (CIELAB + CIE76 Delta-E, which
# tracks how the eye judges color difference far better than raw RGB distance)
# and swap the AWAY team to its alternate color — then to neutral white if the
# alternate still clashes. Home keeps its color by convention ("home whites").
#
# _CLASH_THRESHOLD is in Delta-E (CIE76) units: ~2.3 is "just noticeable", while
# a dim 64×32 LED panel needs a wider gap to read as distinct at a glance. Tune
# on real hardware against a known clash (e.g. two predominantly-red teams).
_CLASH_THRESHOLD = 22.0


def _hex_to_lab(hex_str: str) -> tuple[float, float, float]:
    """Convert an RGB hex string to CIELAB (D65). Returns (L, a, b)."""
    r, g, b = _parse_hex(hex_str)

    # sRGB (0..255) → linear RGB (0..1)
    def _lin(c: float) -> float:
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    rl, gl, bl = _lin(r), _lin(g), _lin(b)

    # linear RGB → XYZ (D65), then normalize by the D65 white point
    x = (rl * 0.4124 + gl * 0.3576 + bl * 0.1805) / 0.95047
    y = rl * 0.2126 + gl * 0.7152 + bl * 0.0722
    z = (rl * 0.0193 + gl * 0.1192 + bl * 0.9505) / 1.08883

    # XYZ → LAB
    def _f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t + 16.0 / 116.0)

    fx, fy, fz = _f(x), _f(y), _f(z)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def _delta_e(hex_a: str, hex_b: str) -> float:
    """Perceptual distance between two hex colors (CIE76). Larger = more distinct.

    Returns 0.0 on a parse failure so unparseable colors are treated as a clash
    and fall through to the safe neutral fallback rather than being kept.
    """
    try:
        l1, a1, b1 = _hex_to_lab(hex_a)
        l2, a2, b2 = _hex_to_lab(hex_b)
    except Exception:
        return 0.0
    return ((l1 - l2) ** 2 + (a1 - a2) ** 2 + (b1 - b2) ** 2) ** 0.5


_NEUTRAL_BG = "ffffff"  # fallback when both away colors clash with home


def _resolve_away_bg(game: dict) -> str:
    """Away team's background hex — always its PRIMARY color.

    Every row uses the same rule: PRIMARY as the background, SECONDARY
    (alternate) as the text — home and away alike. No swap, no clash test.
    """
    return game.get("away_color", "333333")


def _override_text_hex(primary_hex: str) -> str | None:
    """Return the manual text-color override for a team's primary hex, if any.

    See _TEXT_COLOR_OVERRIDES. Returns the raw override hex (not a drawn color)
    so callers can decide how to apply it; None when the team isn't overridden.
    """
    return _TEXT_COLOR_OVERRIDES.get((primary_hex or "").lstrip("#").lower())


def _away_text_color(game: dict, away_bg: str):
    """Text color for the away score row — the team's SECONDARY (alternate)
    color, matching the home rule (primary bg, secondary text). ``away_bg`` is
    accepted for a stable signature with the home variant but is not needed. A
    manual override for the team's primary (see _TEXT_COLOR_OVERRIDES) wins."""
    override = _override_text_hex(game.get("away_color", ""))
    if override:
        return _team_color(override)
    return _team_color(game.get("away_alt_color", "ffffff"))


def _home_text_color(game: dict):
    """Text color for the home score row — the team's SECONDARY (alternate)
    color, or a manual override for the team's primary when present. The home
    background is the primary, so the text is the alternate."""
    override = _override_text_hex(game.get("home_color", ""))
    if override:
        return _team_color(override)
    return _team_color(game.get("home_alt_color", "ffffff"))


def _team_color(hex_str: str):
    """Team color for text — boosts dark colors to _MIN_BRIGHTNESS peak."""
    try:
        r, g, b = _parse_hex(hex_str)
    except Exception:
        return _color(200, 200, 200)
    peak = max(r, g, b)
    if peak == 0:
        return _color(200, 200, 200)
    if peak < _MIN_BRIGHTNESS:
        scale = _MIN_BRIGHTNESS / peak
        r, g, b = (
            min(255, int(r * scale)),
            min(255, int(g * scale)),
            min(255, int(b * scale)),
        )
    return _color(r, g, b)


def _team_bg_rgb(hex_str: str) -> tuple[int, int, int]:
    """Team color for background fill — normalized to _BG_PEAK so white text stays legible."""
    try:
        r, g, b = _parse_hex(hex_str)
    except Exception:
        return (40, 40, 40)
    peak = max(r, g, b)
    if peak == 0:
        return (40, 40, 40)
    scale = _BG_PEAK / peak
    return (
        min(255, int(r * scale)),
        min(255, int(g * scale)),
        min(255, int(b * scale)),
    )


def _team_color_rgb(hex_str: str) -> tuple[int, int, int]:
    """Team color as raw (r,g,b) ints — same brightness boost as _team_color."""
    try:
        r, g, b = _parse_hex(hex_str)
    except Exception:
        return (200, 200, 200)
    peak = max(r, g, b)
    if peak == 0:
        return (200, 200, 200)
    if peak < _MIN_BRIGHTNESS:
        scale = _MIN_BRIGHTNESS / peak
        r, g, b = (
            min(255, int(r * scale)),
            min(255, int(g * scale)),
            min(255, int(b * scale)),
        )
    return (r, g, b)


_MIN_TEXT_PEAK = 100  # below this a primary color is unreadable on black

# Manual text-color overrides, keyed by a team's PRIMARY color hex.
#
# The automatic logic in _team_text_color picks each team's text color from its
# own primary/alternate, but some teams read poorly on the black right panel no
# matter which it picks — a dark steel primary with only a slightly-lighter
# alternate, so both teams in a matchup look the same. For those, force a
# hand-picked, legible text color here.
#
# Keyed by primary hex (lower-case, no '#') because the renderer's game dict
# carries no league field, and a primary hex uniquely identifies the team far
# better than an abbreviation (which collides across leagues). Keep the team
# name in the comment so the entry is readable.
_TEXT_COLOR_OVERRIDES: dict[str, str] = {
    "344043": "b4975a",  # NHL Vegas Golden Knights — steel primary → gold text
}


def _team_text_color(game: dict, side: str):
    """Team text color for the black right panel — used by every sport.

    Draws a team's name/stats in its own color on the black right panel:
    primary color by default, falling back to the alternate only when the
    primary is too dark to read on black (see below). This is the shared
    look across all leagues (NBA, MLB, NHL, soccer, football).

    A manual _TEXT_COLOR_OVERRIDES entry (keyed by the team's primary hex) wins
    outright — use it for teams the automatic choice renders too dark or too
    close to a frequent opponent (e.g. Vegas's steel gray).

    Otherwise: some primaries are too dark to read on black even after the
    _MIN_BRIGHTNESS boost (Bears navy 0b1c3a, Steelers black 000000), so fall
    back to the alternate color when it is brighter. Teams with a usable
    primary keep it, so a light-gray alternate never replaces a team's real
    color.
    """
    primary = game.get(f"{side}_color") or "ffffff"

    override = _override_text_hex(primary)
    if override:
        return _team_color(override)

    alt = game.get(f"{side}_alt_color") or ""
    try:
        primary_peak = max(_parse_hex(primary))
    except Exception:
        return _team_color(primary)
    if primary_peak >= _MIN_TEXT_PEAK or not alt:
        return _team_color(primary)
    try:
        if max(_parse_hex(alt)) > primary_peak:
            return _team_color(alt)
    except Exception:
        pass
    return _team_color(primary)


def _fill_rect(
    canvas, x0: int, y0: int, x1: int, y1: int, r: int, g: int, b: int
) -> None:
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            canvas.SetPixel(x, y, r, g, b)


def _draw_foul_bar(canvas, fouls: int, x_start: int, y: int) -> None:
    """Draw a 6-segment foul-progress bar (2px per segment) at the given position.

    Segments fill left-to-right as fouls accumulate:
      1-2 fouls → green, 3 → yellow, 4 → orange, 5-6 → red.
    Unfilled segments are drawn very dim so the bar shape is always visible.
    """
    _SEG_COLORS = [
        (0, 180, 60),  # foul 1 — green
        (0, 180, 60),  # foul 2 — green
        (220, 200, 0),  # foul 3 — yellow
        (255, 120, 0),  # foul 4 — orange
        (220, 40, 0),  # foul 5 — red (danger)
        (200, 0, 0),  # foul 6 — red (fouled out)
    ]
    _DIM = (22, 22, 22)
    for i in range(6):
        r, g, b = _SEG_COLORS[i] if fouls > i else _DIM
        x = x_start + i * 2
        canvas.SetPixel(x, y, r, g, b)
        canvas.SetPixel(x + 1, y, r, g, b)


def _draw_text(canvas, text: str, x: int, baseline_y: int, color) -> None:
    if _gfx and _hw_sm:
        _gfx.DrawText(canvas, _hw_sm, x, baseline_y, color, text)
    else:
        try:
            from PIL import ImageDraw

            draw = ImageDraw.Draw(canvas._image)
            draw.text((x, baseline_y - _CH), text, font=_pil_sm, fill=color)
        except Exception:
            pass


def _draw_divider(canvas) -> None:
    for y in range(MATRIX_H):
        canvas.SetPixel(DIVIDER_X, y, 40, 40, 40)


def _center_x(text: str, start_x: int, width: int) -> int:
    return start_x + max(0, (width - len(text) * _CW) // 2)


def _short_player_name(name: str, last_chars: int = 5) -> str:
    """Compact a full name to '{first initial}.{first few of last name}'.

    Shared across all sports views so player labels read the same everywhere.
      'Judd Caulfield'  → 'J.Caulf'
      'Connor McDavid'  → 'C.McDav' (last_chars=5)
      'Cutter Gauthier' → 'C.Gauth' (last_chars=5)

    ``last_chars`` is the maximum number of surname letters shown; callers that
    know the available width pass a smaller value via _draw_player_name so the
    label never overruns a neighbouring column.

    One-word names (or already-short tokens) fall back to the first part
    truncated. Multi-part surnames keep the final token ('J.T. Miller' →
    'J.Mille'); a trailing suffix like 'Jr' is dropped so the real surname shows.
    """
    name = (name or "").strip()
    if not name:
        return ""
    parts = name.split()
    if len(parts) == 1:
        return parts[0][: last_chars + 2]

    first_initial = parts[0][0]
    # Drop a generational suffix so 'Oliver Ekman-Larsson Jr' → surname, not 'Jr'.
    _SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"}
    surname_parts = [p for p in parts[1:] if p.lower().strip(".") not in _SUFFIXES]
    surname = (surname_parts or parts[1:])[-1]
    return f"{first_initial}.{surname[:last_chars]}"


def _draw_player_name(
    canvas,
    name: str,
    x: int,
    baseline_y: int,
    color,
    last_chars: int = 5,
    max_x: int | None = None,
) -> None:
    """Draw a player's compacted name (see _short_player_name) at (x, baseline_y).

    Shared entry point so every mode renders names identically — call this
    instead of formatting + _draw_text at each site.

    When ``max_x`` is given (the x of the next column to the right, e.g. a
    right-aligned stat value), the surname is shortened as needed so the label
    stays strictly left of ``max_x``. It still aims for ``last_chars`` letters
    and only trims when the full form wouldn't fit — so names get as long as
    the row allows without ever overlapping the value.
    """
    fit_chars = last_chars
    if max_x is not None:
        # Available pixels for the label, converted to whole 4px glyphs. The
        # "{initial}." prefix is always 2 chars, so cap surname letters at the
        # remainder (never below 1).
        avail_chars = max(0, (max_x - x) // _CW)
        fit_chars = max(1, min(last_chars, avail_chars - 2))
    _draw_text(canvas, _short_player_name(name, fit_chars), x, baseline_y, color)


def _format_game_time(game_date: str) -> str:
    """Convert UTC ISO game_date to local 12-hour time string, e.g. '7:30p'."""
    if not game_date:
        return ""
    try:
        dt = datetime.fromisoformat(game_date.replace("Z", "+00:00")).astimezone()
        h = dt.hour % 12 or 12
        return f"{h}:{dt.minute:02d}{'a' if dt.hour < 12 else 'p'}"
    except Exception:
        return ""


def _format_game_date(game_date: str) -> str:
    """Convert UTC ISO game_date to a short local date, e.g. 'Mar 3'.

    Used for upcoming games in the favourites overview, where the date matters
    because the next game may be days away — unlike a single-league scoreboard,
    which only shows today's slate and so needs just a kickoff time.
    """
    if not game_date:
        return ""
    try:
        dt = datetime.fromisoformat(game_date.replace("Z", "+00:00")).astimezone()
        return f"{dt.strftime('%b')} {dt.day}"
    except Exception:
        return ""


_LEAGUE_PHASE_SECS = 5  # league name and time/clock each show this long
_LEAGUE_SHORT = {"Bundesliga": "BUND"}  # labels too wide for the 28px panel


def _league_text(game: dict) -> str:
    """League name that fits the left panel (7 chars), or "" when unknown."""
    label = str(game.get("league_label") or "")
    return _LEAGUE_SHORT.get(label, label)[: LEFT_W // _CW]


def _draw_league_phase(canvas, game: dict, baseline_y: int) -> bool:
    """Draw the league name on a status row during its half of the cycle.

    The focus left panel's status row alternates every 5s: league name, then the
    start time, clock or "Final". Returns True when the league name was drawn,
    so the caller skips its own status text for this frame.
    """
    league = _league_text(game)
    if not league or (int(time.time()) // _LEAGUE_PHASE_SECS) % 2 != 0:
        return False
    _draw_text(
        canvas, league, _center_x(league, 0, LEFT_W), baseline_y, _color(0, 150, 255)
    )
    return True


def _draw_focus_status(canvas, game: dict, status: str, color) -> None:
    """Stack the game date above ``status`` in the focus left panel's status zone.

    Used for final and upcoming games: "Mar 3" above "Final" or "7:30p". With no
    date, ``status`` is drawn alone on the centred row.
    """
    date_str = _format_game_date(game.get("game_date", ""))[:7]
    if date_str:
        _draw_text(canvas, date_str, _center_x(date_str, 0, LEFT_W), 25, color)
        if not _draw_league_phase(canvas, game, 31):
            _draw_text(canvas, status, _center_x(status, 0, LEFT_W), 31, color)
    elif not _draw_league_phase(canvas, game, 28):
        _draw_text(canvas, status, _center_x(status, 0, LEFT_W), 28, color)


def _draw_overview_status(
    canvas, game: dict, status: str, x0: int, w: int, color
) -> None:
    """Alternate the game date and ``status`` every 5s in an overview info strip.

    Only one text row fits cleanly in the strip, so the date ("Mar 3") and the
    status ("Final" or "7:30p") take turns. With no date, ``status`` stays put.
    """
    date_str = _format_game_date(game.get("game_date", ""))[:7]
    show_status = (int(time.time()) // 5) % 2 == 1
    text = status if show_status or not date_str else date_str
    _draw_text(canvas, text, x0 + max(0, (w - len(text) * _CW) // 2), 28, color)


def _draw_team_score_row(
    canvas,
    abbr: str,
    score,
    show_score: bool,
    bg_hex: str,
    text_color,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    baseline_y: int,
) -> None:
    """Fill a rect with team bg color, draw abbr at left, score right-aligned."""
    _fill_rect(canvas, x0, y0, x1, y1, *_team_bg_rgb(bg_hex))
    _draw_text(canvas, abbr, x0 + 1, baseline_y, text_color)
    if show_score:
        s = str(score)
        _draw_text(canvas, s, x1 - len(s) * _CW + 1, baseline_y, text_color)


def _render_focus_left_header(canvas, game: dict) -> str:
    """Draw away + home score rows in the focus left panel. Returns state."""
    state = game.get("state", "pre")
    away_bg = _resolve_away_bg(game)
    away_tc = _away_text_color(game, away_bg)
    home_tc = _home_text_color(game)
    _draw_team_score_row(
        canvas,
        game.get("away_team", "???")[:4],
        game.get("away_score", 0),
        state != "pre",
        away_bg,
        away_tc,
        0,
        0,
        LEFT_W - 1,
        9,
        7,
    )
    _draw_team_score_row(
        canvas,
        game.get("home_team", "???")[:4],
        game.get("home_score", 0),
        state != "pre",
        game.get("home_color", "333333"),
        home_tc,
        0,
        10,
        LEFT_W - 1,
        19,
        17,
    )
    return state


def _render_overview_panel_base(canvas, game: dict, x0: int, w: int) -> tuple[str, int]:
    """Draw away section + border + home section for any sport's overview panel.
    Returns (state, x1) for the caller's info strip."""
    state = game.get("state", "pre")
    x1 = x0 + w - 1
    away_bg = _resolve_away_bg(game)
    away_tc = _away_text_color(game, away_bg)
    home_tc = _home_text_color(game)
    _draw_team_score_row(
        canvas,
        game.get("away_team", "???")[:3],
        game.get("away_score", 0),
        state != "pre",
        away_bg,
        away_tc,
        x0,
        0,
        x1,
        9,
        7,
    )
    for x in range(x0, x0 + w):
        canvas.SetPixel(x, 10, 40, 40, 40)
    _draw_team_score_row(
        canvas,
        game.get("home_team", "???")[:3],
        game.get("home_score", 0),
        state != "pre",
        game.get("home_color", "333333"),
        home_tc,
        x0,
        11,
        x1,
        20,
        18,
    )
    return state, x1


def _draw_possession_column(canvas, game: dict) -> None:
    """Possession marker — 5px column at x=63, top for away / bottom for home."""
    possession = game.get("possession")
    if possession == "away":
        r, g, b = _team_color_rgb(game.get("away_color", "ffffff"))
        rows = range(0, 5)
    elif possession == "home":
        r, g, b = _team_color_rgb(game.get("home_color", "ffffff"))
        rows = range(27, 32)
    else:
        return
    for y in rows:
        canvas.SetPixel(MATRIX_W - 1, y, r, g, b)


def _foul_color(fouls: int):
    if fouls <= 2:
        return _color(0, 200, 80)  # green — safe
    if fouls <= 3:
        return _color(220, 200, 0)  # yellow — watch it
    if fouls == 4:
        return _color(255, 120, 0)  # orange — trouble
    if fouls == 5:
        return _color(255, 50, 0)  # red-orange — one more = out
    return _color(255, 0, 0)  # red — fouled out


def _render_left_panel(canvas, game: dict) -> None:
    state = _render_focus_left_header(canvas, game)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    status_detail = game.get("status_detail", "")
    yellow = _color(255, 220, 0)
    gray = _color(160, 160, 160)

    # Status — centered in y=20..31, no background
    if state == "in":
        if period > 4:
            period_label = "OT" if period == 5 else f"OT{period - 4}"
        else:
            period_label = f"Q{period}"
        full_status = f"{period_label} {clock}" if clock else period_label
        while len(full_status) * _CW > LEFT_W and " " in full_status:
            full_status = full_status.rsplit(" ", 1)[0]
        status_col = yellow
    elif state == "post":
        if period == 5:
            full_status = "Fin OT"
        elif period > 5:
            full_status = f"Fn OT{period - 4}"
        else:
            full_status = "Final"
        status_col = gray
    else:
        full_status = (
            _format_game_time(game.get("game_date", "")) or status_detail or "Soon"
        )[:7]
        status_col = gray

    if state == "in":
        if not _draw_league_phase(canvas, game, 28):
            _draw_text(
                canvas, full_status, _center_x(full_status, 0, LEFT_W), 28, status_col
            )
    else:
        _draw_focus_status(canvas, game, full_status, status_col)


def _sorted_leaders(details: dict, stat_key: str) -> list[dict]:
    """All players from both teams sorted by stat_key descending, tagged with 'side'."""
    players: list[dict] = []
    for side in ("away", "home"):
        for p in details.get(side, {}).get("players", []):
            players.append({**p, "side": side})
    players.sort(key=lambda p: p.get(stat_key, 0), reverse=True)
    return players


# Maps panel_view key -> (header label, stat dict key)
_STAT_VIEWS: dict[str, tuple[str, str]] = {
    "pts": ("POINTS", "points"),
    "ast": ("ASSISTS", "assists"),
    "reb": ("REBOUNDS", "rebounds"),
    "fouls": ("FOULS", "fouls"),
}


def _render_right_stat(
    canvas,
    details: dict | None,
    game: dict,
    stat_key: str,
    label: str,
) -> None:
    """Right panel — compact stat leader board with possession indicator.

    Layout (x=29..63, 35px wide):
      y=5           stat label header, centered
      y=7           thin separator
      y=14,22,30    top 3 leaders:
                      name   (x=30, team color)
                      value  (right-aligned to x=62, white)
      x=63          possession column:
                      y=0..4  lit in away color if away has ball
                      y=27..31 lit in home color if home has ball
    """
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    gray = _color(80, 80, 80)
    white = _color(210, 210, 210)

    # Header + separator — title baseline y=6 leaves a 1px gap at the very top
    _draw_text(canvas, label, _center_x(label, RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W - 1):  # leave x=63 for possession
        canvas.SetPixel(x, 7, 55, 55, 55)

    _draw_possession_column(canvas, game)

    if not details:
        _draw_text(canvas, "No Data", _center_x("No Data", RIGHT_X, RIGHT_W), 20, gray)
        return

    leaders = _sorted_leaders(details, stat_key)[:3]

    x_val_end = MATRIX_W - 1  # value right-aligns so rightmost pixel is at x=62

    for player, text_y in zip(leaders, [14, 22, 30]):
        val = player.get(stat_key, 0)
        side = player.get("side", "away")
        team_col = away_col if side == "away" else home_col
        val_str = str(val)

        val_x = x_val_end - len(val_str) * _CW
        _draw_player_name(
            canvas,
            player.get("name", ""),
            RIGHT_X + 1,
            text_y,
            team_col,
            max_x=val_x - 1,
        )
        _draw_text(canvas, val_str, val_x, text_y, white)


# The stat screen on now: when it started and how long it shows. main.py sets
# it on every screen change, so a list longer than 4 rows splits the screen's
# time across its pages and every page shows before the screen changes.
SCREEN = {"start": 0.0, "seconds": 15.0}


def _page(pages: int) -> int:
    if pages <= 1:
        return 0
    per = max(SCREEN["seconds"] / pages, 1.0)
    return int((time.time() - SCREEN["start"]) // per) % pages


def render_game(canvas, game: dict, details: dict | None, panel_view: str) -> None:
    """Render a full frame.

    panel_view: one of "pts", "ast", "reb", "fouls"
    details: result of get_nba_game_details(), or None if unavailable
    """
    canvas.Clear()
    _draw_divider(canvas)
    _render_left_panel(canvas, game)

    label, stat_key = _STAT_VIEWS.get(panel_view, ("PTS", "points"))
    _render_right_stat(canvas, details, game, stat_key, label)


# ── Split-screen overview helpers ─────────────────────────────────────────────
#
# Each panel occupies x=0..30 (left) or x=32..63 (right), full 32px height.
# A vertical dim line at x=31 separates the two panels.
#
# Panel layout:
#   y=0..9    Away section  — team color bg, abbr + score, baseline y=7
#             (2px top pad · 6px text · 2px bottom pad = 10px)
#   y=10      Horizontal border
#   y=11..20  Home section  — same treatment, baseline y=18
#   y=21..31  Info strip    — black bg; sport-specific content

_OVR_LEFT_X = 0
_OVR_DIV_X = 31
_OVR_RIGHT_X = 32
_OVR_LEFT_W = 31  # x=0..30
_OVR_RIGHT_W = 32  # x=32..63


def _mini_diamond(
    canvas, x0: int, y0: int, on_first: bool, on_second: bool, on_third: bool
) -> None:
    """Draw a 5×5 baseball diamond with top-left corner at (x0, y0)."""
    _L = (35, 35, 35)
    canvas.SetPixel(x0 + 3, y0 + 1, *_L)
    canvas.SetPixel(x0 + 1, y0 + 1, *_L)
    canvas.SetPixel(x0 + 3, y0 + 3, *_L)
    canvas.SetPixel(x0 + 1, y0 + 3, *_L)

    def _b(bx, by, occ):
        r, g, b = _BASE_OCC if occ else _BASE_EMPTY
        canvas.SetPixel(bx, by, r, g, b)

    _b(x0 + 2, y0, on_second)
    _b(x0 + 4, y0 + 2, on_first)
    _b(x0 + 2, y0 + 4, False)  # home plate
    _b(x0, y0 + 2, on_third)


def _render_nba_overview_panel(canvas, game: dict, x0: int, w: int) -> None:
    """Render one NBA game in a split-screen overview panel."""
    state, x1 = _render_overview_panel_base(canvas, game, x0, w)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    status_detail = game.get("status_detail", "")
    yellow = _color(255, 220, 0)
    gray = _color(140, 140, 140)

    # Info strip y=21..31 — status centered at y=28
    if state == "in":
        p = "OT" if period == 5 else (f"OT{period-4}" if period > 5 else f"Q{period}")
        st = f"{p} {clock}" if clock else p
        while len(st) * _CW > w - 2 and " " in st:
            st = st.rsplit(" ", 1)[0]
        _draw_text(canvas, st, x0 + max(0, (w - len(st) * _CW) // 2), 28, yellow)
    elif state == "post":
        _draw_overview_status(canvas, game, "Final", x0, w, gray)
    else:
        st = (_format_game_time(game.get("game_date", "")) or status_detail or "Soon")[
            :7
        ]
        _draw_overview_status(canvas, game, st, x0, w, gray)


def _render_mlb_overview_panel(canvas, game: dict, x0: int, w: int) -> None:
    """Render one MLB game in a split-screen overview panel."""
    state, x1 = _render_overview_panel_base(canvas, game, x0, w)
    period = game.get("period", 0)
    inning_half = game.get("inning_half")
    status_detail = game.get("status_detail", "")
    yellow = _color(255, 220, 0)
    gray = _color(140, 140, 140)
    white = _color(180, 180, 180)

    # Info strip y=21..31
    if state == "in":
        balls = game.get("balls") or 0
        strikes = game.get("strikes") or 0
        outs = game.get("outs") or 0

        # Row 1 (y=22..26): mini 5×5 diamond + "B-S" count right-aligned
        _mini_diamond(
            canvas,
            x0 + 1,
            22,
            game.get("on_first", False),
            game.get("on_second", False),
            game.get("on_third", False),
        )
        count_str = f"{balls}-{strikes}"
        _draw_text(canvas, count_str, x1 - len(count_str) * _CW + 1, 26, white)

        # Row 2 (y=28..30): outs boxes (3 × 3px) left + inning right
        for i in range(3):
            bx = x0 + 1 + i * 5
            r, g, b = _OUT_COL if i < outs else (40, 40, 40)
            _fill_rect(canvas, bx, 28, bx + 2, 30, r, g, b)

        half = "T" if inning_half == "top" else "B"
        inn = f"{half}{period}" if period else "?"
        _draw_text(canvas, inn, x1 - len(inn) * _CW + 1, 31, yellow)

    elif state == "post":
        _draw_overview_status(canvas, game, "Final", x0, w, gray)
    else:
        st = (_format_game_time(game.get("game_date", "")) or status_detail or "Soon")[
            :7
        ]
        _draw_overview_status(canvas, game, st, x0, w, gray)


def render_game_overview(canvas, game_a: dict, game_b: dict | None) -> None:
    """Split-screen NBA overview: two games side by side."""
    canvas.Clear()
    # Vertical divider
    for y in range(MATRIX_H):
        canvas.SetPixel(_OVR_DIV_X, y, 35, 35, 35)
    _render_nba_overview_panel(canvas, game_a, _OVR_LEFT_X, _OVR_LEFT_W)
    if game_b:
        _render_nba_overview_panel(canvas, game_b, _OVR_RIGHT_X, _OVR_RIGHT_W)


def render_no_games(canvas, sport_label: str) -> None:
    canvas.Clear()
    white = _color(255, 255, 255)
    gray = _color(100, 100, 100)
    _draw_text(canvas, sport_label, _center_x(sport_label, 0, MATRIX_W), 13, white)
    _draw_text(canvas, "No Games", _center_x("No Games", 0, MATRIX_W), 25, gray)


# ── Baseball (MLB) ────────────────────────────────────────────────────────────
#
# Focus layout (64×32):
#   Left panel  (x=0..27):  away / home score rows (y=0..9 / y=10..19)
#                            status zone y=20..31 (LIVE):
#                              inning label centred at baseline y=25
#                              out squares (3×2px) at x=1,5,9 y=27..28
#                              count "B-S" right-aligned baseline y=31
#   Divider     (x=28):     dim vertical line
#   Right panel (x=29..63) LIVE:
#     y=0..13   Pitch-result box (x=29..38) | diamond cx=52 cy=7 r=5
#     y=14      separator
#     y=21      "PITCH" or "BAT" label (alternates every 10 s)
#     y=30      pitcher or batter last name (alternates every 10 s)
#   Right panel POST: W/L decisions / top hitters / top RBI (cycling views)
#
# Overview layout: same as basketball overview but status strip carries
#   a mini 5×5 diamond + inning label + BSO dots.

_BALL_COL = (30, 80, 220)  # blue — ball
_STRIKE_COL = (210, 40, 40)  # red — strike
_OUT_COL = (210, 40, 0)
_BSO_DIM = (28, 28, 28)
_DIAMOND_LINE = (30, 30, 30)
_BASE_EMPTY = (50, 40, 25)
_BASE_OCC = (230, 170, 30)  # golden yellow for occupied base

_PITCH_COL: dict[str, tuple[int, int, int]] = {
    "B": _BALL_COL,
    "S": _STRIKE_COL,
    "F": (180, 100, 30),  # foul: orange
}

# Pitch zone box dimensions (x=29..41, y=0..18 — 13×19px)
_PZ_X0, _PZ_X1 = 29, 41
_PZ_Y0, _PZ_Y1 = 0, 18
# Strike zone outline inside the box (represents the actual strike zone)
_SZ_X0, _SZ_X1 = 31, 39
_SZ_Y0, _SZ_Y1 = 4, 14


def _draw_baseball_diamond(
    canvas,
    cx: int,
    cy: int,
    r: int,
    on_first: bool,
    on_second: bool,
    on_third: bool,
) -> None:
    """Draw a baseball diamond centred at (cx, cy) with half-width r."""
    base_2b = (cx, cy - r)
    base_1b = (cx + r, cy)
    base_hp = (cx, cy + r)
    base_3b = (cx - r, cy)

    for i in range(1, r):
        canvas.SetPixel(base_hp[0] + i, base_hp[1] - i, *_DIAMOND_LINE)  # HP→1B
        canvas.SetPixel(base_1b[0] - i, base_1b[1] - i, *_DIAMOND_LINE)  # 1B→2B
        canvas.SetPixel(base_2b[0] - i, base_2b[1] + i, *_DIAMOND_LINE)  # 2B→3B
        canvas.SetPixel(base_3b[0] + i, base_3b[1] + i, *_DIAMOND_LINE)  # 3B→HP

    def _base(bx, by, occupied):
        rgb = _BASE_OCC if occupied else _BASE_EMPTY
        canvas.SetPixel(bx, by, *rgb)

    _base(*base_2b, on_second)
    _base(*base_1b, on_first)
    _base(*base_hp, False)  # home plate — always unlit
    _base(*base_3b, on_third)


def _draw_bso_dots(canvas, balls, strikes, outs, y: int) -> None:
    """Draw two rows of BSO dots at y and y+1.

    Balls (4, green): x=29,30 | 32,33 | 35,36 | 38,39
    Strikes (3, yellow): x=41,42 | 44,45 | 47,48
    Outs (3, red): x=50,51 | 53,54 | 56,57
    """
    balls = balls or 0
    strikes = strikes or 0
    outs = outs or 0

    for i in range(4):
        r, g, b = _BALL_COL if i < balls else _BSO_DIM
        x = RIGHT_X + i * 3
        canvas.SetPixel(x, y, r, g, b)
        canvas.SetPixel(x, y + 1, r, g, b)

    for i in range(3):
        r, g, b = _STRIKE_COL if i < strikes else _BSO_DIM
        x = RIGHT_X + 12 + i * 3
        canvas.SetPixel(x, y, r, g, b)
        canvas.SetPixel(x, y + 1, r, g, b)

    for i in range(3):
        r, g, b = _OUT_COL if i < outs else _BSO_DIM
        x = RIGHT_X + 21 + i * 3
        canvas.SetPixel(x, y, r, g, b)
        canvas.SetPixel(x, y + 1, r, g, b)


def _render_baseball_left_panel(canvas, game: dict) -> None:
    """Left panel for baseball — team score rows + status zone y=20..31."""
    state = _render_focus_left_header(canvas, game)
    period = game.get("period", 0)
    inning_half = game.get("inning_half")
    status_detail = game.get("status_detail", "")
    outs = game.get("outs") or 0
    balls = game.get("balls") or 0
    strikes = game.get("strikes") or 0
    yellow = _color(255, 220, 0)
    gray = _color(160, 160, 160)
    white = _color(200, 200, 200)

    if state == "in":
        half = "T" if inning_half == "top" else "B"
        inning_label = f"{half}{period}" if period else "Live"
        # Inning centred at baseline y=25 (alternates with the league name)
        if not _draw_league_phase(canvas, game, 25):
            _draw_text(
                canvas, inning_label, _center_x(inning_label, 0, LEFT_W), 25, yellow
            )
        # Out squares — 3 × 2px wide at y=27..28, left-aligned (x=1,5,9)
        for i in range(3):
            r, g, b = _OUT_COL if i < outs else (40, 40, 40)
            _fill_rect(canvas, 1 + i * 4, 27, 2 + i * 4, 28, r, g, b)
        # Count: balls in blue, dash in gray, strikes in red — right-aligned y=31
        # Count is always single digits (max 3-2), so exactly 3 chars = 12px
        cx = LEFT_W - 3 * _CW
        _draw_text(canvas, str(balls), cx, 31, _color(*_BALL_COL))
        _draw_text(canvas, "-", cx + _CW, 31, gray)
        _draw_text(canvas, str(strikes), cx + 2 * _CW, 31, _color(*_STRIKE_COL))
    elif state == "post":
        _draw_focus_status(canvas, game, "Final", gray)
    else:
        raw = (_format_game_time(game.get("game_date", "")) or status_detail or "Soon")[
            :7
        ]
        _draw_focus_status(canvas, game, raw, gray)


def _all_batters(details: dict) -> list[dict]:
    players = []
    for side in ("away", "home"):
        for p in details.get(side, {}).get("batters", []):
            players.append({**p, "side": side})
    return players


def _draw_pitch_zone(canvas, pitches: list[dict]) -> None:
    """Draw all pitches of the current at-bat on the 13×19 pitch zone (x=29..41, y=0..18).

    Each pitch is a dict with keys: result ("B"/"S"/"F"), x (float|None), y (float|None).
    Draws a 1px coloured dot per pitch when coordinates are available, or shows the
    last-pitch letter centred when no coordinates have come through yet.
    """
    bx0, bx1, by0, by1 = _PZ_X0, _PZ_X1, _PZ_Y0, _PZ_Y1
    iw = bx1 - bx0 - 1  # interior width  = 11
    ih = by1 - by0 - 1  # interior height = 17

    # Outer border
    dim = (35, 35, 35)
    for x in range(bx0, bx1 + 1):
        canvas.SetPixel(x, by0, *dim)
        canvas.SetPixel(x, by1, *dim)
    for y in range(by0 + 1, by1):
        canvas.SetPixel(bx0, y, *dim)
        canvas.SetPixel(bx1, y, *dim)

    # Strike zone outline
    dim2 = (22, 22, 22)
    for x in range(_SZ_X0, _SZ_X1 + 1):
        canvas.SetPixel(x, _SZ_Y0, *dim2)
        canvas.SetPixel(x, _SZ_Y1, *dim2)
    for y in range(_SZ_Y0 + 1, _SZ_Y1):
        canvas.SetPixel(_SZ_X0, y, *dim2)
        canvas.SetPixel(_SZ_X1, y, *dim2)

    if not pitches:
        return

    has_coords = any(p.get("x") is not None for p in pitches)

    if has_coords:
        for p in pitches:
            col = _PITCH_COL.get(p.get("result", ""), (150, 150, 150))
            px_raw, py_raw = p.get("x"), p.get("y")
            if px_raw is None or py_raw is None:
                continue
            # Normalise: ESPN ~0-250 range, clamp to [0,1]
            nx = max(0.0, min(1.0, (float(px_raw) - 25) / 200))
            ny = max(0.0, min(1.0, (float(py_raw) - 25) / 200))
            dot_x = int(bx0 + 1 + nx * iw)
            dot_y = int(by0 + 1 + ny * ih)
            canvas.SetPixel(dot_x, dot_y, *col)
    else:
        # No coordinates — show last pitch letter centred
        last = pitches[-1]
        result = last.get("result", "")
        if result:
            col = _color(*_PITCH_COL.get(result, (150, 150, 150)))
            lx = bx0 + 1 + (iw - _CW) // 2
            ly = by0 + 1 + (ih + _CH) // 2
            _draw_text(canvas, result, lx, ly, col)


def _render_baseball_right_live(canvas, game: dict, details: dict | None) -> None:
    """Right panel for a live baseball game.

    Layout (x=29..63):
      y=0..18   Pitch zone box (x=29..41) | diamond cx=52 cy=9 r=5 (x=47..57)
      y=19      separator
      y=25      "PITCH" or "BAT" label — alternates every 10 s
      y=31      pitcher or batter last name
    """
    inning_half = game.get("inning_half")
    d = details or {}

    _draw_pitch_zone(canvas, d.get("current_ab_pitches", []))

    # Diamond — centred at x=52, y=9, r=5  (x=47..57, y=4..14)
    _draw_baseball_diamond(
        canvas,
        52,
        9,
        5,
        game.get("on_first", False),
        game.get("on_second", False),
        game.get("on_third", False),
    )

    # Separator
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 19, 45, 45, 45)

    # Alternating pitcher / batter last name every 10 s
    show_pitcher = (int(time.time()) // 10) % 2 == 0

    if inning_half == "top":
        batting_col = _team_text_color(game, "away")
        pitching_col = _team_text_color(game, "home")
    else:
        batting_col = _team_text_color(game, "home")
        pitching_col = _team_text_color(game, "away")

    gray = _color(100, 100, 100)
    if show_pitcher:
        label = "PITCH"
        name = (game.get("pitcher_name") or "")[:8]
        name_col = pitching_col
    else:
        label = "BAT"
        name = (game.get("batter_name") or "")[:8]
        name_col = batting_col

    # Label directly above name — 6px chars, baseline y=25 then y=31
    _draw_text(canvas, label, _center_x(label, RIGHT_X, RIGHT_W), 25, gray)
    _draw_text(canvas, name, _center_x(name, RIGHT_X, RIGHT_W), 31, name_col)


def _render_baseball_right_post(
    canvas, game: dict, details: dict | None, panel_view: str
) -> None:
    """Right panel for a finished baseball game — cycles decisions / hits / rbi."""
    white = _color(210, 210, 210)
    green = _color(0, 200, 80)
    red = _color(220, 50, 50)
    gray = _color(80, 80, 80)

    label_map = {"decisions": "PITCH", "hits": "HITS", "rbi": "RBI"}
    label = label_map.get(panel_view, "")
    _draw_text(canvas, label, _center_x(label, RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    if not details:
        _draw_text(canvas, "No Data", _center_x("No Data", RIGHT_X, RIGHT_W), 20, gray)
        return

    if panel_view == "decisions":
        # Show top pitcher from each team (most innings pitched)
        away_col = _team_text_color(game, "away")
        home_col = _team_text_color(game, "home")

        for side, col, y in [("away", away_col, 16), ("home", home_col, 26)]:
            pitchers = details.get(side, {}).get("pitchers", [])
            if pitchers:
                # Sort by IP descending (starter is usually first and longest)
                top = max(pitchers, key=lambda p: float(p.get("ip", "0") or "0"))
                name = (top.get("name", "") or "?").split()[-1][:5]
                ip = (top.get("ip") or "")[:4]
                _draw_text(canvas, name, RIGHT_X + 1, y, col)
                if ip:
                    _draw_text(canvas, ip, MATRIX_W - 1 - len(ip) * _CW, y, white)

    elif panel_view in ("hits", "rbi"):
        stat_key = "hits" if panel_view == "hits" else "rbi"
        batters = sorted(
            _all_batters(details), key=lambda p: p.get(stat_key, 0), reverse=True
        )
        away_col = _team_text_color(game, "away")
        home_col = _team_text_color(game, "home")

        for player, text_y in zip(batters[:3], [14, 21, 28]):
            name = (player.get("name", "") or "?").split()[-1][:5]
            val = player.get(stat_key, 0)
            side = player.get("side", "away")
            team_col = away_col if side == "away" else home_col
            val_str = str(val)
            _draw_text(canvas, name, RIGHT_X + 1, text_y, team_col)
            _draw_text(
                canvas, val_str, MATRIX_W - 1 - len(val_str) * _CW, text_y, white
            )


def render_baseball_game(
    canvas, game: dict, details: dict | None, panel_view: str
) -> None:
    """Render a full baseball focus frame.

    panel_view: "live" | "decisions" | "hits" | "rbi"
    """
    canvas.Clear()
    _draw_divider(canvas)
    _render_baseball_left_panel(canvas, game)

    state = game.get("state", "pre")
    if state == "in":
        _render_baseball_right_live(canvas, game, details)
    else:
        _render_baseball_right_post(canvas, game, details, panel_view)


def render_baseball_overview(canvas, game_a: dict, game_b: dict | None) -> None:
    """Split-screen baseball overview: two games side by side."""
    canvas.Clear()
    for y in range(MATRIX_H):
        canvas.SetPixel(_OVR_DIV_X, y, 35, 35, 35)
    _render_mlb_overview_panel(canvas, game_a, _OVR_LEFT_X, _OVR_LEFT_W)
    if game_b:
        _render_mlb_overview_panel(canvas, game_b, _OVR_RIGHT_X, _OVR_RIGHT_W)


# ── Hockey (NHL) ───────────────────────────────────────────────────────────────
#
# Focus layout (64×32):
#   Left panel (x=0..27):  away / home score rows; status zone y=20..31
#                           period label + clock (e.g. "P2 14:23")
#   Divider (x=28):         dim vertical line
#   Right panel (x=29..63) cycles 6 views every PANEL_CYCLE seconds:
#     "stats"    — SOG / HIT / BLK comparison (away left · label centre · home right)
#     "goals"    — goal scorers in order (name + period)
#     "assists" / "hits" — top players by that stat (name + value)
#     "scoring" / "penalties" — game events (name + detail)
#
# Overview layout: same structure as NBA overview (period + clock in info strip).


def _nhl_period_label(period: int) -> str:
    if period <= 3:
        return f"P{period}"
    if period == 4:
        return "OT"
    return "SO"


def _draw_pp_marker(canvas, game: dict, side: str, baseline_y: int) -> None:
    """Draw a yellow 'PP' on a team's score row, just left of its score.

    The score is right-aligned to the panel edge, so the marker sits in the gap
    between the team abbreviation and the score. If that gap is too tight (long
    abbreviation + 2-digit score), the marker is skipped rather than overlapping
    either one.
    """
    yellow = _color(255, 220, 0)
    score = str(game.get(f"{side}_score", 0))
    abbr = str(game.get(f"{side}_team", "???"))[:4]

    score_x = (LEFT_W - 1) - len(score) * _CW + 1  # mirrors header's right-align
    pp_w = 2 * _CW  # "PP" = 8px
    pp_x = score_x - pp_w - 1  # 1px gap before the score
    abbr_end = 1 + len(abbr) * _CW  # abbr starts at x=1 in the header

    if pp_x < abbr_end:
        return  # no room between abbreviation and score
    _draw_text(canvas, "PP", pp_x, baseline_y, yellow)


def _render_hockey_left_panel(canvas, game: dict, details: dict | None = None) -> None:
    state = _render_focus_left_header(canvas, game)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    status_detail = game.get("status_detail", "")
    yellow = _color(255, 220, 0)
    gray = _color(160, 160, 160)

    if state == "in":
        p_label = _nhl_period_label(period)
        # The shootout has no running clock, so show just "SO".
        full_status = f"{p_label} {clock}" if clock and period < 5 else p_label
        while len(full_status) * _CW > LEFT_W and " " in full_status:
            full_status = full_status.rsplit(" ", 1)[0]
        if not _draw_league_phase(canvas, game, 28):
            _draw_text(
                canvas, full_status, _center_x(full_status, 0, LEFT_W), 28, yellow
            )

        # Power play indicator — "PP" in yellow on the PP team's score row,
        # tucked just left of the (right-aligned) score instead of floating in
        # the middle of the status zone.
        d = details or {}
        if d.get("away", {}).get("on_power_play"):
            _draw_pp_marker(canvas, game, "away", 7)
        elif d.get("home", {}).get("on_power_play"):
            _draw_pp_marker(canvas, game, "home", 17)
    elif state == "post":
        _draw_focus_status(canvas, game, "Final", gray)
    else:
        st = (_format_game_time(game.get("game_date", "")) or status_detail or "Soon")[
            :7
        ]
        _draw_focus_status(canvas, game, st, gray)


def _draw_shootout_dot(canvas, x: int, y: int, state: str, col) -> None:
    """3x3 marker with its top-left at (x, y).

    state: "goal" = filled team color, "miss" = X in team color,
    "pending" = dim hollow square (a shot still to come in the first 3 rounds).
    """
    if state == "goal":
        pixels = [(i, j) for i in range(3) for j in range(3)]
    elif state == "miss":
        pixels = [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)]
    else:
        col = _color(50, 50, 50)
        pixels = [(i, j) for i in range(3) for j in range(3) if (i, j) != (1, 1)]
    r, g, b = (col.red, col.green, col.blue) if hasattr(col, "red") else col
    for i, j in pixels:
        canvas.SetPixel(x + i, y + j, r, g, b)


def _render_hockey_right_shootout(canvas, game: dict, details: dict) -> None:
    """Right panel during a shootout — one row of shot markers per team.

    y=6      "SHOOTOUT" header, y=7 separator
    y=14/22  team abbreviation, then up to 5 markers: filled = scored,
             X = missed, hollow = shot still to come (min 3 per team)
    y=30     last shooter's name (team color) + green G (scored) / red X
    """
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    white = _color(210, 210, 210)

    _draw_text(canvas, "SHOOTOUT", _center_x("SHOOTOUT", RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    so = details.get("shootout") or {}
    max_dots = 5
    dot_x0 = RIGHT_X + 3 * _CW + 3
    for side, col, y in (("away", away_col, 14), ("home", home_col, 22)):
        abbr = str(game.get(f"{side}_team", "???"))[:3]
        _draw_text(canvas, abbr, RIGHT_X + 1, y, col)
        shots = list(so.get(side, []))[-max_dots:]
        slots = max(3, len(shots))
        for i in range(slots):
            if i < len(shots):
                state = "goal" if shots[i] else "miss"
            else:
                state = "pending"
            _draw_shootout_dot(canvas, dot_x0 + i * 4, y - 5, state, col)

    last = so.get("last")
    if last:
        side = last.get("side", "away")
        col = away_col if side == "away" else home_col
        mark, mark_col = (
            ("G", _color(0, 255, 0)) if last.get("scored") else ("X", _color(255, 0, 0))
        )
        mark_x = MATRIX_W - _CW
        _draw_player_name(
            canvas, last.get("name", ""), RIGHT_X + 1, 30, col, max_x=mark_x - 1
        )
        _draw_text(canvas, mark, mark_x, 30, mark_col)


def _render_hockey_right_stats(canvas, game: dict, details: dict | None) -> None:
    """Right panel — shots / hits / blocks comparison.

    Layout per row (y=12, 20, 28):
      away value  left-aligned  x=30
      label       centred       in right panel
      home value  right-aligned x=63
    """
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    gray = _color(100, 100, 100)
    white = _color(210, 210, 210)

    # Header + separator — matches the other hockey right-panel views.
    _draw_text(canvas, "STATS", _center_x("STATS", RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    d = details or {}
    away_s = d.get("away", {}).get("stats", {})
    home_s = d.get("home", {}).get("stats", {})

    for label, key, y in [
        ("SOG", "shots", 14),
        ("HIT", "hits", 22),
        ("BLK", "blocks", 30),
    ]:
        aval = str(away_s.get(key, 0))
        hval = str(home_s.get(key, 0))
        _draw_text(canvas, aval, RIGHT_X + 1, y, away_col)
        _draw_text(canvas, label, _center_x(label, RIGHT_X, RIGHT_W), y, gray)
        _draw_text(canvas, hval, MATRIX_W - len(hval) * _CW, y, home_col)


def _all_skaters(details: dict) -> list[dict]:
    """All skaters from both teams, tagged with 'side'."""
    players: list[dict] = []
    for side in ("away", "home"):
        for p in details.get(side, {}).get("skaters", []):
            players.append({**p, "side": side})
    return players


# Maps NHL leader-board view key → (header label, skater stat key).
# Mirrors baseball's hits/rbi board: compacted player name + stat total.
_NHL_LEADER_VIEWS: dict[str, tuple[str, str]] = {
    "goals": ("GOALS", "goals"),
    "assists": ("ASSISTS", "assists"),
    "hits": ("HITS", "hits"),
}


def _render_hockey_right_leaders(
    canvas, game: dict, details: dict | None, header: str, stat_key: str
) -> None:
    """Right panel — top skaters for one stat, baseball-leaderboard style.

    Layout (x=29..63):
      y=5          header, centred
      y=7          separator
      y=14,21,28   top 3 skaters: '{F}.{Lll}' name (team color) left,
                   stat total right-aligned (white)
    Players with a zero total are skipped so the board only shows real
    contributors (e.g. no 0-goal scorers under GOALS).
    """
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    white = _color(210, 210, 210)
    gray = _color(100, 100, 100)

    _draw_text(canvas, header, _center_x(header, RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    if not details:
        _draw_text(canvas, "No Data", _center_x("No Data", RIGHT_X, RIGHT_W), 20, gray)
        return

    leaders = [p for p in _all_skaters(details) if p.get(stat_key, 0) > 0]
    leaders.sort(key=lambda p: p.get(stat_key, 0), reverse=True)
    leaders = leaders[:3]

    if not leaders:
        _draw_text(canvas, "None", _center_x("None", RIGHT_X, RIGHT_W), 20, gray)
        return

    for player, y in zip(leaders, [14, 21, 28]):
        col = away_col if player.get("side") == "away" else home_col
        val = str(player.get(stat_key, 0))
        val_x = MATRIX_W - len(val) * _CW
        _draw_player_name(
            canvas, player.get("name", ""), RIGHT_X + 1, y, col, max_x=val_x - 1
        )
        _draw_text(canvas, val, val_x, y, white)


def _render_hockey_right_event_list(
    canvas,
    game: dict,
    details: dict | None,
    header: str,
    key: str,
    empty_label: str,
) -> None:
    """Right panel — chronological event list (scoring or penalties).

    Each row: '{F}.{Lll}' player name (team color) left + period right (gray).
    Most recent first; paginates 4 per page every 15 s when there are more.
    Shared by the scoring and penalties views — they differ only in which
    details list they read.
    """
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    white = _color(210, 210, 210)
    gray = _color(100, 100, 100)

    _draw_text(canvas, header, _center_x(header, RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    # Reverse so the most recent event is first.
    events = list(reversed((details or {}).get(key, [])))

    if not events:
        _draw_text(
            canvas, empty_label, _center_x(empty_label, RIGHT_X, RIGHT_W), 20, gray
        )
        return

    pages = (len(events) - 1) // 4 + 1
    page = _page(pages)
    page_events = events[page * 4 : page * 4 + 4]

    for ev, y in zip(page_events, [13, 19, 25, 31]):
        period = ev.get("period", 0)
        p_label = _nhl_period_label(period) if period else "?"
        col = away_col if ev.get("side") == "away" else home_col
        label_x = MATRIX_W - len(p_label) * _CW
        _draw_player_name(
            canvas, ev.get("name", ""), RIGHT_X + 1, y, col, max_x=label_x - 1
        )
        _draw_text(canvas, p_label, label_x, y, gray)


def render_hockey_game(
    canvas, game: dict, details: dict | None, panel_view: str
) -> None:
    """Render a full hockey focus frame.

    panel_view: "stats" (SOG/HIT/BLK team compare) | "goals"/"assists"/"hits"
    (skater leader boards) | "scoring" (goals in order) | "penalties".
    """
    canvas.Clear()
    _draw_divider(canvas)
    _render_hockey_left_panel(canvas, game, details)
    if game.get("state") == "in" and (details or {}).get("shootout"):
        # Shootout in progress: pin the right panel to the shootout tracker.
        _render_hockey_right_shootout(canvas, game, details)
    elif panel_view in _NHL_LEADER_VIEWS:
        header, stat_key = _NHL_LEADER_VIEWS[panel_view]
        _render_hockey_right_leaders(canvas, game, details, header, stat_key)
    elif panel_view == "scoring":
        _render_hockey_right_event_list(
            canvas, game, details, "SCORING", "scoring", "No Goals"
        )
    elif panel_view == "penalties":
        _render_hockey_right_event_list(
            canvas, game, details, "PENALTY", "penalties", "No Pens"
        )
    else:  # "stats" or fallback
        _render_hockey_right_stats(canvas, game, details)


def _render_hockey_overview_panel(canvas, game: dict, x0: int, w: int) -> None:
    state, x1 = _render_overview_panel_base(canvas, game, x0, w)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    status_detail = game.get("status_detail", "")
    yellow = _color(255, 220, 0)
    gray = _color(140, 140, 140)

    if state == "in":
        p = _nhl_period_label(period)
        st = f"{p} {clock}" if clock else p
        while len(st) * _CW > w - 2 and " " in st:
            st = st.rsplit(" ", 1)[0]
        _draw_text(canvas, st, x0 + max(0, (w - len(st) * _CW) // 2), 28, yellow)
    elif state == "post":
        _draw_overview_status(canvas, game, "Final", x0, w, gray)
    else:
        st = (_format_game_time(game.get("game_date", "")) or status_detail or "Soon")[
            :7
        ]
        _draw_overview_status(canvas, game, st, x0, w, gray)


def render_hockey_overview(canvas, game_a: dict, game_b: dict | None) -> None:
    """Split-screen NHL overview: two games side by side."""
    canvas.Clear()
    for y in range(MATRIX_H):
        canvas.SetPixel(_OVR_DIV_X, y, 35, 35, 35)
    _render_hockey_overview_panel(canvas, game_a, _OVR_LEFT_X, _OVR_LEFT_W)
    if game_b:
        _render_hockey_overview_panel(canvas, game_b, _OVR_RIGHT_X, _OVR_RIGHT_W)


# ── Soccer ─────────────────────────────────────────────────────────────────────
#
# Focus layout (64×32):
#   Left panel (x=0..27):  away / home score rows; status zone y=20..31
#                           match time / "Final" / kickoff time
#   Divider (x=28):         dim vertical line
#   Right panel (x=29..63) cycles between:
#     "stats" — possession / shots / SOG comparison
#     "goals" — goal scorers with minute
#
# Overview layout: same structure as other sports.


def _soccer_period_label(period: int, clock: str, state: str) -> str:
    """Return a compact match time string for the left panel."""
    if state == "post":
        return "Final"
    if state == "pre":
        return ""
    if period == 1:
        return f"1H {clock}" if clock else "1H"
    if period == 2:
        return f"2H {clock}" if clock else "2H"
    if period >= 3:
        return f"ET {clock}" if clock else "ET"
    return clock or ""


def _render_soccer_left_panel(canvas, game: dict) -> None:
    state = _render_focus_left_header(canvas, game)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    status_detail = game.get("status_detail", "")
    yellow = _color(255, 220, 0)
    gray = _color(160, 160, 160)

    if state == "in":
        label = _soccer_period_label(period, clock, state)
        while len(label) * _CW > LEFT_W and " " in label:
            label = label.rsplit(" ", 1)[0]
        if not _draw_league_phase(canvas, game, 28):
            _draw_text(canvas, label, _center_x(label, 0, LEFT_W), 28, yellow)
    elif state == "post":
        _draw_focus_status(canvas, game, "Final", gray)
    else:
        st = (_format_game_time(game.get("game_date", "")) or status_detail or "Soon")[
            :7
        ]
        _draw_focus_status(canvas, game, st, gray)


def _render_soccer_right_stats(canvas, game: dict, details: dict | None) -> None:
    """Right panel — yellow cards / red cards / shots comparison."""
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    yellow = _color(255, 220, 0)
    red = _color(220, 40, 0)
    gray = _color(100, 100, 100)
    white = _color(210, 210, 210)

    _draw_text(canvas, "Stats", _center_x("Stats", RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    d = details or {}
    away_s = d.get("away", {}).get("stats", {})
    home_s = d.get("home", {}).get("stats", {})

    rows = [
        ("YC", "yellows", yellow),
        ("RC", "reds", red),
        ("SHT", "shots", gray),
    ]

    for label, key, label_col, y in [
        (r[0], r[1], r[2], 14 + i * 8) for i, r in enumerate(rows)
    ]:
        aval = str(away_s.get(key, "0"))[:4]
        hval = str(home_s.get(key, "0"))[:4]
        _draw_text(canvas, aval, RIGHT_X + 1, y, away_col)
        _draw_text(canvas, label, _center_x(label, RIGHT_X, RIGHT_W), y, label_col)
        _draw_text(canvas, hval, MATRIX_W - len(hval) * _CW, y, home_col)


def _render_soccer_right_goals(canvas, game: dict, details: dict | None) -> None:
    """Right panel — goal scorers with minute."""
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    white = _color(210, 210, 210)
    gray = _color(100, 100, 100)

    _draw_text(canvas, "Goals", _center_x("Goals", RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    goals = (details or {}).get("goals", [])

    if not goals:
        _draw_text(
            canvas, "No Goals", _center_x("No Goals", RIGHT_X, RIGHT_W), 16, gray
        )
        return

    # Show up to 4 goals, paginate if more
    if len(goals) > 4:
        page = _page((len(goals) - 1) // 4 + 1)
        page_goals = goals[page * 4 : page * 4 + 4]
    else:
        page_goals = goals[:4]

    for goal, y in zip(page_goals, [13, 19, 25, 31]):
        scorer = goal.get("scorer", "?")[:6]
        # Just the minute number, 2 digits max (e.g. "21" not "21'")
        t = goal.get("time", "").replace("'", "").strip()[:2]
        side = goal.get("side", "away")
        col = away_col if side == "away" else home_col
        _draw_text(canvas, scorer, RIGHT_X + 1, y, col)
        _draw_text(canvas, t, MATRIX_W - len(t) * _CW, y, gray)


def render_soccer_game(
    canvas, game: dict, details: dict | None, panel_view: str
) -> None:
    """Render a full soccer focus frame."""
    canvas.Clear()
    _draw_divider(canvas)
    _render_soccer_left_panel(canvas, game)
    if panel_view == "goals":
        _render_soccer_right_goals(canvas, game, details)
    else:  # "stats" or fallback
        _render_soccer_right_stats(canvas, game, details)


def _render_soccer_overview_panel(canvas, game: dict, x0: int, w: int) -> None:
    state, x1 = _render_overview_panel_base(canvas, game, x0, w)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    status_detail = game.get("status_detail", "")
    yellow = _color(255, 220, 0)
    gray = _color(140, 140, 140)

    if state == "in":
        label = _soccer_period_label(period, clock, state)
        while len(label) * _CW > w - 2 and " " in label:
            label = label.rsplit(" ", 1)[0]
        _draw_text(canvas, label, x0 + max(0, (w - len(label) * _CW) // 2), 28, yellow)
    elif state == "post":
        _draw_overview_status(canvas, game, "Final", x0, w, gray)
    else:
        st = (_format_game_time(game.get("game_date", "")) or status_detail or "Soon")[
            :7
        ]
        _draw_overview_status(canvas, game, st, x0, w, gray)


def render_soccer_overview(canvas, game_a: dict, game_b: dict | None) -> None:
    """Split-screen soccer overview: two games side by side."""
    canvas.Clear()
    for y in range(MATRIX_H):
        canvas.SetPixel(_OVR_DIV_X, y, 35, 35, 35)
    _render_soccer_overview_panel(canvas, game_a, _OVR_LEFT_X, _OVR_LEFT_W)
    if game_b:
        _render_soccer_overview_panel(canvas, game_b, _OVR_RIGHT_X, _OVR_RIGHT_W)


# ── Football (NFL / NCAAF) ─────────────────────────────────────────────────────
#
# League-agnostic: every football league (NFL, NCAA, …) renders through these
# functions — the data contract is identical, only the league slug differs.
#
# Focus layout (64×32):
#   Left panel (x=0..27):  away / home score rows — a small football is drawn
#                            beside the abbreviation of the team with the ball;
#                            status zone y=20..31
#                            LIVE:  quarter label (left) + clock (right) @ y=25
#                                   situation centred @ y=31, alternating every
#                                   5s between down & distance ("1st&13") and
#                                   the ball spot ("DEN 25") — drawn in the
#                                   possessing team's color, red in the red zone
#                            POST:  date above "Final" / "Fin OT"
#                            PRE:   date above kickoff time
#   Divider (x=28):         dim vertical line
#   Right panel (x=29..63) cycles every PANEL_CYCLE seconds:
#     "stats"   — YD / PS / RS / TO comparison (away left · label centre ·
#                 home right)
#     "scoring" — scoring plays, most recent first (team · TD/FG · quarter)
#     "pass"    — passing leaders, away above home (name + yards/TD)
#     "rush"    — rushing leaders
#     "recv"    — receiving leaders
#
# Overview layout: possession football in the team rows (red in the red zone),
#   info strip carries quarter + clock on one row (y=28). The 11px strip cannot
#   fit a second text row without clipping descenders, so down & distance and
#   the ball spot stay in focus mode.

# Right-panel column anchors (panel spans x=29..63, 35px). Football uses the
# full width — there is no possession column here, the football icon in the
# team row carries possession.
_FB_COL_L = RIGHT_X  # left column: away value / team abbreviation
_FB_COL_M = RIGHT_X + 15  # middle column: scoring play type
_FB_RIGHT_EDGE = MATRIX_W  # right-aligned text ends at x=63

# Right-panel team comparison rows — 2-char labels keep 3-digit values legible.
_FOOTBALL_STAT_ROWS: tuple[tuple[str, str], ...] = (
    ("YD", "yards"),
    ("PS", "pass_yards"),
    ("RS", "rush_yards"),
    ("TO", "turnovers"),
)

# panel_view → (header, details leaders key)
_FOOTBALL_LEADER_VIEWS: dict[str, tuple[str, str]] = {
    "pass": ("PASSING", "passing"),
    "rush": ("RUSHING", "rushing"),
    "recv": ("RECV", "receiving"),
}

_RED_ZONE_RGB = (255, 40, 0)

# Possession football — 5×3 filled ellipse drawn beside the team abbreviation.
# Leather brown, bright enough to read against a team-color background (which
# is normalized to _BG_PEAK); turns _RED_ZONE_RGB inside the red zone.
_FB_ICON_W = 5
_FB_ICON_H = 3
_FB_ICON_RGB = (205, 120, 45)

# Team-row bounds (y_top, y_bottom) for each layout, used to centre the icon.
_FB_FOCUS_ROWS = {"away": (0, 9), "home": (10, 19)}
_FB_OVERVIEW_ROWS = {"away": (0, 9), "home": (11, 20)}


def _draw_football_icon(canvas, x0: int, y0: int, rgb=_FB_ICON_RGB) -> None:
    """Draw a 5×3 filled football with its top-left corner at (x0, y0).

    .###.
    #####
    .###.
    """
    r, g, b = rgb
    for x in range(x0 + 1, x0 + _FB_ICON_W - 1):
        canvas.SetPixel(x, y0, r, g, b)
        canvas.SetPixel(x, y0 + 2, r, g, b)
    for x in range(x0, x0 + _FB_ICON_W):
        canvas.SetPixel(x, y0 + 1, r, g, b)


def _draw_football_possession(
    canvas, game: dict, x0: int, x1: int, rows: dict, abbr_max: int
) -> None:
    """Mark the team with the ball: a football right of its abbreviation.

    Skipped when the row is too tight to fit the icon between the abbreviation
    and the score (only happens with 4-char abbreviations, i.e. some college
    teams) — the down & distance color still carries possession in that case.
    """
    side = game.get("possession")
    if side not in ("home", "away") or game.get("state") != "in":
        return

    abbr = str(game.get(f"{side}_team", ""))[:abbr_max]
    score = str(game.get(f"{side}_score", 0))
    icon_x = x0 + 1 + len(abbr) * _CW + 1  # 1px gap after the abbreviation
    icon_limit = x1 - len(score) * _CW  # stay clear of the right-aligned score
    if icon_x + _FB_ICON_W - 1 > icon_limit:
        return

    top, bottom = rows[side]
    icon_y = top + (bottom - top + 1 - _FB_ICON_H) // 2
    # Red in the red zone — the only situation cue the overview has room for
    rgb = _RED_ZONE_RGB if game.get("is_red_zone") else _FB_ICON_RGB
    _draw_football_icon(canvas, icon_x, icon_y, rgb)


def _football_period_label(period: int) -> str:
    """Q1–Q4, then OT / OT2 / OT3 …"""
    if period <= 1:
        return "Q1"
    if period <= 4:
        return f"Q{period}"
    if period == 5:
        return "OT"
    return f"OT{period - 4}"


def _football_period_compact(period: int) -> str:
    """2-char period label ('O2' for OT2) so it always fits beside a clock."""
    label = _football_period_label(period)
    return label if len(label) <= 2 else label.replace("OT", "O", 1)


_FB_ORDINALS = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
_FB_SITUATION_CYCLE = 5  # seconds per situation view


def _football_down_distance(game: dict) -> str:
    """Down & distance, e.g. '1st&13' or '1st&G'. Empty between plays.

    No spaces around the '&': the status row is 28px, and the 4x6 font is fixed
    width, so '1st & 13' (8 chars = 32px) would not fit — '1st&13' (24px) does.
    """
    down = game.get("down") or 0
    if not down:
        return ""
    label = _FB_ORDINALS.get(down, str(down))
    distance = game.get("distance") or 0
    return f"{label}&{distance}" if distance else f"{label}&G"


def _football_ball_spot(game: dict) -> str:
    """Where the ball is, e.g. 'DEN 25' (ESPN's possessionText)."""
    return (game.get("yard_line_text") or "").strip()


def _football_situation_text(game: dict, max_chars: int) -> str:
    """Down & distance and ball spot, alternating every _FB_SITUATION_CYCLE s.

    '1st&13 DEN 25' is 13 chars and never fits a 7-char row, so the two take
    turns. If only one is available it stays put instead of blinking.
    """
    down_distance = _football_down_distance(game)
    spot = _football_ball_spot(game)
    if down_distance and spot:
        show_spot = (int(time.time()) // _FB_SITUATION_CYCLE) % 2 == 1
        text = spot if show_spot else down_distance
    else:
        text = down_distance or spot
    return text[:max_chars]


def _football_situation_color(game: dict):
    """Color for the down & distance text: red zone red, else possession color."""
    if game.get("is_red_zone"):
        return _color(*_RED_ZONE_RGB)
    possession = game.get("possession")
    if possession in ("home", "away"):
        return _team_text_color(game, possession)
    return _color(160, 160, 160)


def _is_halftime(game: dict) -> bool:
    return "half" in (game.get("status_detail") or "").lower()


def _render_football_left_panel(canvas, game: dict) -> None:
    state = _render_focus_left_header(canvas, game)
    _draw_football_possession(canvas, game, 0, LEFT_W - 1, _FB_FOCUS_ROWS, 4)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    yellow = _color(255, 220, 0)
    gray = _color(160, 160, 160)

    if state == "in":
        if _draw_league_phase(canvas, game, 25):
            pass  # league name on the period/clock row; situation row stays
        elif _is_halftime(game):
            _draw_text(canvas, "HALF", _center_x("HALF", 0, LEFT_W), 25, yellow)
        elif clock:
            # Quarter left, clock right. A 2-digit-minute clock ("15:00") plus
            # the label fills all 28px, leaving no word gap, so the two are
            # separated by color instead: quarter dim white, clock live yellow.
            label = _football_period_compact(period)
            _draw_text(canvas, label, 0, 25, _color(190, 190, 190))
            _draw_text(canvas, clock, LEFT_W - len(clock) * _CW, 25, yellow)
        else:
            label = _football_period_label(period)
            _draw_text(canvas, label, _center_x(label, 0, LEFT_W), 25, yellow)

        situation = _football_situation_text(game, LEFT_W // _CW)
        if situation:
            _draw_text(
                canvas,
                situation,
                _center_x(situation, 0, LEFT_W),
                31,
                _football_situation_color(game),
            )
    elif state == "post":
        label = "Final" if period <= 4 else "Fin OT"
        _draw_focus_status(canvas, game, label, gray)
    else:
        st = (
            _format_game_time(game.get("game_date", ""))
            or game.get("status_detail", "")
            or "Soon"
        )[:7]
        _draw_focus_status(canvas, game, st, gray)


def _render_football_right_stats(canvas, game: dict, details: dict | None) -> None:
    """Right panel — team comparison rows at y=9/16/23/30."""
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    gray = _color(100, 100, 100)

    d = details or {}
    away_s = d.get("away", {}).get("stats", {})
    home_s = d.get("home", {}).get("stats", {})
    if not away_s and not home_s:
        _draw_text(canvas, "No Data", _center_x("No Data", RIGHT_X, RIGHT_W), 20, gray)
        return

    # away value | label | home value — anchored to the panel edges so 3-digit
    # yardage keeps a gap either side of the label.
    for (label, key), y in zip(_FOOTBALL_STAT_ROWS, [9, 16, 23, 30]):
        aval = str(away_s.get(key, "0"))[:3]
        hval = str(home_s.get(key, "0"))[:3]
        _draw_text(canvas, aval, _FB_COL_L, y, away_col)
        _draw_text(canvas, label, _center_x(label, RIGHT_X, RIGHT_W), y, gray)
        _draw_text(canvas, hval, _FB_RIGHT_EDGE - len(hval) * _CW, y, home_col)


def _render_football_right_scoring(canvas, game: dict, details: dict | None) -> None:
    """Right panel — scoring plays, most recent first, 4 per page."""
    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    white = _color(210, 210, 210)
    gray = _color(100, 100, 100)

    _draw_text(canvas, "SCORING", _center_x("SCORING", RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    plays = list(reversed((details or {}).get("scoring", [])))
    if not plays:
        _draw_text(
            canvas, "No Score", _center_x("No Score", RIGHT_X, RIGHT_W), 20, gray
        )
        return

    pages = (len(plays) - 1) // 4 + 1
    page = _page(pages)
    page_plays = plays[page * 4 : page * 4 + 4]

    # team | play type | quarter — fixed columns so nothing runs together
    # ("DET TD Q1"). The compact period label keeps the last column at 2 chars.
    for play, y in zip(page_plays, [13, 19, 25, 31]):
        abbr = str(play.get("team", ""))[:3]
        kind = str(play.get("type", ""))[:2]
        period = play.get("period", 0)
        p_label = _football_period_compact(period) if period else "?"
        col = away_col if play.get("side") == "away" else home_col

        _draw_text(canvas, abbr, _FB_COL_L, y, col)
        _draw_text(canvas, kind, _FB_COL_M, y, white)
        _draw_text(canvas, p_label, _FB_RIGHT_EDGE - len(p_label) * _CW, y, gray)


def _football_leader_value(leader: dict) -> str:
    """Compact leader line, e.g. '128 2TD' or '56yd'."""
    yards = leader.get("yards", 0)
    tds = leader.get("touchdowns", 0)
    return f"{yards} {tds}TD" if tds else f"{yards}yd"


_FB_NAME_MAX = 8  # 8 chars × 4px = 32px, fits the 35px right panel


def _fit_name(name: str, max_chars: int = _FB_NAME_MAX) -> str:
    """Trim a surname to fit, dropping leading parts before truncating.

    'St. Brown' → 'Brown' (not 'St. Brow'); 'Higginbotham' → 'Higginbo'.
    """
    name = (name or "").strip()
    while len(name) > max_chars and " " in name:
        name = name.split(" ", 1)[1]
    return name[:max_chars]


def _render_football_right_leader(
    canvas, game: dict, details: dict | None, header: str, key: str
) -> None:
    """Right panel — one stat leader per team: name above, yards/TD below."""
    white = _color(210, 210, 210)
    gray = _color(100, 100, 100)

    _draw_text(canvas, header, _center_x(header, RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    d = details or {}
    if not d:
        _draw_text(canvas, "No Data", _center_x("No Data", RIGHT_X, RIGHT_W), 20, gray)
        return

    for side, name_y, val_y in (("away", 13, 19), ("home", 25, 31)):
        leader = d.get(side, {}).get("leaders", {}).get(key) or {}
        col = _team_text_color(game, side)
        name = _fit_name(leader.get("name") or game.get(f"{side}_team", ""))
        _draw_text(canvas, name, RIGHT_X + 1, name_y, col)
        value = _football_leader_value(leader) if leader else "-"
        _draw_text(canvas, value, RIGHT_X + 1, val_y, white if leader else gray)


def render_football_game(
    canvas, game: dict, details: dict | None, panel_view: str
) -> None:
    """Render a full football focus frame (NFL, NCAAF, …)."""
    canvas.Clear()
    _draw_divider(canvas)
    _render_football_left_panel(canvas, game)

    if panel_view == "scoring":
        _render_football_right_scoring(canvas, game, details)
    elif panel_view in _FOOTBALL_LEADER_VIEWS:
        header, key = _FOOTBALL_LEADER_VIEWS[panel_view]
        _render_football_right_leader(canvas, game, details, header, key)
    else:  # "stats" or fallback
        _render_football_right_stats(canvas, game, details)


def _render_football_overview_panel(canvas, game: dict, x0: int, w: int) -> None:
    state, x1 = _render_overview_panel_base(canvas, game, x0, w)
    _draw_football_possession(canvas, game, x0, x1, _FB_OVERVIEW_ROWS, 3)
    period = game.get("period", 0)
    clock = game.get("clock", "")
    yellow = _color(255, 220, 0)
    gray = _color(140, 140, 140)

    if state == "in":
        # Single row at y=28, like the other sports' overviews. The strip is
        # only 11px (y=21..31) so a second text row would overlap: 'Q' has a
        # descender, and the row below would clip its tail into an 'O'.
        # Possession lives in the football icon, situation detail in focus mode.
        if _is_halftime(game):
            _draw_text(canvas, "HALF", x0 + max(0, (w - 4 * _CW) // 2), 28, yellow)
        else:
            label = _football_period_compact(period)
            _draw_text(canvas, label, x0 + 1, 28, yellow)
            # +1 for the left inset — keep the clock clear of the label
            if clock and (len(label) + len(clock)) * _CW + 1 <= w:
                _draw_text(canvas, clock, x1 - len(clock) * _CW + 1, 28, yellow)
    elif state == "post":
        _draw_overview_status(canvas, game, "Final", x0, w, gray)
    else:
        st = (
            _format_game_time(game.get("game_date", ""))
            or game.get("status_detail", "")
            or "Soon"
        )[:7]
        _draw_overview_status(canvas, game, st, x0, w, gray)


def render_football_overview(canvas, game_a: dict, game_b: dict | None) -> None:
    """Split-screen football overview: two games side by side."""
    canvas.Clear()
    for y in range(MATRIX_H):
        canvas.SetPixel(_OVR_DIV_X, y, 35, 35, 35)
    _render_football_overview_panel(canvas, game_a, _OVR_LEFT_X, _OVR_LEFT_W)
    if game_b:
        _render_football_overview_panel(canvas, game_b, _OVR_RIGHT_X, _OVR_RIGHT_W)


# ── Favourites overview (mixed leagues) ──────────────────────────────────────
#
# The favourites feed pairs one team's games (last + live/next) side by side,
# and the two games may be from different leagues, so each panel is drawn by its
# own sport's overview-panel renderer rather than a single shared one.
#
# Each panel's info strip alternates the date with the result or kickoff time.

# sport key → overview-panel renderer. Mirrors _SPORT_CONFIG in main.py; the
# favourites feed tags each game with its sport so we can pick the right one.
_SPORT_OVERVIEW_PANEL = {
    "mlb": _render_mlb_overview_panel,
    "nba": _render_nba_overview_panel,
    "wnba": _render_nba_overview_panel,
    "nhl": _render_hockey_overview_panel,
    "pwhl": _render_hockey_overview_panel,
    "nfl": _render_football_overview_panel,
    "ncaaf": _render_football_overview_panel,
    "nwsl": _render_soccer_overview_panel,
    "epl": _render_soccer_overview_panel,
    "laliga": _render_soccer_overview_panel,
    "bundesliga": _render_soccer_overview_panel,
}

# sport key → focus LEFT-panel renderer (team score rows + status/date). Used by
# render_favorites_upcoming_focus so an upcoming favourite reads like any other
# focus frame. Each takes (canvas, game); hockey's extra details arg defaults.
_SPORT_FOCUS_LEFT = {
    "mlb": _render_baseball_left_panel,
    "nba": _render_left_panel,
    "wnba": _render_left_panel,
    "nhl": _render_hockey_left_panel,
    "pwhl": _render_hockey_left_panel,
    "nfl": _render_football_left_panel,
    "ncaaf": _render_football_left_panel,
    "nwsl": _render_soccer_left_panel,
    "epl": _render_soccer_left_panel,
    "laliga": _render_soccer_left_panel,
    "bundesliga": _render_soccer_left_panel,
}


def _draw_overview_upcoming_records(canvas, game: dict, x0: int, w: int) -> None:
    """Right-align each team's record on its score row for an upcoming game.

    An upcoming game draws no score (the base panel hides it for ``pre``), so
    the right side of each team row is free — put the win-loss record there
    (away row baseline y=7, home row baseline y=18, matching
    _render_overview_panel_base). Each record is drawn in the SAME color that
    row's score would use (via _away_text_color / _home_text_color), so the
    record follows its team's colors just like a score does. Omitted per-side
    when the record is missing, so a failed lookup shows nothing, not '0-0'.
    """
    x1 = x0 + w - 1
    away_bg = _resolve_away_bg(game)
    row_colors = {
        "away_record": (7, _away_text_color(game, away_bg)),
        "home_record": (18, _home_text_color(game)),
    }
    for key, (baseline, col) in row_colors.items():
        rec = str(game.get(key) or "").strip()
        if not rec:
            continue
        rec = rec[:5]  # e.g. '12-10' max for a 32px panel
        _draw_text(canvas, rec, x1 - len(rec) * _CW + 1, baseline, col)


def _render_favorites_panel(canvas, game: dict, x0: int, w: int) -> None:
    """Draw one favourites game in a panel, routed by its own sport.

    Falls back to the NBA panel for an untagged/unknown sport so a stray game
    still renders rather than blanking its half of the matrix.
    """
    panel = _SPORT_OVERVIEW_PANEL.get(game.get("sport", ""), _render_nba_overview_panel)
    panel(canvas, game, x0, w)
    # Upcoming games also get each team's record on the right of its row, where
    # the (hidden) score would be.
    if game.get("state", "pre") == "pre":
        _draw_overview_upcoming_records(canvas, game, x0, w)


def render_favorites_overview(canvas, game_a: dict, game_b: dict | None) -> None:
    """Split-screen favourites overview: one team's two games, mixed leagues.

    ``game_a`` is typically the team's last (final) game and ``game_b`` its
    current/next game, but each is drawn by its own league's panel renderer so
    any pairing renders correctly.
    """
    canvas.Clear()
    for y in range(MATRIX_H):
        canvas.SetPixel(_OVR_DIV_X, y, 35, 35, 35)
    _render_favorites_panel(canvas, game_a, _OVR_LEFT_X, _OVR_LEFT_W)
    if game_b:
        _render_favorites_panel(canvas, game_b, _OVR_RIGHT_X, _OVR_RIGHT_W)


def _leader_value_display(raw: str) -> str:
    """Compact a leader's displayValue to a number WITH its unit, panel-sized.

    ESPN packs several stats into one football value ("156/234, 1,328 YDS, 9
    TD, 6 INT") but a single number for others ("7"). On a ~35px panel we want
    the category's headline figure AND its unit so "245" reads as "245 YDS", not
    a bare number that could be carries. Strategy, no per-sport hardcoding:

      1. Split on commas into segments; drop thousands separators within numbers.
      2. Prefer a segment whose unit is YDS (yards is the point of every yardage
         category); else take the FIRST "<number> <UNIT>" segment (e.g. "3 TD").
      3. If no unit segment exists, return the first token ("3.5", "7") as-is.

    The result is capped so it fits the panel (unit kept when it does).
    """
    s = str(raw or "").strip()
    if not s:
        return ""
    # Segments like "1,328 YDS" -> normalise the embedded thousands comma.
    segments = [seg.strip() for seg in s.split(",")]
    merged: list[str] = []
    for seg in segments:
        # "1" then "328 YDS" came from splitting "1,328 YDS" — rejoin a bare
        # number segment with the next one.
        if merged and merged[-1].isdigit() and seg and seg[0].isdigit():
            merged[-1] = merged[-1] + seg
        else:
            merged.append(seg)

    def _is_num_unit(seg: str) -> bool:
        parts = seg.split()
        return len(parts) == 2 and parts[0].replace(".", "").isdigit()

    yds = next((seg for seg in merged if seg.upper().endswith("YDS")), None)
    if yds:
        return yds[:8]
    first_pair = next((seg for seg in merged if _is_num_unit(seg)), None)
    if first_pair:
        return first_pair[:8]
    return (s.split() or [""])[0].rstrip(",")[:8]


def _render_favorites_leaders_right(canvas, game: dict, panel_idx: int) -> None:
    """Right panel — one season-leader category for an UPCOMING favourites game.

    ``game["leaders"]`` is ``{"home":[...], "away":[...]}`` of
    ``{category,label,name,value}`` entries as ESPN provided them (see
    get_summary_leaders — whatever categories the sport returns, not a fixed
    list). We cycle ONE category per panel flip using ``panel_idx``, drawing the
    away leader above the home leader, each as 'LASTNAME  value' in that team's
    color — the same name+count language as the NFL leader panel.

    Category count is the max across the two teams (they usually match). When a
    team lacks the current category its row is left blank rather than faked.
    """
    leaders = game.get("leaders") or {}
    away = leaders.get("away") or []
    home = leaders.get("home") or []
    white = _color(210, 210, 210)
    gray = _color(100, 100, 100)

    n = max(len(away), len(home))
    if n == 0:
        _draw_text(canvas, "Season", _center_x("Season", RIGHT_X, RIGHT_W), 14, gray)
        _draw_text(canvas, "Leaders", _center_x("Leaders", RIGHT_X, RIGHT_W), 22, gray)
        return

    idx = panel_idx % n
    # Header: the category label (from whichever side has this index).
    label = ""
    for side in (away, home):
        if idx < len(side):
            label = side[idx].get("label", "") or side[idx].get("category", "")
            break
    label = label.upper()[:7]
    _draw_text(canvas, label, _center_x(label, RIGHT_X, RIGHT_W), 6, white)
    for x in range(RIGHT_X, MATRIX_W):
        canvas.SetPixel(x, 7, 40, 40, 40)

    def _draw_leader(entries: list, side_col, name_y: int, val_y: int) -> None:
        if idx >= len(entries):
            return
        e = entries[idx]
        name = _fit_name(e.get("name", ""))  # surname, trimmed to panel width
        value = _leader_value_display(e.get("value", ""))
        _draw_text(canvas, name, RIGHT_X + 1, name_y, side_col)
        _draw_text(canvas, value, RIGHT_X + 1, val_y, white)

    away_col = _team_text_color(game, "away")
    home_col = _team_text_color(game, "home")
    _draw_leader(away, away_col, 13, 19)
    _draw_leader(home, home_col, 25, 31)


def render_favorites_upcoming_focus(canvas, game: dict, panel_idx: int) -> None:
    """Full focus frame for an UPCOMING favourites game: team rows + leaders.

    Left panel is the game's own league left panel (team score rows + the
    kickoff date/time), so the matchup reads exactly like any other focus frame.
    Right panel shows the season leaders (see _render_favorites_leaders_right),
    cycling one category per panel flip. Used only for pre games that carry a
    ``leaders`` block; the loop falls back to the normal renderer otherwise.
    """
    canvas.Clear()
    _draw_divider(canvas)
    # Reuse the game's own league left panel so team rows + status match the
    # rest of the display. Route by sport; default to the NBA left panel.
    left = _SPORT_FOCUS_LEFT.get(game.get("sport", ""), _render_left_panel)
    left(canvas, game)
    _render_favorites_leaders_right(canvas, game, panel_idx)


# ── League leaders ───────────────────────────────────────────────────────────
#
# One board per screen (64×32, 4x6 font):
#   y=0..7   title bar, e.g. "NFL PASS TD", centred, white on dim blue
#   rows     "1 BURROW  CIN 32"  rank grey, name white, team dim, value yellow
# 4 rows sit on baselines 13/19/25/31, 3 rows on 15/23/31.

_LEADER_BAR = (0, 30, 110)
_LEADER_ROW_Y = {3: [15, 23, 31], 4: [13, 19, 25, 31]}


def _leader_title(title: str) -> str:
    """Drop the league prefix when the title is too wide ('TEAM RUNS '26')."""
    if len(title) * _CW > MATRIX_W and " " in title:
        title = title.split(" ", 1)[1]
    return title[: MATRIX_W // _CW]


def render_leaders(canvas, board: dict) -> None:
    canvas.Clear()
    _fill_rect(canvas, 0, 0, MATRIX_W - 1, 7, *_LEADER_BAR)
    title = _leader_title(board.get("title", ""))
    white = _color(255, 255, 255)
    _draw_text(canvas, title, _center_x(title, 0, MATRIX_W), 6, white)

    rows = board.get("rows") or []
    ys = _LEADER_ROW_Y[3 if len(rows) <= 3 else 4]
    grey = _color(110, 110, 110)
    dim = _color(120, 150, 200)
    yellow = _color(255, 200, 0)
    for row, y in zip(rows, ys):
        _draw_text(canvas, str(row.get("rank", ""))[:1], 0, y, grey)
        value = str(row.get("value", ""))[:6]
        value_x = MATRIX_W - len(value) * _CW
        _draw_text(canvas, value, value_x, y, yellow)
        name_end = value_x - 2
        team = str(row.get("team", ""))[:3]
        if team:
            team_x = name_end - len(team) * _CW
            _draw_text(canvas, team, team_x, y, dim)
            name_end = team_x - 2
        chars = max(0, (name_end - 6) // _CW)
        _draw_text(canvas, str(row.get("name", ""))[:chars], 6, y, white)
