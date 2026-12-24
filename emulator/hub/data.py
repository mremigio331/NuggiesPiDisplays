"""Forced data for the emulator page.

The display processes save each real API answer under $STATE/seen/ and read
$STATE/overrides.json before calling the API (see emulator/shim/sitecustomize.py).
This module is the hub's side: list what the display has fetched, read it,
and write or remove overrides.
"""

import json
import os
import time
import urllib.request
from pathlib import Path

STATE_DIR = Path(os.environ.get("NUGGIES_EMU_STATE", "/run/nuggies-emu"))
OVERRIDES = STATE_DIR / "overrides.json"
SEEN = STATE_DIR / "seen"


def normalize(path):
    """Overrides are keyed by the part after /api, as the display asks."""
    if path is None:
        return None
    path = str(path).strip()
    if not path.startswith("/"):
        path = "/" + path
    if path == "/api" or path.startswith("/api/"):
        path = path[4:] or "/"
    return path


def load_overrides() -> dict:
    try:
        return json.loads(OVERRIDES.read_text())
    except (OSError, ValueError):
        return {}


def _write_overrides(data: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OVERRIDES.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(OVERRIDES)


def _seen_entries() -> list[dict]:
    out = []
    for f in SEEN.glob("*.json"):
        try:
            out.append(json.loads(f.read_text()))
        except (OSError, ValueError):
            continue
    return out


def listing() -> dict:
    """Paths the display fetched (newest first) and paths that are forced."""
    forced = load_overrides()
    items = {
        e["path"]: {"path": e["path"], "t": e.get("t", 0), "forced": False}
        for e in _seen_entries()
        if "path" in e
    }
    for path, entry in forced.items():
        items.setdefault(path, {"path": path, "t": entry.get("t", 0)})
        items[path]["forced"] = True
    return {
        "t": "data_list",
        "items": sorted(items.values(), key=lambda i: -i["t"]),
    }


def _fetch_live(api: str, path: str):
    """GET the path from the API now. Only local API paths, GET only."""
    if not path.startswith("/") or "//" in path or ".." in path:
        raise ValueError("bad path")
    with urllib.request.urlopen(f"{api}{path}", timeout=15) as r:
        return json.loads(r.read())


def get(path: str, api: str) -> dict:
    real = next((e for e in _seen_entries() if e.get("path") == path), None)
    forced = load_overrides().get(path)
    real_data, real_t, error = None, None, None
    if real:
        real_data, real_t = real.get("data"), real.get("t")
    else:
        try:
            real_data, real_t = _fetch_live(api, path), time.time()
        except Exception as e:
            error = str(e)
    return {
        "t": "data",
        "path": path,
        "real": real_data,
        "real_t": real_t,
        "error": error,
        "forced": forced.get("data") if forced else None,
    }


def force(path: str, data) -> None:
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("path must start with /")
    overrides = load_overrides()
    overrides[path] = {"t": time.time(), "data": data}
    _write_overrides(overrides)


def release(path: str | None) -> None:
    """Drop one override, or all of them when path is None."""
    overrides = load_overrides()
    if path is None:
        overrides = {}
    else:
        overrides.pop(path, None)
    _write_overrides(overrides)
