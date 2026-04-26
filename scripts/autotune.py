#!/usr/bin/env python3
"""
Auto-tune CATEGORIES weights + transit scaling against scraped Walk Score
ground truth (data/scrape_anchors.json). Optimizes single-point predictions
(no city-avg sampling) since ground truth is per-coordinate.

Output: print updated CATEGORIES dict + transit divisor — copy into
lib/osm_walkability.py.
"""
import asyncio
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
from scipy.optimize import minimize
from dotenv import load_dotenv
load_dotenv()

from lib import osm_walkability as ow


def compute_features(walk_idx, lat, lng, intersection_idx=None):
    """Per-category sum-of-decay-weighted matches at (lat,lng) + intersection density."""
    if not walk_idx.tree:
        return {c: 0.0 for c in ow.CATEGORIES}, 0
    x, y = walk_idx._project(lat, lng)
    idxs = walk_idx.tree.query_ball_point((x, y), r=ow.ONE_MILE_M)
    feats = {c: 0.0 for c in ow.CATEGORIES}
    for i in idxs:
        a = walk_idx.amenities[i]
        d = ow.haversine_m(lat, lng, a["lat"], a["lng"])
        w = ow.distance_decay(d)
        if w > 0 and a["category"] in feats:
            feats[a["category"]] += w
    n_int = intersection_idx.density(lat, lng) if intersection_idx else 0
    return feats, n_int


def score_with_weights(features, max_counts, max_points):
    total = 0.0
    cats = list(features.keys())
    total_max = sum(max_points)
    for i, cat in enumerate(cats):
        n = features[cat]
        saturation = min(1.0, n / max_counts[i])
        total += saturation * max_points[i]
    return (total / total_max) * 100


def transit_count_at(transit_idx, lat, lng, radius_m):
    if not transit_idx.tree:
        return 0
    x, y = transit_idx._project(lat, lng)
    return len(transit_idx.tree.query_ball_point((x, y), r=radius_m))


async def main():
    bbox = {"lat_min": 37.0, "lat_max": 38.5, "lng_min": -123.0, "lng_max": -121.5}
    amenities = ow.load_amenities() or await ow.fetch_amenities(bbox)
    walk_idx = ow.WalkabilityIndex(amenities)

    stops_file = Path("data/transit_stops.json")
    stops = json.loads(stops_file.read_text())
    transit_idx = ow.TransitIndex(stops)

    inter_file = Path("data/intersections.json")
    intersection_idx = None
    if inter_file.exists():
        intersections = json.loads(inter_file.read_text())
        intersection_idx = ow.IntersectionIndex(intersections)
        print(f"[autotune] using {len(intersections)} intersections")

    raw = json.loads(Path("data/scrape_anchors.json").read_text())
    walk_anchors = [(r["lat"], r["lng"], r["walk"]) for r in raw if r.get("walk") is not None]
    transit_anchors = [(r["lat"], r["lng"], r["transit"]) for r in raw if r.get("transit") is not None]
    print(f"[autotune] {len(walk_anchors)} walk anchors, {len(transit_anchors)} transit anchors")

    # Pre-compute walk features
    print("[autotune] precomputing walk features...")
    cats = list(ow.CATEGORIES.keys())
    feature_arrays = []
    intersection_counts = []
    targets_w = []
    for lat, lng, rw in walk_anchors:
        f, n_int = compute_features(walk_idx, lat, lng, intersection_idx)
        feature_arrays.append([f[c] for c in cats])
        intersection_counts.append(n_int)
        targets_w.append(rw)
    F = np.array(feature_arrays)
    INT = np.array(intersection_counts, dtype=float)
    targets_w = np.array(targets_w, dtype=float)
    n_cats = len(cats)

    def density_mult(n_arr, low_mult, knee_n, knee_mult):
        """Piecewise: 0→low_mult, knee_n→knee_mult, then capped at knee_mult."""
        below = np.clip(n_arr / knee_n, 0, 1)
        return low_mult + below * (knee_mult - low_mult)

    def predict_walk(params):
        max_counts = params[:n_cats]
        max_points = params[n_cats:n_cats * 2]
        low_mult = params[n_cats * 2]
        knee_n = params[n_cats * 2 + 1]
        knee_mult = params[n_cats * 2 + 2]
        sat = np.clip(F / max_counts, 0, 1)
        score_unscaled = sat @ max_points
        base = score_unscaled / np.sum(max_points) * 100
        mult = density_mult(INT, low_mult, knee_n, knee_mult)
        return np.clip(base * mult, 0, 100)

    def obj_walk(params):
        preds = predict_walk(params)
        mae = np.mean(np.abs(preds - targets_w))
        max_points = params[n_cats:n_cats * 2]
        spread_pen = 0.005 * np.var(max_points)
        return mae + spread_pen

    # Initial: current weights + intersection density params
    # density_mult: low_mult (n=0), knee_n, knee_mult
    init_density = [0.5, 50.0, 1.0]  # initial guess
    x0 = np.array(
        [ow.CATEGORIES[c]["max_count"] for c in cats]
        + [ow.CATEGORIES[c]["max_points"] for c in cats]
        + init_density,
        dtype=float,
    )
    bounds = (
        [(0.5, 80.0)] * n_cats          # max_counts
        + [(0.5, 25.0)] * n_cats        # max_points
        + [(0.0, 1.0),                  # low_mult: 0 to 1
           (10.0, 300.0),               # knee_n
           (0.5, 1.5)]                  # knee_mult
    )

    print(f"[autotune] walk initial MAE = {np.mean(np.abs(predict_walk(x0) - targets_w)):.2f}")

    best_w = None
    starts = [
        x0,
        np.concatenate([np.array([3] * n_cats + [9] * n_cats, dtype=float), [0.3, 30, 1.0]]),
        np.concatenate([np.array([8] * n_cats + [9] * n_cats, dtype=float), [0.5, 50, 1.1]]),
        np.concatenate([np.array([15] * n_cats + [9] * n_cats, dtype=float), [0.4, 80, 1.0]]),
        np.concatenate([np.array([5] * n_cats + [12] * n_cats, dtype=float), [0.6, 40, 1.0]]),
        np.concatenate([np.array([20] * n_cats + [5] * n_cats, dtype=float), [0.7, 100, 1.05]]),
        np.concatenate([np.array([2] * n_cats + [15] * n_cats, dtype=float), [0.2, 60, 1.0]]),
    ]
    for i, x_start in enumerate(starts):
        # Nelder-Mead first
        res_nm = minimize(
            obj_walk, x_start, method="Nelder-Mead",
            options={"xatol": 0.2, "fatol": 0.02, "maxiter": 5000, "adaptive": True},
        )
        x_clip = np.clip(res_nm.x, [b[0] for b in bounds], [b[1] for b in bounds])
        res_lb = minimize(
            obj_walk, x_clip, method="L-BFGS-B", bounds=bounds,
            options={"ftol": 1e-7, "maxiter": 1000},
        )
        actual_mae = np.mean(np.abs(predict_walk(res_lb.x) - targets_w))
        print(f"  start #{i+1}: tuned MAE = {actual_mae:.2f}")
        if best_w is None or actual_mae < (np.mean(np.abs(predict_walk(best_w) - targets_w))):
            best_w = res_lb.x

    final_walk_mae = np.mean(np.abs(predict_walk(best_w) - targets_w))
    final_walk_bias = np.mean(predict_walk(best_w) - targets_w)
    final_max_counts = best_w[:n_cats]
    final_max_points = best_w[n_cats:n_cats * 2]
    final_low_mult = best_w[n_cats * 2]
    final_knee_n = best_w[n_cats * 2 + 1]
    final_knee_mult = best_w[n_cats * 2 + 2]

    print(f"\n[autotune] WALK final MAE = {final_walk_mae:.2f}, bias = {final_walk_bias:+.2f}")
    print()
    print("CATEGORIES = {")
    for i, cat in enumerate(cats):
        mc = round(final_max_counts[i], 1)
        mp = round(final_max_points[i], 1)
        print(f'    "{cat}": {{"max_count": {mc}, "max_points": {mp}}},')
    print("}")
    print(f"# total = {sum(final_max_points):.1f}")
    print()
    print(f"# Intersection density multiplier (insert into intersection_density_multiplier):")
    print(f"#   n=0    -> {final_low_mult:.3f}")
    print(f"#   n={int(final_knee_n):<4} -> {final_knee_mult:.3f}")
    print(f"#   n>knee -> {final_knee_mult:.3f}")
    print(f"low_mult = {final_low_mult:.3f}")
    print(f"knee_n   = {final_knee_n:.1f}")
    print(f"knee_mult= {final_knee_mult:.3f}")

    # Tune transit: just one parameter (the multiplier in sqrt(n) * k)
    print("\n[autotune] tuning transit...")
    counts = np.array([transit_count_at(transit_idx, lat, lng, 805)
                       for lat, lng, _ in transit_anchors])
    targets_t = np.array([rt for _, _, rt in transit_anchors], dtype=float)

    def transit_score(k, radius_m_scale=1.0):
        return np.clip(np.sqrt(counts) * k, 0, 100)

    def obj_t(k_arr):
        return float(np.mean(np.abs(transit_score(k_arr[0]) - targets_t)))

    res_t = minimize(obj_t, [5.0], method="Nelder-Mead",
                     options={"xatol": 0.01, "fatol": 0.005, "maxiter": 200})
    k_tuned = res_t.x[0]
    final_t_preds = transit_score(k_tuned)
    print(f"[autotune] TRANSIT k = {k_tuned:.2f}  MAE = {np.mean(np.abs(final_t_preds - targets_t)):.2f}, "
          f"bias = {np.mean(final_t_preds - targets_t):+.2f}")
    print(f"  Replace `math.sqrt(n) * 5` with `math.sqrt(n) * {k_tuned:.2f}` in TransitIndex.score")


if __name__ == "__main__":
    asyncio.run(main())
