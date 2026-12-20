"""Emulator stand-in for rgbmatrix.graphics (Color, Font, DrawText, DrawLine,
DrawCircle), following hzeller's bdf-font.cc and graphics.cc so text lands on
the same pixels as on the panel."""

from pathlib import Path

_REPLACEMENT = 0xFFFD


class Color:
    def __init__(self, red=0, green=0, blue=0):
        self.red = int(red)
        self.green = int(green)
        self.blue = int(blue)

    def SetRGB(self, red, green, blue):
        self.red, self.green, self.blue = int(red), int(green), int(blue)


class _Glyph:
    __slots__ = ("device_width", "width", "height", "x_offset", "y_offset", "rows")


class Font:
    def __init__(self):
        self._glyphs: dict[int, _Glyph] = {}
        self._height = -1
        self._baseline = 0

    @property
    def height(self) -> int:
        return self._height

    @property
    def baseline(self) -> int:
        return self._baseline

    def LoadFont(self, file):
        path = Path(file)
        try:
            text = path.read_text(encoding="latin-1")
        except OSError:
            raise Exception(f"Couldn't load font {file}")
        glyphs: dict[int, _Glyph] = {}
        code = None
        glyph = None
        dwidth = 0
        in_bitmap = False
        for line in text.splitlines():
            parts = line.split()
            if not parts:
                continue
            key = parts[0]
            if key == "FONTBOUNDINGBOX" and len(parts) >= 5:
                self._height = int(parts[2])
                self._baseline = int(parts[4]) + self._height
            elif key == "ENCODING":
                code = int(parts[1])
            elif key == "DWIDTH":
                dwidth = int(parts[1])
            elif key == "BBX":
                glyph = _Glyph()
                glyph.device_width = dwidth
                glyph.width, glyph.height = int(parts[1]), int(parts[2])
                glyph.x_offset, glyph.y_offset = int(parts[3]), int(parts[4])
                glyph.rows = []
            elif key == "BITMAP":
                in_bitmap = True
            elif key == "ENDCHAR":
                if glyph is not None and code is not None and code >= 0:
                    glyphs[code] = glyph
                in_bitmap = False
                glyph = None
                code = None
            elif in_bitmap and glyph is not None:
                bits = len(parts[0]) * 4
                value = int(parts[0], 16)
                # Pixel columns relative to the pen, x_offset applied.
                cols = [
                    c + glyph.x_offset
                    for c in range(bits)
                    if value & (1 << (bits - 1 - c))
                ]
                glyph.rows.append(cols)
        if not glyphs:
            raise Exception(f"Couldn't load font {file}")
        self._glyphs = glyphs
        return True

    def CharacterWidth(self, char):
        g = self._find(int(char))
        return g.device_width if g else -1

    def _find(self, code: int):
        return self._glyphs.get(code) or self._glyphs.get(_REPLACEMENT)

    def _draw_glyph(self, canvas, x, y, color, code) -> int:
        g = self._find(code)
        if g is None:
            return 0
        top = y - g.height - g.y_offset
        r, gr, b = color.red, color.green, color.blue
        for row_i, cols in enumerate(g.rows):
            for c in cols:
                if 0 <= c < g.device_width:
                    canvas.SetPixel(x + c, top + row_i, r, gr, b)
        return g.device_width


def DrawText(canvas, font, x, y, color, text):
    if font is None or not font._glyphs:
        return 0
    start = int(x)
    pen = start
    for ch in str(text):
        pen += font._draw_glyph(canvas, pen, int(y), color, ord(ch))
    return pen - start


def DrawLine(canvas, x1, y1, x2, y2, color):
    x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
    dx, dy = abs(x2 - x1), -abs(y2 - y1)
    sx = 1 if x1 < x2 else -1
    sy = 1 if y1 < y2 else -1
    err = dx + dy
    while True:
        canvas.SetPixel(x1, y1, color.red, color.green, color.blue)
        if x1 == x2 and y1 == y2:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x1 += sx
        if e2 <= dx:
            err += dx
            y1 += sy


def DrawCircle(canvas, x, y, radius, color):
    x0, y0, r = int(x), int(y), int(radius)
    px, py, err = r, 0, 1 - r
    c = (color.red, color.green, color.blue)
    while py <= px:
        for ax, ay in (
            (px, py),
            (py, px),
            (-px, py),
            (-py, px),
            (-px, -py),
            (-py, -px),
            (px, -py),
            (py, -px),
        ):
            canvas.SetPixel(x0 + ax, y0 + ay, *c)
        py += 1
        if err < 0:
            err += 2 * py + 1
        else:
            px -= 1
            err += 2 * (py - px + 1)
