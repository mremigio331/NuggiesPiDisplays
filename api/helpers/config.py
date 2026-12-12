import json
import shutil
from pathlib import Path
from filelock import FileLock

_API_DIR = Path(__file__).resolve().parents[1]
_SETTINGS_PATH = _API_DIR / "settings.json"
_DEFAULTS_PATH = _API_DIR / "settings.default.json"
_LOCK_PATH = Path(str(_SETTINGS_PATH) + ".lock")


def _ensure_settings() -> None:
    if not _SETTINGS_PATH.exists():
        shutil.copy(_DEFAULTS_PATH, _SETTINGS_PATH)


def read_settings() -> dict:
    _ensure_settings()
    with FileLock(_LOCK_PATH):
        with open(_SETTINGS_PATH) as f:
            return json.load(f)


def write_settings(data: dict) -> None:
    with FileLock(_LOCK_PATH):
        with open(_SETTINGS_PATH, "w") as f:
            json.dump(data, f, indent=2)


def reset_settings() -> None:
    """Overwrite settings.json with the factory defaults."""
    with FileLock(_LOCK_PATH):
        shutil.copy(_DEFAULTS_PATH, _SETTINGS_PATH)


def read_section(key: str) -> dict:
    return read_settings().get(key, {})


def write_section(key: str, section: dict) -> None:
    settings = read_settings()
    settings[key] = section
    write_settings(settings)


def clear_weather_lock(settings: dict) -> None:
    """Picking a display by hand (website or button) ends the weather screen
    lock and a cycle's stocks symbol pin. Mutates *settings*; the caller
    writes them."""
    weather = settings.get("weather")
    if isinstance(weather, dict):
        weather["locked_view"] = ""
        weather.pop("locked_until", None)
    stocks = settings.get("stocks")
    if isinstance(stocks, dict):
        stocks.pop(STOCKS_CYCLE_SYMBOL_KEY, None)


# A cycle's stocks view pins the board to one symbol through this key in the
# stocks settings. Absent (or not in stock_abbrs) means show every symbol.
STOCKS_CYCLE_SYMBOL_KEY = "cycle_symbol"

# Weather screens a cycle view can show. Keys match VALID_VIEWS in
# endpoints/weather/_lock.py and SCREENS in display/weather/main.py.
WEATHER_VIEW_OPTIONS = [
    {"key": "current", "label": "Now"},
    {"key": "hourly", "label": "Hourly"},
    {"key": "forecast", "label": "5-Day"},
    {"key": "sky", "label": "Sky"},
]


def cycle_mode_options() -> dict:
    """Sub-options a cycle view can pick: the schedule's, plus weather screens
    and the user's own stock symbols. Kept apart from schedule_mode_options so
    schedule rules are unchanged."""
    options = schedule_mode_options()
    options["weather"] = list(WEATHER_VIEW_OPTIONS)
    symbols = (read_settings().get("stocks") or {}).get("stock_abbrs") or []
    options["stocks"] = [
        {"key": str(s).upper(), "label": str(s).upper()} for s in symbols if s
    ]
    if not options["stocks"]:
        del options["stocks"]
    return options


# --- Flight ----------------------------------------------------------------- #
# Where to look for planes. The user sets the spot by address, by typing a
# lat/lon, or by clicking a map; all three save the same lat/lon. No spot set
# means the board shows "Update settings to view flight info". `radius` is in
# `units` (mi or km) so the number the user picked stays the number they see.
FLIGHT_UNITS = ("mi", "km")
FLIGHT_RADIUS_MIN = 1
FLIGHT_RADIUS_MAX = 150
FLIGHT_DEFAULT_RADIUS = 25
FLIGHT_LABEL_MAX = 120
# Flights sub-options for schedules and cycles: which planes the view shows.
# Applied by writing `airlines_only` before the display starts.
FLIGHT_VIEW_OPTIONS = [
    {"key": "planes", "label": "All planes"},
    {"key": "airlines", "label": "Airlines only"},
]


def _flight_coord(value, low: float, high: float) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    # NaN fails both comparisons, so it is rejected here too.
    if not (low <= v <= high):
        return None
    return round(v, 6)


def normalize_flight(raw: dict | None) -> dict:
    """Coerce an on-disk flight block into the canonical shape.

    Tolerates a missing block (devices from before this mode) and bad values.
    A half-set spot (lat without lon) counts as no spot.
    """
    raw = raw if isinstance(raw, dict) else {}
    lat = _flight_coord(raw.get("latitude"), -90.0, 90.0)
    lon = _flight_coord(raw.get("longitude"), -180.0, 180.0)
    if lat is None or lon is None:
        lat = lon = None

    units = raw.get("units") if raw.get("units") in FLIGHT_UNITS else "mi"
    # Hide planes with no airline (private, small and most military planes).
    airlines_only = raw.get("airlines_only") is True
    try:
        radius = int(raw.get("radius", FLIGHT_DEFAULT_RADIUS))
    except (TypeError, ValueError):
        radius = FLIGHT_DEFAULT_RADIUS
    radius = max(FLIGHT_RADIUS_MIN, min(FLIGHT_RADIUS_MAX, radius))

    label = ""
    if lat is not None:
        label = str(raw.get("location_label") or "").strip()[:FLIGHT_LABEL_MAX]

    return {
        "latitude": lat,
        "longitude": lon,
        "location_label": label,
        "radius": radius,
        "units": units,
        "airlines_only": airlines_only,
    }


def read_flight() -> dict:
    return normalize_flight(read_settings().get("flight"))


def write_flight(flight: dict) -> dict:
    normalized = normalize_flight(flight)
    settings = read_settings()
    settings["flight"] = normalized
    write_settings(settings)
    return normalized


# --- Update stage ----------------------------------------------------------- #
# Which release tag this device tracks: "beta" (gets each build immediately) or
# "prod" (gets only builds you approved). Default "prod". setup.sh reads the
# same key to decide which git tag to pull, so UI and updater always agree.
VALID_UPDATE_STAGES = ("beta", "prod")


def read_update_stage() -> str:
    try:
        stage = str(read_settings().get("update_stage", "prod")).strip().lower()
    except Exception:
        return "prod"
    return stage if stage in VALID_UPDATE_STAGES else "prod"


def write_update_stage(stage: str) -> str:
    stage = str(stage).strip().lower()
    if stage not in VALID_UPDATE_STAGES:
        raise ValueError(
            f"update_stage must be one of {VALID_UPDATE_STAGES}, got {stage!r}"
        )
    settings = read_settings()
    settings["update_stage"] = stage
    write_settings(settings)
    return stage


# --- Display overlay -------------------------------------------------------- #
# A transient full-screen message any display mode renders over its normal
# content, driven entirely through settings so it uses the display's existing
# ~1s settings poll (no new transport). Written by the button handler during a
# both-button factory-reset hold; read by the display render loop.
#   None                     -> no overlay (normal rendering)
#   {"kind": "reset_prompt",      -> "Hold Ns for Factory Reset" countdown
#    "seconds_left": int}
#   {"kind": "reset_running"}     -> blanked screen + "Factory Reset"


def read_overlay() -> dict | None:
    return read_settings().get("overlay")


def write_overlay(overlay: dict | None) -> None:
    settings = read_settings()
    if overlay is None:
        settings.pop("overlay", None)
    else:
        settings["overlay"] = overlay
    write_settings(settings)


# --- Display brightness ----------------------------------------------------- #
# Universal LED brightness (0-100) applied to every display mode. The matrix
# library scales all colors by this before they reach the panel, so it dims the
# whole display uniformly. Default 100 (full). setup.sh does not read this;
# each mode's build_matrix() fetches it from the API at startup, so a change
# takes effect on the next display restart.
BRIGHTNESS_MIN = 1
BRIGHTNESS_MAX = 100
DEFAULT_BRIGHTNESS = 100
# Named presets the UI offers. The backend owns these values so UI and device
# always agree; write_display_brightness still accepts any raw 1-100 too.
BRIGHTNESS_PRESETS = {"full": 100, "medium": 60, "low": 25}


def read_display_brightness() -> int:
    try:
        val = int(read_settings().get("display_brightness", DEFAULT_BRIGHTNESS))
    except (TypeError, ValueError):
        return DEFAULT_BRIGHTNESS
    return max(BRIGHTNESS_MIN, min(BRIGHTNESS_MAX, val))


def write_display_brightness(value: int) -> int:
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError("display_brightness must be an integer 1-100")
    if not (BRIGHTNESS_MIN <= value <= BRIGHTNESS_MAX):
        raise ValueError(
            f"display_brightness must be {BRIGHTNESS_MIN}-{BRIGHTNESS_MAX}, got {value}"
        )
    settings = read_settings()
    settings["display_brightness"] = value
    write_settings(settings)
    return value


# --- Display schedule ------------------------------------------------------- #
# Time-of-day automation: at each "time" (device-local HH:MM, 24h) the display
# switches to "mode". The scheduler loop (helpers/schedule.py) applies the rule
# whose time is the latest one at or before the current local time, so one rule
# stays active until the next rule time arrives, wrapping at midnight.
#
# Timezone is ALWAYS the device's own local time (the Pi ships worldwide and is
# provisioned to its owner's zone), so no timezone is stored here.
#
# A MANUAL switch (web UI, button, or /system/display) after the schedule has
# taken over turns the schedule OFF (enabled=false) until the user re-enables
# it. The scheduler detects this by comparing active_display against the mode it
# last set itself; see helpers/schedule.py.
#
# Shape:
#   { "enabled": bool, "rules": [ { "time": "HH:MM", "mode": <display mode> } ] }
import re as _re

from constants import DISPLAY_MODES as _DISPLAY_MODES

_TIME_RE = _re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

# Schedule rule days, keyed like datetime.weekday() (Monday = 0).
SCHEDULE_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _normalize_days(raw) -> list[int] | None:
    """Sorted weekday numbers, or None for every day (missing, empty or all 7).

    Every day is stored as no "days" key, so rules saved before days existed
    keep their exact shape.
    """
    if not isinstance(raw, list):
        return None
    days = set()
    for d in raw:
        try:
            d = int(d)
        except (TypeError, ValueError):
            continue
        if 0 <= d < len(SCHEDULE_DAYS):
            days.add(d)
    if not days or len(days) == len(SCHEDULE_DAYS):
        return None
    return sorted(days)


def rule_runs_on(rule: dict, weekday: int) -> bool:
    days = rule.get("days")
    return not days or weekday in days


def schedule_mode_options() -> dict:
    """Map of display mode -> [{key,label}] of its schedule sub-options.

    Each mode's options come from that mode's OWN module (its source of truth),
    so a league added to the sports dicts shows up here with no second edit.
    Imported lazily because those modules import this one. A mode with no
    sub-option is simply absent from the map.
    """
    options: dict[str, list[dict]] = {"flight": list(FLIGHT_VIEW_OPTIONS)}
    try:
        from helpers.transit import agency_options

        transit = agency_options()
        if len(transit) > 1:
            options["mta"] = transit
    except Exception:
        pass
    try:
        from endpoints.sports.update_settings import sport_options

        options["sports"] = sport_options()
    except Exception:
        # Never let a sub-module import problem break schedule loading.
        pass
    return options


def normalize_schedule(raw: dict | None) -> dict:
    """Coerce an on-disk schedule block into the canonical shape.

    Tolerates missing keys and old settings files that predate the feature
    (a user device upgrading keeps its other settings and gains a disabled,
    empty schedule). Invalid rules are dropped rather than raising, so one bad
    row can never stop the whole schedule from loading. Rules are returned
    sorted by time.
    """
    raw = raw if isinstance(raw, dict) else {}
    rules: list[dict] = []
    for r in raw.get("rules", []) or []:
        if not isinstance(r, dict):
            continue
        t = str(r.get("time", "")).strip()
        if not _TIME_RE.match(t):
            continue

        # Action kind. Default "mode" so a legacy rule saved before actions
        # existed (just {time, mode[, option]}) still loads and behaves the same.
        action = str(r.get("action", "mode")).strip().lower() or "mode"

        if action == "mode":
            mode = str(r.get("mode", "")).strip()
            if mode not in _DISPLAY_MODES:
                continue
            rule = {"time": t, "action": "mode", "mode": mode}
            # Optional per-mode sub-option (e.g. sports league), validated
            # against the mode's own whitelist; unknown/absent is dropped.
            valid_opts = {o["key"] for o in schedule_mode_options().get(mode, [])}
            opt = str(r.get("option", "")).strip()
            if opt and opt in valid_opts:
                rule["option"] = opt

        elif action == "power":
            power = str(r.get("power", "")).strip().lower()
            if power not in ("on", "off"):
                continue
            rule = {"time": t, "action": "power", "power": power}

        elif action == "brightness":
            # Accept a raw 1-100 value. Clamp into range; an unparseable value
            # drops the rule rather than raising.
            try:
                val = int(r.get("brightness"))
            except (TypeError, ValueError):
                continue
            val = max(BRIGHTNESS_MIN, min(BRIGHTNESS_MAX, val))
            rule = {"time": t, "action": "brightness", "brightness": val}

        elif action == "cycle":
            cycle_id = str(r.get("cycle", "")).strip()
            if not cycle_id:
                continue
            rule = {"time": t, "action": "cycle", "cycle": cycle_id}

        else:
            # Unknown action — drop it rather than guess.
            continue

        days = _normalize_days(r.get("days"))
        if days:
            rule["days"] = days
        rules.append(rule)

    # Sort by time, then dedupe on (time, days) keeping the last-wins entry.
    # Two rules may share a time on different days (07:00 weekdays + 07:00
    # weekends); if their days overlap, the scheduler fires the later one.
    rules.sort(key=lambda r: r["time"])
    deduped: dict[tuple, dict] = {}
    for r in rules:
        deduped[(r["time"], tuple(r.get("days") or ()))] = r
    rules = list(deduped.values())
    rules.sort(key=lambda r: r["time"])
    return {"enabled": bool(raw.get("enabled", False)), "rules": rules}


def read_schedule() -> dict:
    return normalize_schedule(read_settings().get("schedule"))


def write_schedule(schedule: dict) -> dict:
    """Validate + persist the schedule block. Returns the normalized value."""
    normalized = normalize_schedule(schedule)
    settings = read_settings()
    settings["schedule"] = normalized
    write_settings(settings)
    return normalized


TEXT_MAX_ROWS = 5
TEXT_MAX_LENGTH = 100
TEXT_ALIGNS = ("left", "center", "right")
TEXT_COLOR_MODES = ("solid", "rainbow")
TEXT_MIN_SCROLL_SECONDS = 1
TEXT_MAX_SCROLL_SECONDS = 5
TEXT_DEFAULT_SCROLL_SECONDS = 2  # per letter; same pace as the MTA scroll


def text_char_allowed(ch: str) -> bool:
    """True if all three display fonts have a glyph for `ch` (no emoji)."""
    code = ord(ch)
    return 32 <= code <= 126 or 160 <= code <= 255


def _normalize_text_row(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    text = "".join(ch for ch in str(raw.get("text") or "") if text_char_allowed(ch))

    color = raw.get("color")
    valid_color = (
        isinstance(color, list)
        and len(color) == 3
        and all(isinstance(v, int) and 0 <= v <= 255 for v in color)
    )
    color_mode = raw.get("color_mode")
    align = raw.get("align")
    return {
        "text": text.strip()[:TEXT_MAX_LENGTH],
        "color": color if valid_color else [255, 255, 255],
        "color_mode": color_mode if color_mode in TEXT_COLOR_MODES else "solid",
        "align": align if align in TEXT_ALIGNS else "center",
        "scroll": raw.get("scroll") is not False,
    }


def normalize_text(raw: dict | None) -> dict:
    """Coerce an on-disk text block into the canonical shape.

    Tolerates a missing block and bad values, so a device upgrading from before
    this mode loads the "Hello" default rather than failing. Always returns all
    five rows; `row_count` decides how many are on the board.
    """
    if not isinstance(raw, dict):
        raw = {"rows": [{"text": "Hello"}]}

    try:
        row_count = int(raw.get("row_count", 1))
    except (TypeError, ValueError):
        row_count = 1

    try:
        scroll_seconds = int(raw.get("scroll_seconds", TEXT_DEFAULT_SCROLL_SECONDS))
    except (TypeError, ValueError):
        scroll_seconds = TEXT_DEFAULT_SCROLL_SECONDS

    rows = raw.get("rows")
    rows = rows if isinstance(rows, list) else []
    return {
        "row_count": max(1, min(TEXT_MAX_ROWS, row_count)),
        "scroll_seconds": max(
            TEXT_MIN_SCROLL_SECONDS, min(TEXT_MAX_SCROLL_SECONDS, scroll_seconds)
        ),
        "rows": [
            _normalize_text_row(rows[i] if i < len(rows) else None)
            for i in range(TEXT_MAX_ROWS)
        ],
    }


CYCLE_MIN_MINUTES = 5
CYCLE_MAX_MINUTES = 60
CYCLE_MAX_NAME_LENGTH = 30
CYCLE_ALL_OPTION = "all"  # a sports view that shows every league in turn
# Modes whose cycle view may pick several options (shown in turn) or "all".
# Every other mode with options picks exactly one (Flights: All planes or
# Airlines only).
CYCLE_MULTI_OPTION_MODES = ("sports", "weather", "stocks", "mta")
# Modes where "all" opens into one stop per option (each league in
# turn). Elsewhere "all" is a single stop showing the mode's normal
# rotation (every weather screen, every stock symbol).
CYCLE_ALL_EXPANDS_MODES = ("sports", "mta")
# The unsaved cycle started from the Cycle tab checklist. It lives beside the
# saved ones under this fixed id and is never listed with them.
QUICK_CYCLE_ID = "quick"
QUICK_CYCLE_NAME = "Quick cycle"
_CYCLE_ALL_EXCLUDES = ("favorites",)


def _normalize_cycle_view(raw) -> dict | None:
    raw = raw if isinstance(raw, dict) else {}
    mode = str(raw.get("mode", "")).strip()
    if mode not in _DISPLAY_MODES:
        return None
    view = {"mode": mode}
    mode_opts = [o["key"] for o in cycle_mode_options().get(mode, [])]
    valid = set(mode_opts)
    if valid and mode not in CYCLE_MULTI_OPTION_MODES:
        picked = raw.get("options")
        if not isinstance(picked, list):
            picked = [raw.get("option", "")]
        pick = next((str(o) for o in picked if str(o or "").strip() in valid), None)
        view["options"] = [pick.strip() if pick else mode_opts[0]]
    elif valid:
        # Several options per view (e.g. NBA + NHL), each shown in turn. Cycles
        # saved before multi-select carry a single "option" string.
        picked = raw.get("options")
        if not isinstance(picked, list):
            picked = [raw.get("option", "")]
        options = []
        for option in picked:
            option = str(option or "").strip()
            if option in valid and option not in options:
                options.append(option)
            elif option == CYCLE_ALL_OPTION:
                options = [CYCLE_ALL_OPTION]  # All covers every other pick
                break
        view["options"] = options or [CYCLE_ALL_OPTION]
    return view


def normalize_cycle(raw) -> dict | None:
    """One saved cycle in canonical shape, or None if it can't be used."""
    raw = raw if isinstance(raw, dict) else {}
    cycle_id = str(raw.get("id", "")).strip()
    name = str(raw.get("name", "")).strip()[:CYCLE_MAX_NAME_LENGTH]
    views = [_normalize_cycle_view(v) for v in raw.get("views", []) or []]
    views = [v for v in views if v]
    if not cycle_id or not name or not views:
        return None
    try:
        minutes = int(raw.get("minutes", CYCLE_MIN_MINUTES))
    except (TypeError, ValueError):
        minutes = CYCLE_MIN_MINUTES
    return {
        "id": cycle_id,
        "name": name,
        "minutes": max(CYCLE_MIN_MINUTES, min(CYCLE_MAX_MINUTES, minutes)),
        "views": views,
    }


def normalize_cycles(raw) -> dict:
    """Tolerates a missing block, so older devices load with no saved cycles."""
    raw = raw if isinstance(raw, dict) else {}
    saved = [normalize_cycle(c) for c in raw.get("saved", []) or []]
    saved = [c for c in saved if c and c["id"] != QUICK_CYCLE_ID]
    quick = normalize_cycle(raw.get("quick")) if raw.get("quick") else None
    if quick is not None:
        quick = {**quick, "id": QUICK_CYCLE_ID, "name": QUICK_CYCLE_NAME}
    ids = {c["id"] for c in saved} | ({QUICK_CYCLE_ID} if quick else set())
    active_id = raw.get("active_id")
    if active_id not in ids:
        active_id = None
    return {"active_id": active_id, "saved": saved, "quick": quick}


def read_cycles() -> dict:
    return normalize_cycles(read_settings().get("cycle"))


def write_cycles(cycles: dict) -> dict:
    normalized = normalize_cycles(cycles)
    settings = read_settings()
    settings["cycle"] = normalized
    write_settings(settings)
    return normalized


def active_cycle() -> dict | None:
    cycles = read_cycles()
    if cycles["active_id"] == QUICK_CYCLE_ID:
        return cycles["quick"]
    return next((c for c in cycles["saved"] if c["id"] == cycles["active_id"]), None)


def set_active_cycle(cycle_id: str | None) -> bool:
    """Start a saved cycle, or stop cycling with None. False if it's not saved."""
    cycles = read_cycles()
    known = {c["id"] for c in cycles["saved"]}
    if cycles["quick"]:
        known.add(QUICK_CYCLE_ID)
    if cycle_id is not None and cycle_id not in known:
        return False
    if cycles["active_id"] != cycle_id:
        was_cycling = cycles["active_id"] is not None
        cycles["active_id"] = cycle_id
        write_cycles(cycles)
        if was_cycling:
            # Drop the screen/symbol pins the cycle set, so the display goes
            # back to its normal rotation instead of staying pinned.
            settings = read_settings()
            clear_weather_lock(settings)
            write_settings(settings)
    return True


def cycle_all_leagues() -> list[str]:
    """The leagues a sports view's "all" pick opens into, in order."""
    return [
        o["key"]
        for o in schedule_mode_options().get("sports", [])
        if o["key"] not in _CYCLE_ALL_EXCLUDES
    ]


def cycle_all_options(mode: str) -> list[str]:
    """What an "all" pick opens into for a mode in CYCLE_ALL_EXPANDS_MODES."""
    if mode == "sports":
        return cycle_all_leagues()
    return [o["key"] for o in schedule_mode_options().get(mode, [])]


def cycle_steps(cycle: dict) -> list[tuple]:
    """The (mode, option) stops in order: one per picked option, "all" opened
    into each league or transit agency. A mode with no options is a single
    (mode, None) stop."""
    steps = []
    for view in cycle["views"]:
        options = view.get("options") or [None]
        for option in options:
            if option == CYCLE_ALL_OPTION and view["mode"] in CYCLE_ALL_EXPANDS_MODES:
                opened = cycle_all_options(view["mode"])
                steps.extend((view["mode"], o) for o in opened or [None])
            else:
                steps.append((view["mode"], option))
    return steps
