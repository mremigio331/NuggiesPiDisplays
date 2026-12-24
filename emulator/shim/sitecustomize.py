"""Emulator data overrides for display processes.

Python imports this file at startup because emulator/shim is on PYTHONPATH in
the container. In a display process (display/<mode>/main.py) it wraps
requests so that calls to the local API can be answered with forced data:

  - every real JSON answer from the API is saved under $STATE/seen/, so the
    emulator page can show it and offer it as a starting point;
  - if $STATE/overrides.json has an entry for the path, the display gets that
    JSON instead and the API is not called.

The API, the website and every non-display process are left alone. On a Pi
this file is never on the path.
"""

import importlib.machinery
import importlib.util
import os
import sys
from pathlib import Path


def _chain_system_sitecustomize() -> None:
    """Run the sitecustomize this file shadows (Debian ships one)."""
    here = Path(__file__).resolve().parent
    paths = [p for p in sys.path if p and Path(p).resolve() != here]
    spec = importlib.machinery.PathFinder.find_spec("sitecustomize", paths)
    if spec and spec.origin and Path(spec.origin).resolve() != Path(__file__).resolve():
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception:
            pass


def _is_display_process() -> bool:
    """True for `python3 .../display/<mode>/main.py`."""
    args = getattr(sys, "orig_argv", None) or sys.argv
    for arg in args[1:]:
        if arg.startswith("-"):
            continue
        p = Path(arg)
        return p.name == "main.py" and p.parent.parent.name == "display"
    return False


def _install() -> None:
    import json
    import time

    import requests

    state = Path(os.environ.get("NUGGIES_EMU_STATE", "/run/nuggies-emu"))
    overrides_file = state / "overrides.json"
    seen_dir = state / "seen"
    prefixes = ("http://localhost:8000/api", "http://127.0.0.1:8000/api")
    cache = {"mtime": None, "data": {}}

    def overrides() -> dict:
        try:
            mtime = overrides_file.stat().st_mtime_ns
        except OSError:
            return {}
        if mtime != cache["mtime"]:
            try:
                cache["data"] = json.loads(overrides_file.read_text())
            except (OSError, ValueError):
                cache["data"] = {}
            cache["mtime"] = mtime
        return cache["data"]

    def api_path(url: str) -> str | None:
        for prefix in prefixes:
            if url.startswith(prefix):
                return url[len(prefix) :] or "/"
        return None

    def seen_name(path: str) -> str:
        return "".join(c if c.isalnum() or c in "-_" else "_" for c in path)[:150]

    def save_seen(path: str, resp) -> None:
        if not resp.ok or "json" not in resp.headers.get("content-type", ""):
            return
        try:
            data = resp.json()
            seen_dir.mkdir(parents=True, exist_ok=True)
            tmp = seen_dir / f".{os.getpid()}.tmp"
            tmp.write_text(json.dumps({"path": path, "t": time.time(), "data": data}))
            tmp.replace(seen_dir / f"{seen_name(path)}.json")
        except Exception:
            pass

    def forced(path: str, method: str, url: str, data):
        resp = requests.Response()
        resp.status_code = 200
        resp.reason = "OK"
        resp.url = url
        resp.encoding = "utf-8"
        resp._content = json.dumps(data).encode()
        resp.headers["Content-Type"] = "application/json"
        resp.headers["X-Nuggies-Emu-Forced"] = "1"
        resp.request = requests.Request(method, url).prepare()
        return resp

    original = requests.Session.request

    def request(self, method, url, *args, **kwargs):
        path = api_path(str(url))
        if path is None or str(method).upper() != "GET":
            return original(self, method, url, *args, **kwargs)
        entry = overrides().get(path)
        if entry is not None:
            return forced(path, method, str(url), entry.get("data"))
        resp = original(self, method, url, *args, **kwargs)
        save_seen(path, resp)
        return resp

    requests.Session.request = request


_chain_system_sitecustomize()
if os.environ.get("NUGGIES_EMULATOR") == "1" and _is_display_process():
    try:
        _install()
    except Exception as e:  # never stop a display from starting
        print(f"[emulator] data overrides off: {e}", file=sys.stderr)
