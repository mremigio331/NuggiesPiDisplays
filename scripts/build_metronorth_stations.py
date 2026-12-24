"""Build the Metro-North station list and line shapes from the static GTFS.

    api/data/metronorth_stations.json   stations, their lines, lat/lon
    api/data/metronorth_lines.json      one simplified path per line, for the map

Run it again when Metro-North adds or renames a station:

    python3 scripts/build_metronorth_stations.py

It downloads the public zip (no key needed), keeps every station with the
lines that stop there, and writes a small JSON file the API loads at start.
"""

import csv
import io
import json
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

GTFS_URL = "https://rrgtfsfeeds.s3.amazonaws.com/gtfsmnr.zip"
DATA = Path(__file__).resolve().parent.parent / "api" / "data"
OUT = DATA / "metronorth_stations.json"
LINES_OUT = DATA / "metronorth_lines.json"
MIN_STEP_DEG = 0.0015  # about 150 m: drop shape points closer than this


def simplify(points: list) -> list:
    kept = [points[0]]
    for lat, lon in points[1:-1]:
        plat, plon = kept[-1]
        if abs(lat - plat) + abs(lon - plon) >= MIN_STEP_DEG:
            kept.append((lat, lon))
    kept.append(points[-1])
    return [[round(a, 5), round(b, 5)] for a, b in kept]


def build_lines(zf: zipfile.ZipFile, trip_rows: list) -> list:
    """The longest shape of each route, which covers the whole line."""
    shape_route = {t["shape_id"]: t["route_id"] for t in trip_rows if t.get("shape_id")}
    shapes = defaultdict(list)
    for r in rows(zf, "shapes.txt"):
        shapes[r["shape_id"]].append(
            (
                int(r["shape_pt_sequence"]),
                float(r["shape_pt_lat"]),
                float(r["shape_pt_lon"]),
            )
        )
    best = {}
    for sid, pts in shapes.items():
        route = shape_route.get(sid)
        if route and len(pts) > len(best.get(route, [])):
            best[route] = pts
    return [
        {"route_id": route, "path": simplify([(a, b) for _, a, b in sorted(pts)])}
        for route, pts in sorted(best.items(), key=lambda kv: int(kv[0]))
    ]


def rows(zf: zipfile.ZipFile, name: str):
    with zf.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def main() -> None:
    with urllib.request.urlopen(GTFS_URL, timeout=60) as resp:
        zf = zipfile.ZipFile(io.BytesIO(resp.read()))

    trip_rows = list(rows(zf, "trips.txt"))
    trip_route = {t["trip_id"]: t["route_id"] for t in trip_rows}
    lines = defaultdict(set)
    for st in rows(zf, "stop_times.txt"):
        route = trip_route.get(st["trip_id"])
        if route:
            lines[st["stop_id"]].add(route)

    stations = []
    for s in rows(zf, "stops.txt"):
        if s.get("location_type") not in ("", "0") or not lines.get(s["stop_id"]):
            continue
        stations.append(
            {
                "id": s["stop_id"],
                "name": s["stop_name"].strip(),
                "lat": round(float(s["stop_lat"]), 6),
                "lon": round(float(s["stop_lon"]), 6),
                "lines": sorted(lines[s["stop_id"]], key=int),
            }
        )
    stations.sort(key=lambda s: s["name"])
    OUT.write_text(json.dumps(stations, indent=2) + "\n")
    print(f"Wrote {len(stations)} stations to {OUT}")
    lines = build_lines(zf, trip_rows)
    LINES_OUT.write_text(json.dumps(lines, separators=(",", ":")) + "\n")
    pts = sum(len(l["path"]) for l in lines)
    print(f"Wrote {len(lines)} lines ({pts} points) to {LINES_OUT}")


if __name__ == "__main__":
    main()
