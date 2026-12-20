"""Emulator stand-in for hzeller's rgbmatrix Python binding.

Only on PYTHONPATH inside the emulator container. Each display mode's
matrix.py imports `from rgbmatrix import RGBMatrix, RGBMatrixOptions` exactly as
on the Pi, so USING_HARDWARE is True and the renderers take their device code
paths (graphics.DrawText with BDF fonts, SetImage, ...).

Behaviour copied from the real library where code can notice it:
  - SwapOnVSync(c) shows c and returns the canvas that was on screen before
    (double buffering): the returned canvas still holds an old frame.
  - SwapOnVSync blocks until the next refresh tick (paced at REFRESH_HZ).
  - SetPixel clips out-of-range x/y, and raises OverflowError for a colour
    outside 0..255 like the Cython uint8_t argument does.
  - SetImage only takes mode "RGB" images.
  - Brightness 1..100 is applied when the frame is shown.
Frames are pushed to the emulator hub over UDP (see _nuggies_emu).
"""

import threading
import time

import _nuggies_emu

__all__ = ["RGBMatrix", "RGBMatrixOptions", "FrameCanvas", "graphics"]

REFRESH_HZ = 120
_EMULATOR = True  # lets a probe tell the shim from the real binding


def _u8(value, name: str) -> int:
    v = int(value)
    if v < 0:
        raise OverflowError(f"can't convert negative value to uint8_t ({name}={v})")
    if v > 255:
        raise OverflowError(f"value too large to convert to uint8_t ({name}={v})")
    return v


class RGBMatrixOptions:
    def __init__(self):
        self.hardware_mapping = "regular"
        self.rows = 32
        self.cols = 32
        self.chain_length = 1
        self.parallel = 1
        self.row_address_type = 0
        self.multiplexing = 0
        self.pwm_bits = 11
        self.brightness = 100
        self.pwm_lsb_nanoseconds = 130
        self.led_rgb_sequence = "RGB"
        self.pixel_mapper_config = ""
        self.panel_type = ""
        self.show_refresh_rate = 0
        self.gpio_slowdown = 1
        self.disable_hardware_pulsing = False
        self.drop_privileges = True
        self.daemon = 0
        self.limit_refresh_rate_hz = 0
        self.pwm_dither_bits = 0
        self.scan_mode = 0


class _Canvas:
    def __init__(self, width: int, height: int):
        self._w = width
        self._h = height
        self._buf = bytearray(width * height * 3)

    @property
    def width(self) -> int:
        return self._w

    @property
    def height(self) -> int:
        return self._h

    def SetPixel(self, x, y, red, green, blue):
        x = int(x)
        y = int(y)
        r = _u8(red, "red")
        g = _u8(green, "green")
        b = _u8(blue, "blue")
        if 0 <= x < self._w and 0 <= y < self._h:
            i = (y * self._w + x) * 3
            self._buf[i] = r
            self._buf[i + 1] = g
            self._buf[i + 2] = b

    def Clear(self):
        self._buf[:] = bytes(len(self._buf))

    def Fill(self, red, green, blue):
        px = bytes((_u8(red, "red"), _u8(green, "green"), _u8(blue, "blue")))
        self._buf[:] = px * (self._w * self._h)

    def SetImage(self, image, offset_x=0, offset_y=0, unsafe=True):
        if image.mode != "RGB":
            raise Exception(
                "Currently, only RGB mode is supported for SetImage(). Please "
                "create images with mode 'RGB' or convert first with "
                "image = image.convert('RGB'). Pull requests to support more "
                "modes natively are also welcome :)"
            )
        ox, oy = int(offset_x), int(offset_y)
        iw, ih = image.size
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(self._w, ox + iw), min(self._h, oy + ih)
        if x0 >= x1 or y0 >= y1:
            return
        data = image.crop((x0 - ox, y0 - oy, x1 - ox, y1 - oy)).tobytes()
        row = (x1 - x0) * 3
        for j, y in enumerate(range(y0, y1)):
            i = (y * self._w + x0) * 3
            self._buf[i : i + row] = data[j * row : (j + 1) * row]


class FrameCanvas(_Canvas):
    def __init__(self, width: int, height: int):
        super().__init__(width, height)
        self.pwmBits = 11
        self.brightness = 100


class RGBMatrix(_Canvas):
    def __init__(self, rows=0, chains=0, parallel=0, options=None):
        if options is None:
            options = RGBMatrixOptions()
            if rows:
                options.rows = rows
            if chains:
                options.chain_length = chains
            if parallel:
                options.parallel = parallel
        self._options = options
        width = options.cols * options.chain_length
        height = options.rows * options.parallel
        super().__init__(width, height)
        self.brightness = options.brightness
        self.pwmBits = options.pwm_bits
        self.luminanceCorrect = True
        self._front = FrameCanvas(width, height)
        self._lock = threading.Lock()
        self._next_tick = time.monotonic()

    # Drawing on the matrix itself draws on the canvas on screen. The panel
    # shows those pixels at once, so a flusher pushes them at refresh rate.
    def SetPixel(self, x, y, red, green, blue):
        self._front.SetPixel(x, y, red, green, blue)
        self._mark_dirty()

    def Clear(self):
        self._front.Clear()
        self._mark_dirty()

    def Fill(self, red, green, blue):
        self._front.Fill(red, green, blue)
        self._mark_dirty()

    def SetImage(self, image, offset_x=0, offset_y=0, unsafe=True):
        self._front.SetImage(image, offset_x, offset_y, unsafe)
        self._mark_dirty()

    def _mark_dirty(self) -> None:
        self._dirty = True
        if getattr(self, "_flusher", None) is None:
            self._flusher = threading.Thread(target=self._flush_loop, daemon=True)
            self._flusher.start()

    def _flush_loop(self) -> None:
        while True:
            time.sleep(1 / 60)
            if self._dirty:
                self._dirty = False
                self._push(self._front)

    def CreateFrameCanvas(self):
        return FrameCanvas(self._w, self._h)

    def SwapOnVSync(self, canvas, framerate_fraction=1):
        self._wait_vsync(max(1, int(framerate_fraction)))
        with self._lock:
            previous = self._front
            self._front = canvas
        self._push(canvas)
        return previous

    def _wait_vsync(self, fraction: int) -> None:
        period = fraction / REFRESH_HZ
        now = time.monotonic()
        if self._next_tick < now - period:
            self._next_tick = now
        self._next_tick += period
        delay = self._next_tick - now
        if delay > 0:
            time.sleep(delay)

    def _push(self, canvas) -> None:
        rgb = bytes(canvas._buf)
        if (self._w, self._h) != (64, 32):
            # The hub draws 64x32; send the top-left 64x32 of other sizes.
            rows = [
                rgb[y * self._w * 3 : y * self._w * 3 + 64 * 3].ljust(64 * 3, b"\0")
                for y in range(min(32, self._h))
            ]
            rgb = b"".join(rows).ljust(64 * 32 * 3, b"\0")
        _nuggies_emu.send_frame(rgb, int(self.brightness))


from . import graphics  # noqa: E402
