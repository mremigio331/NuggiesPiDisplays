"""Device Info mode: the device's name and address, plus a few live stats.

Settings live in settings.json under "device_info". normalize() fills in
anything missing or bad, so settings saved by older versions still load.
"""

import socket

from helpers.config import read_settings, write_settings
from helpers.health import snapshot

SECTION = "device_info"
# Stats the panel can show. The panel has room for two.
STATS = ("temp", "cpu", "memory", "disk", "uptime")
PANEL_SLOTS = 2
TEMP_UNITS = ("fahrenheit", "celsius")
DEFAULT_STATS = ["temp", "cpu"]


def normalize(raw, settings: dict | None = None) -> dict:
    """A valid device_info section from whatever is on disk.

    A missing temp unit follows the Weather units, so a device set up in
    Celsius shows Celsius here too.
    """
    raw = raw if isinstance(raw, dict) else {}
    stats = (
        [s for s in raw.get("stats", []) if s in STATS]
        if isinstance(raw.get("stats"), list)
        else []
    )
    stats = list(dict.fromkeys(stats))[:PANEL_SLOTS]  # no repeats
    for s in DEFAULT_STATS + list(STATS):
        if len(stats) >= PANEL_SLOTS:
            break
        if s not in stats:
            stats.append(s)
    unit = raw.get("temp_unit")
    if unit not in TEMP_UNITS:
        weather = (settings or {}).get("weather", {})
        unit = (
            weather.get("units") if weather.get("units") in TEMP_UNITS else "fahrenheit"
        )
    return {"stats": stats, "temp_unit": unit}


def read() -> dict:
    settings = read_settings()
    return normalize(settings.get(SECTION), settings)


def write(update: dict) -> dict:
    settings = read_settings()
    merged = {**normalize(settings.get(SECTION), settings), **update}
    section = normalize(merged, settings)
    settings[SECTION] = section
    write_settings(settings)
    return section


def local_ip() -> str | None:
    """The IPv4 address other devices on the home network use to reach this one.

    Connecting a UDP socket sends nothing; it only asks the kernel which
    address it would use to leave the device.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))  # TEST-NET-1, never routed
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


async def current() -> dict:
    """Live name, address and stats, plus the panel settings."""
    hostname = socket.gethostname()
    return {
        "hostname": hostname,
        "mdns_name": f"{hostname}.local",
        "ip": local_ip(),
        "stats": await snapshot(),
        "settings": read(),
    }
