#!/usr/bin/env python3
"""Fill walking minutes and meters into route/day "path" items.

Each {"go": "walk"} item gets "m" and "min", routed on foot between the
anchors around it (a stop's point, or the station of the ride before/after).
Uses the public OSRM foot server of openstreetmap.de. No key needed.

    python3 -I scripts/compute-walks.py --site japan
"""
import argparse, json, math, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOOT = "https://routing.openstreetmap.de/routed-foot/route/v1/foot/{a},{b};{c},{d}?overview=false"
cache = {}
FORCE = False


def walk(a, b):
    key = (round(a[0], 5), round(a[1], 5), round(b[0], 5), round(b[1], 5))
    if key in cache:
        return cache[key]
    if math.dist(a, b) < 0.0003:
        cache[key] = (30, 1)
        return cache[key]
    url = FOOT.format(a=a[1], b=a[0], c=b[1], d=b[0])
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "trip-guide-walks/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.load(r)
            rt = data["routes"][0]
            m = rt["distance"]
            # OSRM foot speed is ~5 km/h; keep that, round up to whole minutes
            cache[key] = (int(round(m / 10) * 10), max(1, math.ceil(rt["duration"] / 60)))
            time.sleep(1.1)
            return cache[key]
        except Exception as e:  # network hiccup or rate limit
            print("   retry", attempt + 1, e)
            time.sleep(3 * (attempt + 1))
    return None


def fill(path, pts, label):
    def ll_of(it, side):
        if it.get("stop"):
            p = pts.get(it["stop"])
            return (p["lat"], p["lng"]) if p else None
        if it.get("go") and it["go"] != "walk":
            v = it.get("toLL" if side == "prev" else "fromLL")
            return tuple(v) if v else None
        return None

    for i, it in enumerate(path):
        if it.get("go") != "walk" or ("m" in it and not FORCE):
            continue
        a = next((ll_of(path[k], "prev") for k in range(i - 1, -1, -1) if ll_of(path[k], "prev")), None)
        b = next((ll_of(path[k], "next") for k in range(i + 1, len(path)) if ll_of(path[k], "next")), None)
        if not a or not b:
            print(f"   {label}: walk #{i} has no anchors")
            continue
        res = walk(a, b)
        if res:
            it["m"], it["min"] = res
            print(f"   {label}: walk #{i} {res[0]} m, {res[1]} min")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="japan")
    ap.add_argument("--force", action="store_true", help="recompute walks that already have minutes")
    args = ap.parse_args()
    global FORCE
    FORCE = args.force
    f = ROOT / args.site / "data" / "trip.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    pts = {p["id"]: p for p in d["points"]}
    for r in d.get("routes", []):
        if r.get("path"):
            fill(r["path"], pts, r["id"])
    for day in d.get("days", []):
        if day.get("path"):
            fill(day["path"], pts, day["date"])
    f.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
