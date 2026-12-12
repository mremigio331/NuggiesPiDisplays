"""Washington State Ferries screens for the 64x32 panel (layout "B").

Boat screen                      Terminal screen
  Cathlamet          (6x10)        Anacortes          (6x10)
  to Vashon     4 min              1:35p Friday H   62
  15 kn         1:34p   (blue)     ==========......        spaces-left bar
  SOU ----<boat>---- VAS           1:55p Lopez     100
                                   ===============...
"""

import transit_draw as d

NAME_Y = 8  # 6x10 baseline
LINE1_Y = 17
LINE2_Y = 24
TRIP_Y = 31  # terminal codes baseline
BAR_Y = 29  # trip line row

# 7x4 boat that rides along the trip line. G green hull, W white cabin.
_TINY = [
    "..WW...",
    ".WWWWW.",
    "GGGGGGG",
    ".GGGGG.",
]
_ICON_COLORS = {"G": (0, 160, 60), "W": (255, 255, 255)}

_MESSAGES = {
    "no_key": ("No access code", "Add in Settings"),
    "bad_key": ("Bad access code", "Check Settings"),
    "no_item": ("Nothing picked", "Add in Settings"),
    "unreachable": ("WSF API error", "Retrying..."),
    "loading": ("Loading...", ""),
}


def _tiny_boat(canvas, x: int, y: int) -> None:
    for dy, row in enumerate(_TINY):
        for dx, ch in enumerate(row):
            rgb = _ICON_COLORS.get(ch)
            if rgb:
                canvas.SetPixel(x + dx, y + dy, *rgb)


def _name(canvas, name: str, step: int) -> None:
    d.scroll_text(canvas, 0, NAME_Y, d.WHITE, name, d.W, step, big=True)


def _left_right(canvas, y: int, left: str, lrgb, right: str, rrgb) -> None:
    right_x = d.W - d.text_w(right)
    room = right_x - (d.CHAR_W if right else 0)
    d.text(canvas, 0, y, lrgb, d.fit(left, room))
    if right:
        d.text(canvas, right_x, y, rrgb, right)


def _mins(n) -> str:
    if not isinstance(n, int) or n < 0:
        return ""
    return "Now" if n == 0 else f"{n}m"


def _trip_bar(canvas, boat: dict) -> None:
    a = (boat.get("from_abbrev") or "")[:3].upper()
    b = (boat.get("to_abbrev") or "")[:3].upper()
    d.text(canvas, 0, TRIP_Y, d.WHITE, a)
    d.text(canvas, d.W - d.text_w(b), TRIP_Y, d.WHITE, b)
    x0 = d.text_w(a) + 1 if a else 0
    x1 = d.W - d.text_w(b) - 2 if b else d.W - 1
    d.hline(canvas, x0, x1, BAR_Y, d.BLUE)
    progress = boat.get("progress")
    if isinstance(progress, (int, float)):
        span = max(0, x1 - x0 - len(_TINY[0]) + 1)
        _tiny_boat(canvas, x0 + int(span * progress), BAR_Y - 3)


def _draw_boat(canvas, name: str, boat: dict | None, step: int) -> None:
    _name(canvas, name, step)
    if not boat:
        d.text(canvas, 0, LINE1_Y, d.RED, "Not found")
        return
    if not boat.get("in_service"):
        d.text(canvas, 0, LINE1_Y, d.RED, "Out of service")
        return
    speed = boat.get("speed")
    if boat.get("at_dock"):
        _left_right(
            canvas,
            LINE1_Y,
            f"at {boat.get('from') or ''}",
            d.GREEN,
            _mins(boat.get("departs_minutes")),
            d.ORANGE,
        )
        _left_right(canvas, LINE2_Y, "Leaves", d.BLUE, boat.get("departs", ""), d.BLUE)
    else:
        _left_right(
            canvas,
            LINE1_Y,
            f"to {boat.get('to') or ''}",
            d.GREEN,
            _mins(boat.get("eta_minutes")),
            d.ORANGE,
        )
        _left_right(
            canvas,
            LINE2_Y,
            f"{speed} kn" if isinstance(speed, int) else "",
            d.BLUE,
            boat.get("eta", ""),
            d.BLUE,
        )
    _trip_bar(canvas, boat)


def _draw_sailing(canvas, y: int, s: dict) -> None:
    t = s.get("time", "")
    d.text(canvas, 0, y, d.WHITE, t)
    spaces, most = s.get("spaces"), s.get("max_spaces")
    if s.get("cancelled"):
        right, rgb = "CXL", d.RED
    elif spaces is not None:
        right, rgb = str(spaces), tuple(s.get("color") or d.GREEN)
    else:
        right, rgb = "", d.GREEN
    right_x = d.W - d.text_w(right)
    dest_x = d.text_w(t) + d.CHAR_W
    room = right_x - dest_x - (d.CHAR_W if right else 0)
    d.text(canvas, dest_x, y, d.GREEN, d.fit(s.get("destination", ""), room))
    if right:
        d.text(canvas, right_x, y, rgb, right)
    # Spaces-left bar under the row.
    if s.get("cancelled"):
        d.hline(canvas, 0, d.W - 1, y + 2, d.RED)
    elif isinstance(spaces, int) and isinstance(most, int) and most > 0:
        lit = round(d.W * max(0, min(spaces, most)) / most)
        d.hline(canvas, 0, lit - 1, y + 2, rgb)
        d.hline(canvas, lit, d.W - 1, y + 2, d.DARK)


def _draw_terminal(canvas, name: str, sailings: list, step: int) -> None:
    _name(canvas, name, step)
    if not sailings:
        d.text(canvas, 0, LINE1_Y, d.WHITE, "No sailings")
        d.text(canvas, 0, LINE1_Y + 10, d.BLUE, "with space data")
        return
    for i, s in enumerate(sailings[:2]):
        _draw_sailing(canvas, LINE1_Y + i * 10, s)


def render(canvas, data: dict | None, step: int = 0) -> None:
    if not d.ready():
        return
    canvas.Clear()
    status = (data or {}).get("status", "loading")
    if status in _MESSAGES:
        line1, line2 = _MESSAGES[status]
        d.text(canvas, 0, NAME_Y, d.WHITE, "Ferries", big=True)
        _tiny_boat(canvas, d.W - 8, 3)
        rgb = d.WHITE if status == "loading" else d.RED
        d.text(canvas, 0, LINE1_Y + 2, rgb, d.fit(line1, d.W))
        d.text(canvas, 0, LINE1_Y + 10, d.WHITE, d.fit(line2, d.W))
        return
    name = data.get("name") or ""
    if data.get("kind") == "boat":
        _draw_boat(canvas, name, data.get("boat"), step)
    else:
        _draw_terminal(canvas, name, data.get("sailings") or [], step)
