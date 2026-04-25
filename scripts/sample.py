#!/usr/bin/env python3
"""CLI grid sampler — run independently of the web server."""
import argparse
import asyncio
import os
import sys
from pathlib import Path

# allow running from project root or scripts/ dir
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from lib.cache import ScoreCache
from lib.sampler import BBox, Sampler


def parse_args():
    p = argparse.ArgumentParser(description="Walk Score grid sampler for SF Bay Area")
    p.add_argument("--status", action="store_true", help="Print cache count and exit")
    p.add_argument("--step", type=int, default=None, help="Override STEP_METERS")
    return p.parse_args()


async def main():
    args = parse_args()

    if args.status:
        c = ScoreCache()
        print(f"cached={c.count()}")
        c.close()
        return

    api_key = os.getenv("WALKSCORE_API_KEY", "")
    if not api_key:
        print("ERROR: WALKSCORE_API_KEY missing — copy .env.example to .env and set your key")
        sys.exit(1)

    bbox = BBox(
        lat_min=float(os.getenv("BBOX_LAT_MIN", "37.0")),
        lat_max=float(os.getenv("BBOX_LAT_MAX", "38.5")),
        lng_min=float(os.getenv("BBOX_LNG_MIN", "-123.0")),
        lng_max=float(os.getenv("BBOX_LNG_MAX", "-121.5")),
    )
    step = args.step or int(os.getenv("STEP_METERS", "1000"))
    delay_ms = int(os.getenv("API_DELAY_MS", "200"))

    sampler = Sampler(api_key=api_key, bbox=bbox, step_meters=step, delay_ms=delay_ms)

    def on_ctrl_c():
        print("\n[sampler] stopping...")
        sampler.stop()

    loop = asyncio.get_event_loop()
    loop.add_signal_handler(__import__("signal").SIGINT, on_ctrl_c)

    print(f"[sampler] bbox={bbox.__dict__} step={step}m delay={delay_ms}ms")

    def progress(s):
        pct = (s["processed"] / s["total"] * 100) if s["total"] else 0
        print(
            f"\r[sampler] {s['processed']}/{s['total']} ({pct:.1f}%) "
            f"cache={s['cacheHits']} api={s['apiCalls']} err={s['errors']}",
            end="",
            flush=True,
        )

    result = await sampler.run(on_progress=progress)
    print(f"\n[sampler] done: {result}")


if __name__ == "__main__":
    asyncio.run(main())
