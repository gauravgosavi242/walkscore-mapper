#!/usr/bin/env python3
"""
Calibrate scoring algorithm against published Walk Score values.

Published anchors: official Walk Score city-level values (from walkscore.com/CA/<city>).
Tweak lib/osm_walkability.py constants, re-run, iterate until MAE < 10.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from lib.osm_walkability import (
    WalkabilityIndex,
    TransitIndex,
    fetch_amenities,
    fetch_transit_stops,
    save_amenities,
    load_amenities,
)

# Anchors: (city name, lat, lng, official walk score, official transit score)
# Lat/lng = actual city downtown / main commercial street (not centroid).
# Score values from walkscore.com/CA/<city> city-level pages.
# Note: Walk Score's CITY values are population-weighted across the whole
# municipality, including residential. Our point-based score will skew higher
# at downtowns and lower at centroids — pick a balanced location per city.
ANCHORS = [
    ("San Francisco",     37.7793, -122.4192, 88, 80),  # Civic Center-ish
    ("Oakland",           37.8044, -122.2712, 72, 56),  # downtown
    ("Berkeley",          37.8704, -122.2700, 81, 60),  # Shattuck/Center
    ("San Jose",          37.3354, -121.8910, 51, 39),  # downtown SJ
    ("Palo Alto",         37.4434, -122.1606, 67, 44),  # University Ave
    ("Mountain View",     37.3940, -122.0790, 60, 41),  # Castro St
    ("Sunnyvale",         37.3787, -122.0331, 56, 38),  # Murphy Ave
    ("Cupertino",         37.3230, -122.0322, 41, 30),  # Stevens Creek
    ("Santa Clara",       37.3541, -121.9552, 53, 38),
    ("Redwood City",      37.4852, -122.2364, 65, 47),  # downtown
    ("Daly City",         37.6879, -122.4702, 67, 60),
    ("San Mateo",         37.5660, -122.3265, 67, 47),  # downtown
    ("Fremont",           37.5485, -121.9886, 49, 32),
    ("Hayward",           37.6688, -122.0808, 60, 39),
    ("Walnut Creek",      37.8993, -122.0656, 60, 40),  # Main St
    ("Concord",           37.9780, -122.0311, 51, 35),
    ("Livermore",         37.6819, -121.7680, 49, 26),  # downtown
    ("Pleasanton",        37.6624, -121.8747, 41, 25),
    ("San Rafael",        37.9735, -122.5311, 67, 40),
    ("Santa Rosa",        38.4404, -122.7141, 49, 22),
]


def mae(pred: list[int], actual: list[int]) -> float:
    return sum(abs(p - a) for p, a in zip(pred, actual)) / len(pred)


def bias(pred: list[int], actual: list[int]) -> float:
    """Positive = over-predicting; negative = under-predicting."""
    return sum(p - a for p, a in zip(pred, actual)) / len(pred)


def city_avg_score(walk_idx, transit_idx, lat, lng):
    """
    Weighted sample: heavy weight on the downtown center, light weight on
    surrounding ring. Matches Walk Score's population-weighted methodology
    better than a single point but not as diluted as full-radius averaging.
    """
    import math
    # Center counts 3x; 4 corners at 600m count 1x each
    pts = [(lat, lng, 3.0)]
    for angle_deg in (45, 135, 225, 315):
        a = math.radians(angle_deg)
        dlat = 600 / 111320 * math.cos(a)
        dlng = 600 / (111320 * math.cos(math.radians(lat))) * math.sin(a)
        pts.append((lat + dlat, lng + dlng, 1.0))

    w_total, t_total, weight_sum = 0.0, 0.0, 0.0
    for plat, plng, w in pts:
        w_total += walk_idx.score_walk(plat, plng) * w
        t_total += transit_idx.score(plat, plng) * w
        weight_sum += w
    return int(round(w_total / weight_sum)), int(round(t_total / weight_sum))


async def main():
    bbox = {"lat_min": 37.0, "lat_max": 38.5, "lng_min": -123.0, "lng_max": -121.5}

    amenities = load_amenities()
    if amenities is None:
        print("[calibrate] no amenities cache — fetching...")
        amenities = await fetch_amenities(bbox)
        save_amenities(amenities)
    print(f"[calibrate] {len(amenities)} amenities loaded")

    stops_file = Path("data/transit_stops.json")
    if not stops_file.exists():
        print("[calibrate] no transit cache — fetching...")
        stops = await fetch_transit_stops(bbox)
        stops_file.write_text(json.dumps(stops))
    else:
        stops = json.loads(stops_file.read_text())
    print(f"[calibrate] {len(stops)} transit stops loaded")

    walk_idx = WalkabilityIndex(amenities)
    transit_idx = TransitIndex(stops)

    print(f"\n{'City':<20} {'Real W':>6} {'My W':>6} {'ΔW':>5} | "
          f"{'Real T':>6} {'My T':>6} {'ΔT':>5}")
    print("-" * 72)

    real_w, my_w, real_t, my_t = [], [], [], []
    for name, lat, lng, rw, rt in ANCHORS:
        w, t = city_avg_score(walk_idx, transit_idx, lat, lng)
        real_w.append(rw); my_w.append(w)
        real_t.append(rt); my_t.append(t)
        dw = w - rw
        dt = t - rt
        flag = "  " if abs(dw) < 15 else "!!"
        print(f"{name:<20} {rw:>6} {w:>6} {dw:>+5} | {rt:>6} {t:>6} {dt:>+5}  {flag}")

    print("-" * 72)
    print(f"Walk    MAE = {mae(my_w, real_w):.1f}    bias = {bias(my_w, real_w):+.1f}")
    print(f"Transit MAE = {mae(my_t, real_t):.1f}    bias = {bias(my_t, real_t):+.1f}")
    print(f"Walk    correlation: " +
          ("ok" if all(abs(p - a) < 15 for p, a in zip(my_w, real_w)) else "needs work"))


if __name__ == "__main__":
    asyncio.run(main())
