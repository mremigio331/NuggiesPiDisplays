from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageDraw

import bdf as _bdf

MATRIX_W = 64
MATRIX_H = 32

_FONT_DIR = Path(__file__).parent.parent / "fonts"

# Parsed at import: the matrix library drops root, and the user it drops to
# can't read files under /home/pi.
_FONT_TIME = _bdf.load(_FONT_DIR / "5x8.bdf")  # ascent 7
_FONT_AGO = _bdf.load(_FONT_DIR / "4x6.bdf")  # ascent 5

# Saturated colors read best on the panel (mid-levels look white).
BLUE = (0, 90, 255)
ORANGE = (255, 120, 0)
PINK = (255, 40, 110)
WHITE = (255, 255, 255)

_ROW_H = MATRIX_H // 2
_ICON_X = 2
_TEXT_X = 19

_PALETTE = {"N": PINK, "C": BLUE, "M": WHITE, "B": BLUE, "W": WHITE, "T": ORANGE}

_BOTTLE = [
    "....N....",
    "...NNN...",
    "...NNN...",
    "..CCCCC..",
    ".CCCCCCC.",
    ".MMMMMMM.",
    ".MBBMMMM.",
    ".MMMMMMM.",
    ".MBBBMMM.",
    ".MMMMMMM.",
    ".MBBMMMM.",
    ".MMMMMMM.",
    ".MMMMMMM.",
    "..MMMMM..",
]

_DIAPER = [
    "BBBBBBBBBBBBB",
    "WWWWWWWWWWWWW",
    "TWWWWWWWWWWWT",
    "TWWWWWWWWWWWT",
    ".WWWWWWWWWWW.",
    ".WWWWWWWWWWW.",
    "..WWWWWWWWW..",
    "...WWWWWWW...",
    "....WWWWW....",
]


def _width(font, text: str) -> int:
    return sum(
        font.glyphs[ord(ch)].dwidth if ord(ch) in font.glyphs else font.default_dwidth
        for ch in text
    )


def _draw_icon(frame: Image.Image, icon: list, row_top: int) -> None:
    """Pixel art, centered in a 16px row, 14px wide column."""
    top = row_top + (_ROW_H - len(icon)) // 2
    left = _ICON_X + (14 - len(icon[0])) // 2
    for y, line in enumerate(icon):
        for x, ch in enumerate(line):
            if ch in _PALETTE:
                frame.putpixel((left + x, top + y), _PALETTE[ch])


def _parse(at: str) -> datetime | None:
    try:
        then = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return then if then.tzinfo else then.replace(tzinfo=timezone.utc)


SWAP_SECONDS = 5  # how long each view (time, then time ago) stays up


def time_lines(at: str | None, now: datetime, use_24h: bool = False) -> tuple:
    """Device-local time and day of an event: (2:35 PM, Today) or (2:35 PM, Thu Dec 11)."""
    then = _parse(at) if at else None
    if then is None:
        return "--", ""
    local, local_now = then.astimezone(), now.astimezone()
    if use_24h:
        stamp = f"{local.hour}:{local.minute:02d}"
    else:
        stamp = f"{local.hour % 12 or 12}:{local.minute:02d} {"AM" if local.hour < 12 else "PM"}"
    if local.date() == local_now.date():
        day = "Today"
    elif (local_now.date() - local.date()).days == 1:
        day = "Yesterday"
    else:
        day = f"{local:%a %b} {local.day}"
    return stamp, day


def ago_lines(at: str | None, now: datetime) -> tuple:
    """Time since an event: (45m, ago), (2h05m, ago), (1d3h, ago)."""
    then = _parse(at) if at else None
    if then is None:
        return "--", ""
    minutes = max(0, int((now - then).total_seconds() // 60))
    if minutes < 1:
        return "now", "just"
    if minutes < 60:
        return f"{minutes}m", "ago"
    hours, mins = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h{mins:02d}m", "ago"
    days, hrs = divmod(hours, 24)
    return f"{days}d{hrs}h", "ago"


def render(
    canvas, last: dict, now=None, use_24h: bool = False, show_ago: bool = False
) -> None:
    """Bottle and the last feed, diaper and the last change.

    show_ago picks the view: the local time and day, or how long ago.
    """
    now = now or datetime.now(timezone.utc)
    frame = Image.new("RGB", (MATRIX_W, MATRIX_H), (0, 0, 0))
    draw = ImageDraw.Draw(frame)
    for i, (icon, color, key) in enumerate(
        ((_BOTTLE, BLUE, "feed"), (_DIAPER, ORANGE, "diaper"))
    ):
        top = i * _ROW_H
        at = (last.get(key) or {}).get("at")
        _draw_icon(frame, icon, top)
        big, small = ago_lines(at, now) if show_ago else time_lines(at, now, use_24h)
        _FONT_TIME.draw(draw, _TEXT_X, top + 1 + 7, big, WHITE)
        if small:
            _FONT_AGO.draw(draw, _TEXT_X, top + 10 + 5, small, color)
    canvas.SetImage(frame)
