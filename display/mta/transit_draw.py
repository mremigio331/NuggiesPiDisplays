"""Drawing helpers shared by the Sound Transit and ferry screens (64x32).

Fonts load at import time, before the matrix starts: rgbmatrix drops root
privileges on init, and after that /home/pi may not be readable.
"""

from pathlib import Path

import renderer as r

gfx = r._gfx
font = r._hw_font  # 4x6
USING_HARDWARE = r.USING_HARDWARE
W = r.MATRIX_W
CHAR_W = r.CHAR_W
ROW_Y = [r.STATION_Y, r.TRAIN_Y[0], r.TRAIN_Y[1]]  # text baselines 7, 17, 27

BIG_W = 6  # 6x10
big_font = None
if USING_HARDWARE and gfx:
    try:
        big_font = gfx.Font()
        big_font.LoadFont(str(Path(__file__).parent.parent / "fonts" / "6x10.bdf"))
    except Exception:
        big_font = None

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GREEN = (0, 200, 60)
ORANGE = (237, 132, 40)
RED = (238, 53, 46)
BLUE = (0, 90, 255)
# Very dim pure blue for empty bar segments; dim greys read as white here.
DARK = (0, 0, 30)

PAUSE_START = 20  # scroll steps held at the start (0.5 s each)
PAUSE_END = 6


def ready() -> bool:
    return bool(USING_HARDWARE and gfx and font)


def color(rgb):
    return gfx.Color(*[max(0, min(255, int(c))) for c in rgb])


def text(canvas, x: int, y: int, rgb, s: str, big: bool = False) -> None:
    f = big_font if big and big_font else font
    gfx.DrawText(canvas, f, x, y, color(rgb), s)


def char_w(big: bool = False) -> int:
    return BIG_W if big and big_font else CHAR_W


def text_w(s: str, big: bool = False) -> int:
    return len(s) * char_w(big)


def fit(s: str, width_px: int, big: bool = False) -> str:
    return s[: max(0, width_px // char_w(big))]


def scroll_steps(
    s: str,
    width_px: int,
    big: bool = False,
    pause_start: int = PAUSE_START,
    pause_end: int = PAUSE_END,
) -> int:
    """Steps for one full hold-slide-hold pass, or 0 when the text fits."""
    over = text_w(s, big) - width_px
    return pause_start + over + pause_end if over > 0 else 0


def scroll_text(
    canvas,
    x: int,
    y: int,
    rgb,
    s: str,
    width_px: int,
    step: int,
    big: bool = False,
    pause_start: int = PAUSE_START,
    pause_end: int = PAUSE_END,
) -> None:
    """Hold, slide left to show the end, hold, repeat. Anything drawn past
    x + width_px must be covered by the caller (draw this first)."""
    over = text_w(s, big) - width_px
    if over <= 0:
        text(canvas, x, y, rgb, s, big)
        return
    pos = step % (pause_start + over + pause_end)
    if pos < pause_start:
        dx = 0
    elif pos < pause_start + over:
        dx = pos - pause_start
    else:
        dx = over
    text(canvas, x - dx, y, rgb, s, big)


def hline(canvas, x0: int, x1: int, y: int, rgb) -> None:
    for x in range(max(0, x0), min(W - 1, x1) + 1):
        canvas.SetPixel(x, y, *rgb)


def clear_box(canvas, x0: int, y0: int, x1: int, y1: int) -> None:
    """Black out a box (inclusive), used to hide scrolled text."""
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            canvas.SetPixel(x, y, 0, 0, 0)
