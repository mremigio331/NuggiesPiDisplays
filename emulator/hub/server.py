"""Emulator hub: the glue between the emulated hardware and the browser.

  display process --UDP frame--> hub --WebSocket--> browser (LED panel)
  API (fake GPIO) --UDP pins---> hub --WebSocket--> browser (power LED ring)
  browser button --WebSocket---> hub --UDP--------> API (fake GPIO input)

Serves the page on HTTP and the socket on /ws, same port. Runs inside the
emulator container; the host publishes the port on 127.0.0.1 only.
"""

import asyncio
import json
import logging
import os
import struct
import sys
import time
import urllib.request
from pathlib import Path

from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.http11 import Response

import data  # noqa: E402  (emulator/hub/data.py)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))
import constants as C  # noqa: E402  (pin numbers, same file the API uses)

WEB = Path(__file__).resolve().parent / "web"
HTTP_PORT = int(os.environ.get("NUGGIES_EMU_HTTP_PORT", "8090"))
HUB_PORT = int(os.environ.get("NUGGIES_EMU_HUB_PORT", "7701"))
GPIO_PORT = int(os.environ.get("NUGGIES_EMU_GPIO_PORT", "7702"))
STATE_DIR = Path(os.environ.get("NUGGIES_EMU_STATE", "/run/nuggies-emu"))
HALTED = STATE_DIR / "halted"
API = "http://127.0.0.1:8000/api"
FRAME_LEN = 64 * 32 * 3
SEND_FPS = 60

logging.basicConfig(level=logging.INFO, format="%(asctime)s hub: %(message)s")
log = logging.getLogger("hub")

BUTTONS = {
    "btn1": C.BUTTON_1_PIN,
    "btn2": C.BUTTON_2_PIN,
    "power": C.POWER_BUTTON_PIN,
}
LED = (
    C.POWER_LED_ANODE_PIN,
    C.POWER_LED_RED_PIN,
    C.POWER_LED_GREEN_PIN,
    C.POWER_LED_BLUE_PIN,
)


class Hub:
    def __init__(self):
        self.clients: set = set()
        self.frame: bytes | None = None  # last packet from a display
        self.frame_pid = 0
        self.frame_seq = 0
        self.sent_seq: dict = {}
        self.fps_count = 0
        self.fps = 0.0
        self.pins: dict[int, dict] = {}
        self.led = [0.0, 0.0, 0.0]
        self.pressed: set[int] = set()
        self.udp = None

    # --- from the emulated hardware -------------------------------------
    def on_udp(self, data: bytes) -> None:
        if data[:2] == b"NF":
            self.frame = data
            self.frame_pid = struct.unpack(">I", data[4:8])[0]
            self.frame_seq += 1
            self.fps_count += 1
            return
        try:
            msg = json.loads(data)
        except ValueError:
            return
        if msg.get("t") == "pins":
            for pin, st in msg["pins"].items():
                self.pins[int(pin)] = st
            self.update_led()
        elif msg.get("t") == "gpio_ready":
            # The API (re)started: put held buttons back in its pin state.
            for pin in self.pressed:
                self.send_pin(pin, 0)
        elif msg.get("t") == "event":
            log.info(f"event: {msg.get('text')}")
            self.broadcast({"t": "event", "text": msg.get("text", "")})

    def update_led(self) -> None:
        anode, *cathodes = LED

        def lit(pin: int) -> float:
            p = self.pins.get(pin)
            if not p:
                return 0.0
            if p.get("duty") is not None:
                return max(0.0, min(1.0, (100 - p["duty"]) / 100))
            return 1.0 if p.get("level") == 0 else 0.0

        a = self.pins.get(anode)
        on = bool(a and a.get("level") == 1)
        led = [round(lit(c), 3) if on else 0.0 for c in cathodes]
        if HALTED.exists():
            led = [0.0, 0.0, 0.0]
        if led != self.led:
            self.led = led
            self.broadcast({"t": "led", "rgb": led})

    # --- from the browser -----------------------------------------------
    def send_pin(self, pin: int, level: int) -> None:
        if self.udp:
            self.udp.sendto(
                json.dumps({"pin": pin, "level": level}).encode(),
                ("127.0.0.1", GPIO_PORT),
            )

    async def on_button(self, name: str, down: bool) -> None:
        pins = [C.BUTTON_1_PIN, C.BUTTON_2_PIN] if name == "both" else [BUTTONS[name]]
        if HALTED.exists():
            # A halted Pi boots on a GPIO 3 press; nothing else is alive.
            if name == "power" and down:
                log.info("power pressed while halted -> boot")
                HALTED.unlink(missing_ok=True)
                self.broadcast({"t": "event", "text": "Booting"})
            return
        for i, pin in enumerate(pins):
            if down:
                self.pressed.add(pin)
            else:
                self.pressed.discard(pin)
            self.send_pin(pin, 0 if down else 1)
            if i == 0 and len(pins) > 1:
                await asyncio.sleep(0.02)  # fingers never land at once

    def broadcast(self, msg) -> None:
        data = json.dumps(msg) if isinstance(msg, dict) else msg
        for ws in list(self.clients):
            asyncio.ensure_future(self._safe_send(ws, data))

    async def _safe_send(self, ws, data) -> None:
        try:
            await ws.send(data)
        except Exception:
            pass

    # --- loops ------------------------------------------------------------
    async def frame_pump(self) -> None:
        """Send the newest frame to each browser, dropping stale ones."""
        while True:
            await asyncio.sleep(1 / SEND_FPS)
            if self.frame is None:
                continue
            for ws in list(self.clients):
                if self.sent_seq.get(ws) != self.frame_seq:
                    self.sent_seq[ws] = self.frame_seq
                    asyncio.ensure_future(self._safe_send(ws, self.frame))

    async def status_loop(self) -> None:
        """Blank the panel when its display process dies (the real library
        clears the panel on exit), and report API and display state."""
        last = None
        while True:
            await asyncio.sleep(0.25)
            alive = False
            if self.frame_pid:
                try:
                    os.kill(self.frame_pid, 0)
                    alive = True
                except OSError:
                    alive = False
            if not alive and self.frame is not None:
                self.frame = None
                self.frame_pid = 0
                self.broadcast({"t": "blank"})
            self.update_led()
            elapsed = time.monotonic() - getattr(self, "_fps_t", 0)
            if elapsed >= 1:
                self.fps = self.fps_count / elapsed
                self.fps_count = 0
                self._fps_t = time.monotonic()
            status = {
                "t": "status",
                "halted": HALTED.exists(),
                "display": alive,
                "fps": round(self.fps, 1),
            }
            if status != last:
                last = status
                self.broadcast(status)


hub = Hub()


class _Udp(asyncio.DatagramProtocol):
    def datagram_received(self, data, addr):
        hub.on_udp(data)


def _api_post(path: str) -> str:
    req = urllib.request.Request(f"{API}{path}", method="POST", data=b"")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return f"{path}: {r.status}"
    except Exception as e:
        return f"{path}: {e}"


async def on_data(ws, msg) -> None:
    """Forced-data requests from the page (see data.py)."""
    kind = msg["t"]
    path = data.normalize(msg.get("path"))
    try:
        if kind == "data_list":
            await ws.send(json.dumps(data.listing()))
            return
        if kind == "data_get":
            reply = await asyncio.to_thread(data.get, path, API)
            await ws.send(json.dumps(reply))
            return
        if kind == "data_force":
            data.force(path, msg.get("data"))
            text = f"forced {path}"
        elif kind == "data_release":
            data.release(path)
            text = f"released {path or 'all forced data'}"
        else:
            return
    except Exception as e:
        await ws.send(json.dumps({"t": "event", "text": f"{kind} failed: {e}"}))
        return
    log.info(text)
    hub.broadcast({"t": "event", "text": text})
    hub.broadcast(data.listing())
    if msg.get("restart"):
        # The display reads the new data on its next fetch; a restart makes
        # that now instead of up to a minute later.
        result = await asyncio.to_thread(_api_post, "/system/restart-display")
        hub.broadcast({"t": "event", "text": result})


async def handler(ws):
    hub.clients.add(ws)
    await ws.send(json.dumps({"t": "led", "rgb": hub.led}))
    if hub.frame:
        await ws.send(hub.frame)
    try:
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if msg.get("t") == "button" and msg.get("name") in (*BUTTONS, "both"):
                await hub.on_button(msg["name"], bool(msg.get("down")))
            elif msg.get("t") == "restart_display":
                text = await asyncio.to_thread(_api_post, "/system/restart-display")
                await ws.send(json.dumps({"t": "event", "text": text}))
            elif msg.get("t", "").startswith("data_"):
                await on_data(ws, msg)
    finally:
        hub.clients.discard(ws)
        hub.sent_seq.pop(ws, None)
        # A closed tab must not leave a button held down.
        if not hub.clients:
            for pin in list(hub.pressed):
                hub.send_pin(pin, 1)
            hub.pressed.clear()


TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


def process_request(connection, request):
    path = request.path.split("?")[0]
    if path == "/ws":
        return None
    if path == "/config.json":
        body = json.dumps(
            {
                "website": os.environ.get("NUGGIES_EMU_WEBSITE_URL", ""),
                "api": os.environ.get("NUGGIES_EMU_API_URL", ""),
                "modes": C.DISPLAY_MODES,
            }
        ).encode()
        return Response(
            200, "OK", Headers([("Content-Type", "application/json")]), body
        )
    name = "index.html" if path in ("", "/") else path.lstrip("/")
    file = (WEB / name).resolve()
    if WEB not in file.parents or not file.is_file():
        return Response(404, "Not Found", Headers(), b"not found")
    headers = Headers(
        [
            ("Content-Type", TYPES.get(file.suffix, "application/octet-stream")),
            ("Cache-Control", "no-store"),
        ]
    )
    return Response(200, "OK", headers, file.read_bytes())


async def main():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    loop = asyncio.get_running_loop()
    hub.udp, _ = await loop.create_datagram_endpoint(
        _Udp, local_addr=("127.0.0.1", HUB_PORT)
    )
    asyncio.create_task(hub.frame_pump())
    asyncio.create_task(hub.status_loop())
    # 0.0.0.0 inside the container only; run.sh publishes it on 127.0.0.1.
    async with serve(
        handler, "0.0.0.0", HTTP_PORT, process_request=process_request
    ) as server:
        log.info(f"emulator page on :{HTTP_PORT}")
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
