"""Build a railroad's station list and line shapes from its static GTFS.

    python3 scripts/build_railroad_stations.py metronorth
    python3 scripts/build_railroad_stations.py lirr

Writes, for each railroad:
    api/data/<railroad>_stations.json   stations, their lines, lat/lon
    api/data/<railroad>_lines.json      one simplified path per line, for the map

Run it again when the railroad adds or renames a station. The zips are public
and need no key.
"""

import csv
import io
import json
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

GTFS_URLS = {
    "metronorth": "https://rrgtfsfeeds.s3.amazonaws.com/gtfsmnr.zip",
    "lirr": "https://rrgtfsfeeds.s3.amazonaws.com/gtfslirr.zip",
}
DATA = Path(__file__).resolve().parent.parent / "api" / "data"
MIN_STEP_DEG = 0.0015  # about 150 m: drop shape points closer than this


def simplify(points: list) -> list:
    kept = [points[0]]
    for lat, lon in points[1:-1]:
        plat, plon = kept[-1]
        if abs(lat - plat) + abs(lon - plon) >= MIN_STEP_DEG:
            kept.append((lat, lon))
    kept.append(points[-1])
    return [[round(a, 5), round(b, 5)] for a, b in kept]


def build_lines(zf: zipfile.ZipFile, trip_rows: list, stop_times: list) -> list:
    """Enough train paths per line to reach every station on it.

    One path is often not enough: an LIRR branch runs to Penn Station on some
    trains and to Atlantic Terminal on others. So, per line, keep taking the
    path that reaches the most stations not reached yet, until none are left.
    """
    trip_shape = {t["trip_id"]: t["shape_id"] for t in trip_rows if t.get("shape_id")}
    route_shapes = defaultdict(set)
    for t in trip_rows:
        if t.get("shape_id"):
            route_shapes[t["route_id"]].add(t["shape_id"])
    shape_stops = defaultdict(set)
    for st in stop_times:
        shape = trip_shape.get(st["trip_id"])
        if shape:
            shape_stops[shape].add(st["stop_id"])

    shapes = defaultdict(list)
    for r in rows(zf, "shapes.txt"):
        shapes[r["shape_id"]].append(
            (
                int(r["shape_pt_sequence"]),
                float(r["shape_pt_lat"]),
                float(r["shape_pt_lon"]),
            )
        )

    out = []
    for route in sorted(route_shapes, key=int):
        candidates = [sid for sid in route_shapes[route] if shapes.get(sid)]
        todo = (
            set().union(*(shape_stops[sid] for sid in candidates))
            if candidates
            else set()
        )
        picked = []
        while todo and candidates:
            best = max(
                candidates,
                key=lambda sid: (len(shape_stops[sid] & todo), len(shapes[sid])),
            )
            gain = shape_stops[best] & todo
            if not gain:
                break
            picked.append(best)
            todo -= gain
            candidates.remove(best)
        paths = [
            simplify([(a, b) for _, a, b in sorted(shapes[sid])]) for sid in picked
        ]
        if paths:
            out.append({"route_id": route, "paths": paths})
    return out


def rows(zf: zipfile.ZipFile, name: str):
    with zf.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def build(railroad: str) -> None:
    out_file = DATA / f"{railroad}_stations.json"
    lines_file = DATA / f"{railroad}_lines.json"
    with urllib.request.urlopen(GTFS_URLS[railroad], timeout=60) as resp:
        zf = zipfile.ZipFile(io.BytesIO(resp.read()))

    trip_rows = list(rows(zf, "trips.txt"))
    trip_route = {t["trip_id"]: t["route_id"] for t in trip_rows}
    lines = defaultdict(set)
    stop_times = list(rows(zf, "stop_times.txt"))
    for st in stop_times:
        route = trip_route.get(st["trip_id"])
        if route:
            lines[st["stop_id"]].add(route)

    stations = []
    for s in rows(zf, "stops.txt"):
        if s.get("location_type", "") not in ("", "0") or not lines.get(s["stop_id"]):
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
    out_file.write_text(json.dumps(stations, indent=2) + "\n")
    print(f"Wrote {len(stations)} stations to {out_file}")
    lines = build_lines(zf, trip_rows, stop_times)
    lines_file.write_text(json.dumps(lines, separators=(",", ":")) + "\n")
    pts = sum(len(p) for l in lines for p in l["paths"])
    print(f"Wrote {len(lines)} lines ({pts} points) to {lines_file}")


if __name__ == "__main__":
    names = sys.argv[1:] or list(GTFS_URLS)
    for name in names:
        if name not in GTFS_URLS:
            sys.exit(f"Unknown railroad {name!r}. Pick from: {', '.join(GTFS_URLS)}")
        build(name)
