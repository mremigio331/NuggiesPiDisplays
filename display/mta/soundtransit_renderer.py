"""Sound Transit screen for the 64x32 panel.

Westlake
[1] Lynnwood        4m
[1] Angle Lake     12m
"""

import transit_draw as d
from renderer import CIRCLE_TOP

BADGE_W = 13
DEST_X = BADGE_W + 2

_MESSAGES = {
    "no_key": ("No API key", "Add in Settings"),
    "bad_key": ("Bad API key", "Check Settings"),
    "no_stop": ("No stop set", "Add in Settings"),
    "unreachable": ("ST API error", "Retrying..."),
    "loading": ("Loading...", ""),
}


def _time_text(mins) -> str:
    if mins == 0:
        return "Now"
    return f"{mins}m" if isinstance(mins, int) else ""


def _draw_badge(canvas, row: int, route: str, rgb) -> None:
    top = CIRCLE_TOP[row]
    c = d.color(rgb)
    for dy in range(9):
        d.gfx.DrawLine(canvas, 0, top + dy, BADGE_W - 1, top + dy, c)
    label = route[:3]
    x = max(0, (BADGE_W - len(label) * d.CHAR_W) // 2 + 1)
    d.text(canvas, x, d.ROW_Y[row + 1], d.WHITE, label)


def _draw_row(canvas, row: int, train: dict) -> None:
    y = d.ROW_Y[row + 1]
    mins = train.get("arrival_minutes")
    _draw_badge(
        canvas, row, train.get("route", ""), tuple(train.get("color") or d.BLUE)
    )
    t = _time_text(mins)
    rgb = d.ORANGE if mins == 0 else d.GREEN
    time_x = d.W - len(t) * d.CHAR_W
    d.text(canvas, time_x, y, rgb, t)
    dest_w = time_x - DEST_X - d.CHAR_W
    d.text(canvas, DEST_X, y, rgb, d.fit(train.get("destination", ""), dest_w))


def render(canvas, data: dict | None, pair: list, step: int = 0) -> None:
    if not d.ready():
        return
    canvas.Clear()
    status = (data or {}).get("status", "loading")
    if status in _MESSAGES:
        line1, line2 = _MESSAGES[status]
        rgb = d.WHITE if status == "loading" else d.RED
        d.text(canvas, 0, d.ROW_Y[0], rgb, d.fit(line1, d.W))
        d.text(canvas, 0, d.ROW_Y[1], d.WHITE, d.fit(line2, d.W))
        return
    d.scroll_text(canvas, 0, d.ROW_Y[0], d.GREEN, data.get("stop_name", ""), d.W, step)
    if not pair:
        d.text(canvas, 0, d.ROW_Y[1], d.WHITE, "No trains soon")
        return
    for i, train in enumerate(pair[:2]):
        _draw_row(canvas, i, train)
