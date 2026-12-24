"""The Transit display: one LED mode ("mta") that shows one agency at a time.

settings.json:
    "transit": {
        "agency": "mta" | "metronorth" | "lirr" | "soundtransit" | "ferry",
        "metronorth": {...},     # helpers/railroad.py
        "lirr": {...},           # helpers/railroad.py
        "soundtransit": {...},   # helpers/soundtransit.py
        "ferry": {...}           # helpers/ferries.py
    }

The internal display mode stays "mta" so saved settings, schedules, cycles and
the Homebridge plugin keep working. Only the website label says "Transit".
API keys live in settings.json only, and public_view() never returns them.
"""

from helpers import ferries
from helpers.railroad import RAILROADS
from helpers import soundtransit
from helpers.config import read_settings, write_settings

AGENCIES = ("mta", "metronorth", "lirr", "soundtransit", "ferry")


def normalize_transit(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    agency = raw.get("agency")
    return {
        "agency": agency if agency in AGENCIES else "mta",
        **{k: rr.normalize(raw.get(k)) for k, rr in RAILROADS.items()},
        "soundtransit": soundtransit.normalize_soundtransit(raw.get("soundtransit")),
        "ferry": ferries.normalize_ferry(raw.get("ferry")),
    }


def read_transit() -> dict:
    return normalize_transit(read_settings().get("transit"))


def save_transit(transit: dict) -> None:
    settings = read_settings()
    settings["transit"] = normalize_transit(transit)
    write_settings(settings)


def public_view(transit: dict) -> dict:
    """What the website and display see. Keys are replaced by has_key."""
    return {
        "agency": transit["agency"],
        **{k: rr.public(transit[k]) for k, rr in RAILROADS.items()},
        "soundtransit": soundtransit.public_soundtransit(transit["soundtransit"]),
        "ferry": ferries.public_ferry(transit["ferry"]),
    }


AGENCY_LABELS = {
    "mta": "NYC Subway",
    "metronorth": "Metro-North",
    "lirr": "LIRR",
    "ferry": "WA Ferries",
    "soundtransit": "Sound Transit",
}


def agency_options() -> list:
    """Agencies a cycle or schedule can pick: NYC Subway, Metro-North and
    LIRR always, the others once their key is saved."""
    transit = read_transit()
    keys = {
        "mta": True,
        "metronorth": True,
        "lirr": True,
        "ferry": bool(transit["ferry"]["access_code"]),
        "soundtransit": bool(transit["soundtransit"]["api_key"]),
    }
    return [{"key": a, "label": AGENCY_LABELS[a]} for a in AGENCIES if keys[a]]


def set_agency(agency) -> bool:
    """Save the agency for the next Transit display start. True if it changed."""
    if agency not in {o["key"] for o in agency_options()}:
        return False
    transit = read_transit()
    if transit["agency"] == agency:
        return False
    transit["agency"] = agency
    save_transit(transit)
    return True
