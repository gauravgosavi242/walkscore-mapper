import asyncio
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .cache import ScoreCache, DATA_DIR
from .walkscore import fetch_score

M_PER_DEG_LAT = 111_320.0


@dataclass
class BBox:
    lat_min: float
    lat_max: float
    lng_min: float
    lng_max: float


def build_grid(bbox: BBox, step_meters: float) -> list[tuple[float, float]]:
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
    total: int = 0
    processed: int = 0
    cache_hits: int = 0
    api_calls: int = 0
    errors: int = 0
    last_error: str | None = None
    started_at: int | None = None
    finished_at: int | None = None

    def as_dict(self, cached: int = 0) -> dict:
        return {
            "running": self.running,
            "total": self.total,
            "processed": self.processed,
            "cacheHits": self.cache_hits,
            "apiCalls": self.api_calls,
            "errors": self.errors,
            "lastError": self.last_error,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "cached": cached,
        }


class Sampler:
    def __init__(self, api_key: str, bbox: BBox, step_meters: float, delay_ms: int):
        self.api_key = api_key
        self.bbox = bbox
        self.step_meters = step_meters
        self.delay_s = delay_ms / 1000.0
        self.cache = ScoreCache()
        self.state = SamplerState()
        self._abort = False
        self._task: asyncio.Task | None = None

    def status(self) -> dict:
        return self.state.as_dict(cached=self.cache.count())

    def stop(self):
        self._abort = True

    async def run(self, on_progress: Callable | None = None):
        if self.state.running:
            raise RuntimeError("Sampler already running")
        if not self.api_key:
            raise RuntimeError("WALKSCORE_API_KEY missing")

        points = build_grid(self.bbox, self.step_meters)
        self.state = SamplerState(
            running=True,
            total=len(points),
            started_at=int(time.time() * 1000),
        )
        self._abort = False

        for lat, lng in points:
            if self._abort:
                break
            cached = self.cache.get(lat, lng)
            if cached and cached["walk"] is not None:
                self.state.cache_hits += 1
            else:
                try:
                    s = await fetch_score(lat, lng, self.api_key)
                    self.cache.put(lat, lng, s["walk"], s["transit"], s["bike"])
                    self.state.api_calls += 1
                    if self.delay_s > 0:
                        await asyncio.sleep(self.delay_s)
                except Exception as exc:
                    self.state.errors += 1
                    self.state.last_error = str(exc)
                    if "quota" in str(exc).lower() or "invalid api key" in str(exc).lower():
                        self._abort = True
                        break

            self.state.processed += 1
            if on_progress and self.state.processed % 25 == 0:
                on_progress(self.status())

        export_json(self.cache)
        self.state.running = False
        self.state.finished_at = int(time.time() * 1000)
        return self.status()
