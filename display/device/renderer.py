from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw

import bdf as _bdf

MATRIX_W = 64
MATRIX_H = 32

_FONT_DIR = Path(__file__).parent.parent / "fonts"
# Parsed at import: the matrix library drops root, and the user it drops to
# can't read files under /home/pi.
_FONT_NAME = _bdf.load(_FONT_DIR / "5x8.bdf")  # ascent 7
_FONT_SMALL = _bdf.load(_FONT_DIR / "4x6.bdf")  # ascent 5

# Saturated colors read best on the panel (mid-levels look white).
WHITE = (255, 255, 255)
BLUE = (0, 90, 255)
GREEN = (0, 200, 0)
ORANGE = (255, 120, 0)
RED = (255, 0, 0)

# Row tops: name (8px), IP (6px), two stat rows (6px each).
_NAME_TOP, _IP_TOP, _STAT_TOPS = 0, 10, (18, 25)
_SCROLL_PX_PER_S = 12
_SCROLL_GAP = 16

LABELS = {"temp": "TEMP", "cpu": "CPU", "memory": "MEM", "disk": "DISK", "uptime": "UP"}


def _width(font, text: str) -> int:
    return sum(
        font.glyphs[ord(ch)].dwidth if ord(ch) in font.glyphs else font.default_dwidth
        for ch in text
    )


@lru_cache(maxsize=8)
def _name_strip(text: str) -> Image.Image:
    strip = Image.new("L", (max(1, _width(_FONT_NAME, text)), 8), 0)
    _FONT_NAME.draw(ImageDraw.Draw(strip), 0, 7, text, 255)
    return strip


def _uptime(seconds) -> str:
    if not isinstance(seconds, (int, float)):
        return "--"
    minutes = int(seconds) // 60
    if minutes < 60:
        return f"{minutes}m"
    hours, mins = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h{mins:02d}m"
    days, hrs = divmod(hours, 24)
    return f"{days}d{hrs}h"


def stat_value(key: str, stats: dict, temp_unit: str) -> tuple[str, tuple]:
    """(text, color) for one stat. Color warns when a value runs high."""
    if key == "temp":
        c = stats.get("temp_c")
        if not isinstance(c, (int, float)):
            return "--", WHITE
        color = RED if c >= 80 else ORANGE if c >= 70 else GREEN
        if temp_unit == "celsius":
            return f"{c:.0f}C", color
        return f"{c * 9 / 5 + 32:.0f}F", color
    if key == "uptime":
        return _uptime(stats.get("uptime_seconds")), WHITE
    if key == "cpu":
        pct = stats.get("cpu_percent")
    else:
        pct = (stats.get(key) or {}).get("percent")
    if not isinstance(pct, (int, float)):
        return "--", WHITE
    color = RED if pct >= 90 else ORANGE if pct >= 75 else GREEN
    return f"{pct:.0f}%", color


def render(canvas, info: dict, elapsed: float) -> bool:
    """Name, IP, then two stats. Returns True if the name is scrolling."""
    frame = Image.new("RGB", (MATRIX_W, MATRIX_H), (0, 0, 0))
    draw = ImageDraw.Draw(frame)
    moving = False

    name = info.get("mdns_name") or "--"
    strip = _name_strip(name)
    row = Image.new("L", (MATRIX_W, 8), 0)
    if strip.width > MATRIX_W:
        period = strip.width + _SCROLL_GAP
        offset = int(elapsed * _SCROLL_PX_PER_S) % period
        row.paste(strip, (-offset, 0))
        row.paste(strip, (period - offset, 0))
        moving = True
    else:
        row.paste(strip, ((MATRIX_W - strip.width) // 2, 0))
    frame.paste(WHITE, (0, _NAME_TOP, MATRIX_W, _NAME_TOP + 8), row)

    ip = info.get("ip") or "no network"
    _FONT_SMALL.draw(
        draw, (MATRIX_W - _width(_FONT_SMALL, ip)) // 2, _IP_TOP + 5, ip, BLUE
    )

    settings = info.get("settings") or {}
    stats = info.get("stats") or {}
    unit = settings.get("temp_unit", "fahrenheit")
    for top, key in zip(_STAT_TOPS, settings.get("stats") or ["temp", "cpu"]):
        label = LABELS.get(key, key.upper())
        value, color = stat_value(key, stats, unit)
        _FONT_SMALL.draw(draw, 1, top + 5, label, WHITE)
        _FONT_SMALL.draw(
            draw, MATRIX_W - 1 - _width(_FONT_SMALL, value), top + 5, value, color
        )

    canvas.SetImage(frame)
    return moving
