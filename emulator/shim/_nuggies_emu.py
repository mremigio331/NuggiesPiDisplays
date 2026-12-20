"""Link from the emulator shims (fake rgbmatrix, fake RPi.GPIO) to the hub.

Everything is fire-and-forget UDP on 127.0.0.1 inside the emulator container,
so a missing hub never blocks or crashes the code under test.

Packets sent to the hub (HUB_PORT):
  frame:  b"NF" + version(1) + brightness(1) + pid(4, big endian)
          + mode_len(1) + mode(ascii) + 64*32*3 RGB bytes
  json:   b"{...}" — GPIO pin state, stub events
"""

import json
import os
import socket
import struct
import sys
from pathlib import Path

HUB_HOST = "127.0.0.1"
HUB_PORT = int(os.environ.get("NUGGIES_EMU_HUB_PORT", "7701"))
GPIO_PORT = int(os.environ.get("NUGGIES_EMU_GPIO_PORT", "7702"))

_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)


def mode_name() -> str:
    """Display mode of this process, from display/<mode>/main.py."""
    try:
        return Path(sys.argv[0]).resolve().parent.name[:32]
    except Exception:
        return "?"


def send_frame(rgb: bytes, brightness: int) -> None:
    mode = mode_name().encode("ascii", "replace")
    header = b"NF" + struct.pack(
        ">BBIB", 1, max(0, min(100, brightness)), os.getpid(), len(mode)
    )
    try:
        _sock.sendto(header + mode + rgb, (HUB_HOST, HUB_PORT))
    except OSError:
        pass


def send_json(payload: dict) -> None:
    try:
        _sock.sendto(json.dumps(payload).encode(), (HUB_HOST, HUB_PORT))
    except OSError:
        pass
