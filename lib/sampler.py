"""
Grid sampler — uses OSM-based walkability instead of Walk Score API.
Workflow:
  1. fetch_amenities + fetch_transit_stops (2 Overpass queries — fast)
  2. Build KD-tree indices
  3. Score each grid point locally (no network)
  4. Persist to SQLite cache + scores.json
"""
import asyncio
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .cache import ScoreCache, DATA_DIR
from .osm_walkability import (
    WalkabilityIndex,
    TransitIndex,
    IntersectionIndex,
    fetch_amenities,
    fetch_transit_stops,
    fetch_intersections,
    save_amenities,
    load_amenities,
    AMENITIES_FILE,
    score_bike,
)

M_PER_DEG_LAT = 111_320.0


@dataclass
class BBox:
    lat_min: float
    lat_max: float
    lng_min: float
    lng_max: float

    def asdict(self) -> dict:
        return {"lat_min": self.lat_min, "lat_max": self.lat_max,
                "lng_min": self.lng_min, "lng_max": self.lng_max}


def build_grid(bbox: BBox, step_meters: float) -> list[tuple[float, float]]:
    """Generates a grid covering the bbox at given resolution."""
    lat_step = step_meters / M_PER_DEG_LAT
    points: list[tuple[float, float]] = []
    lat = bbox.lat_min
    while lat <= bbox.lat_max + 1e-9:
        lng_step = step_meters / (M_PER_DEG_LAT * math.cos(math.radians(lat)))
        lng = bbox.lng_min
        while lng <= bbox.lng_max + 1e-9:
            points.append((lat, lng))
            lng += lng_step
        lat += lat_step
    return points


def export_json(cache: ScoreCache) -> Path:
    out = DATA_DIR / "scores.json"
    out.write_text(json.dumps(cache.all()))
    return out


@dataclass
class SamplerState:
    running: bool = False
    phase: str = "idle"
    total: int = 0
    processed: int = 0
    cache_hits: int = 0
    api_calls: int = 0
    errors: int = 0
    last_error: str | None = None
    started_at: int | None = None
    finished_at: int | None = None
    amenities_count: int = 0
    transit_count: int = 0
    intersection_count: int = 0

    def as_dict(self, cached: int = 0) -> dict:
        return {
            "running": self.running,
            "phase": self.phase,
            "total": self.total,
            "processed": self.processed,
            "cacheHits": self.cache_hits,
            "apiCalls": self.api_calls,
            "errors": self.errors,
            "lastError": self.last_error,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "amenitiesCount": self.amenities_count,
            "transitCount": self.transit_count,
            "intersectionCount": self.intersection_count,
            "cached": cached,
        }


class Sampler:
    def __init__(self, bbox: BBox, step_meters: float, **kwargs):
        # accept legacy api_key kwarg silently (no longer needed)
        self.bbox = bbox
        self.step_meters = step_meters
        self.cache = ScoreCache()
        self.state = SamplerState()
        self._abort = False

    def status(self) -> dict:
        return self.state.as_dict(cached=self.cache.count())

    def stop(self):
        self._abort = True

    async def run(self, on_progress: Callable | None = None, force_refetch: bool = False):
        if self.state.running:
            raise RuntimeError("Sampler already running")

        points = build_grid(self.bbox, self.step_meters)

        # Step-aware cache: wipe stale points if grid resolution changed.
        # Without this, mixed-density rows (old 1km + new 500m) coexist in cache
        # and render as overlapping heatmaps with grid artifacts.
        prev_step = self.cache.get_meta("step_meters")
        cur_step = str(self.step_meters)
        if prev_step is not None and prev_step != cur_step:
            self.cache.clear_scores()
        self.cache.set_meta("step_meters", cur_step)

        self.state = SamplerState(
            running=True,
            phase="fetching_amenities",
            total=len(points),
            started_at=int(time.time() * 1000),
        )
        self._abort = False

        try:
            # Phase 1: fetch amenities (cache-first)
            amenities = None if force_refetch else load_amenities()
            if amenities is None:
                amenities = await fetch_amenities(self.bbox.asdict())
                save_amenities(amenities)
                self.state.api_calls += 1
            self.state.amenities_count = len(amenities)
            if on_progress:
                on_progress(self.status())

            # Phase 2: fetch transit stops
            self.state.phase = "fetching_transit"
            stops_file = DATA_DIR / "transit_stops.json"
            if force_refetch or not stops_file.exists():
                stops = await fetch_transit_stops(self.bbox.asdict())
                stops_file.write_text(json.dumps(stops))
                self.state.api_calls += 1
            else:
                stops = json.loads(stops_file.read_text())
            self.state.transit_count = len(stops)
            if on_progress:
                on_progress(self.status())

            # Phase 3: fetch intersection nodes
            self.state.phase = "fetching_intersections"
            intersections_file = DATA_DIR / "intersections.json"
            if force_refetch or not intersections_file.exists():
                intersections = await fetch_intersections(self.bbox.asdict())
                intersections_file.write_text(json.dumps(intersections))
                self.state.api_calls += 1
            else:
                intersections = json.loads(intersections_file.read_text())
            self.state.intersection_count = len(intersections)
            if on_progress:
                on_progress(self.status())

            # Phase 4: build indices
            self.state.phase = "scoring"
            walk_idx = WalkabilityIndex(amenities)
            transit_idx = TransitIndex(stops)
            intersection_idx = IntersectionIndex(intersections)

            # Phase 5: score grid
            for lat, lng in points:
                if self._abort:
                    break
                cached = self.cache.get(lat, lng)
                if cached and cached["walk"] is not None and not force_refetch:
                    self.state.cache_hits += 1
                else:
                    try:
                        walk = walk_idx.score_walk(lat, lng, intersection_idx=intersection_idx)
                        transit = transit_idx.score(lat, lng)
                        bike = score_bike(lat, lng, walk_idx)
                        self.cache.put(lat, lng, walk, transit, bike)
                    except Exception as exc:
                        self.state.errors += 1
                        self.state.last_error = str(exc)
                self.state.processed += 1
                if on_progress and self.state.processed % 500 == 0:
                    on_progress(self.status())

            export_json(self.cache)
            self.state.phase = "done"
        except Exception as exc:
            self.state.errors += 1
            self.state.last_error = str(exc)
            self.state.phase = "error"
        finally:
            self.state.running = False
            self.state.finished_at = int(time.time() * 1000)

        return self.status()
