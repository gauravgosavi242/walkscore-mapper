#!/usr/bin/env python3
"""CLI grid sampler — uses OSM (Overpass API) for amenity data."""
import argparse
import asyncio
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from lib.cache import ScoreCache
from lib.sampler import BBox, Sampler


def parse_args():
    p = argparse.ArgumentParser(description="OSM-based walkability grid sampler")
    p.add_argument("--status", action="store_true", help="Print cache count and exit")
    p.add_argument("--step", type=int, default=None, help="Override STEP_METERS")
    p.add_argument("--force", action="store_true",
                   help="Force re-fetch of OSM data (ignore amenities cache)")
    return p.parse_args()


async def main():
    args = parse_args()

    if args.status:
        c = ScoreCache()
        print(f"cached={c.count()}")
        c.close()
        return

    bbox = BBox(
        lat_min=float(os.getenv("BBOX_LAT_MIN", "37.0")),
        lat_max=float(os.getenv("BBOX_LAT_MAX", "38.5")),
        lng_min=float(os.getenv("BBOX_LNG_MIN", "-123.0")),
        lng_max=float(os.getenv("BBOX_LNG_MAX", "-121.5")),
    )
    step = args.step or int(os.getenv("STEP_METERS", "1000"))

    sampler = Sampler(bbox=bbox, step_meters=step)

    loop = asyncio.get_event_loop()
    loop.add_signal_handler(signal.SIGINT,
                            lambda: (print("\n[sampler] stopping..."), sampler.stop()))

    print(f"[sampler] bbox={bbox.asdict()} step={step}m source=OSM")

    last_phase = ""

    def progress(s):
        nonlocal last_phase
        if s["phase"] != last_phase:
            print(f"\n[phase] {s['phase']}")
            last_phase = s["phase"]
        if s["phase"] == "scoring" and s["total"]:
            pct = s["processed"] / s["total"] * 100
            print(
                f"\r[sampler] {s['processed']}/{s['total']} ({pct:.1f}%) "
                f"errors={s['errors']}",
                end="",
                flush=True,
            )

    result = await sampler.run(on_progress=progress, force_refetch=args.force)
    print(f"\n[sampler] done: {result}")


if __name__ == "__main__":
    asyncio.run(main())
