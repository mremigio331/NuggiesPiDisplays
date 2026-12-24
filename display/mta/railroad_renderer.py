"""Metro-North and LIRR screen for the 64x32 panel, styled like the Grand Central
departure boards: white text, a blue header bar, status in amber.

[    GRAND CENTRAL    ]   blue bar, centered when it fits, else it slides
POUGHKEEPSIE              where the train ends, so you know which train it is
12:35   TRK 33            every 5 s this swaps with the status: ON TIME

One train at a time. Each goes through time/track and status twice (20 s),
longer when a long destination has to slide, then the loop moves on.
"""

import transit_draw as d

BAR = (0, 50, 190)  # Grand Central blue, kept dim enough not to flood the panel
WHITE = d.WHITE
AMBER = (255, 176, 32)
LATE_RGB = d.RED

SWAP_STEPS = 10  # 5 s between time/track and status
SWAP_ROUNDS = 2  # show time/track then status twice per train
# 0.5 s steps: 2 rounds x (5 s time/track + 5 s status) = 20 s per train
TRAIN_MIN_STEPS = SWAP_ROUNDS * 2 * SWAP_STEPS
DEST_PAUSE_START = 4  # hold 2 s before a long destination slides
DEST_PAUSE_END = 4

_MESSAGES = {
    "no_station": ("NO STATION SET", "ADD IN SETTINGS"),
    "unreachable": ("{name} API ERROR", "RETRYING..."),
    "loading": ("LOADING...", ""),
}
SHORT_NAMES = {"metronorth": "MNR", "lirr": "LIRR"}

_LATE = ("late", "delay", "cancel")


def _dest(train: dict) -> str:
    return train.get("destination", "").upper()


def _status(train: dict) -> str:
    return train.get("status", "").upper()


def train_seconds(train: dict, step_s: float) -> float:
    """How long the loop should keep this train up."""
    slide = d.scroll_steps(
        _dest(train), d.W, pause_start=DEST_PAUSE_START, pause_end=DEST_PAUSE_END
    )
    return max(TRAIN_MIN_STEPS, slide) * step_s


def _draw_header(canvas, name: str, step: int) -> None:
    for y in range(0, 9):
        d.hline(canvas, 0, d.W - 1, y, BAR)
    name = name.upper()
    w = d.text_w(name)
    if w <= d.W:
        d.text(canvas, (d.W - w) // 2, d.ROW_Y[0], WHITE, name)
        return
    d.scroll_text(canvas, 0, d.ROW_Y[0], WHITE, name, d.W, step)
    # Text that slid past the edges would leave the bar uneven; redraw its
    # left edge so the bar keeps a clean border.
    for y in range(0, 9):
        canvas.SetPixel(0, y, *BAR)


def _draw_train(canvas, train: dict, step: int) -> None:
    # Row 2: where the train ends, so you know which train this is.
    d.scroll_text(
        canvas,
        0,
        d.ROW_Y[1],
        WHITE,
        _dest(train),
        d.W,
        step,
        pause_start=DEST_PAUSE_START,
        pause_end=DEST_PAUSE_END,
    )

    # Row 3: time and track, swapping every SWAP_STEPS with the status.
    y = d.ROW_Y[2]
    status = _status(train)
    if status and (step // SWAP_STEPS) % 2 == 1:
        late = any(w in status.lower() for w in _LATE)
        d.text(canvas, 0, y, LATE_RGB if late else AMBER, d.fit(status, d.W))
        return
    d.text(canvas, 0, y, WHITE, train.get("departure_time", ""))
    track = train.get("track", "")
    if track:
        label = f"TRK {track}"
        d.text(canvas, d.W - d.text_w(label), y, WHITE, label)


def render(
    canvas,
    data: dict | None,
    train: dict | None,
    step: int = 0,
    station_step: int = 0,
    railroad: str = "metronorth",
) -> None:
    """step restarts with each train; station_step keeps running so a long
    station name slides on its own schedule."""
    if not d.ready():
        return
    canvas.Clear()
    status = (data or {}).get("status", "loading")
    if status in _MESSAGES:
        line1, line2 = _MESSAGES[status]
        line1 = line1.format(name=SHORT_NAMES.get(railroad, "RAIL"))
        rgb = WHITE if status == "loading" else LATE_RGB
        d.text(canvas, 0, d.ROW_Y[0], rgb, d.fit(line1, d.W))
        d.text(canvas, 0, d.ROW_Y[1], WHITE, d.fit(line2, d.W))
        return
    _draw_header(canvas, data.get("station_name", ""), station_step)
    if not train:
        d.text(canvas, 0, d.ROW_Y[1], WHITE, "NO TRAINS SOON")
        return
    _draw_train(canvas, train, step)
