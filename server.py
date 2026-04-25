import asyncio
import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

load_dotenv()

PORT = int(os.getenv("PORT", "8080"))
HOST = os.getenv("HOST", "0.0.0.0")

from lib.cache import ScoreCache
from lib.sampler import BBox, Sampler

bbox = BBox(
    lat_min=float(os.getenv("BBOX_LAT_MIN", "37.0")),
    lat_max=float(os.getenv("BBOX_LAT_MAX", "38.5")),
    lng_min=float(os.getenv("BBOX_LNG_MIN", "-123.0")),
    lng_max=float(os.getenv("BBOX_LNG_MAX", "-121.5")),
)
step_meters = float(os.getenv("STEP_METERS", "1000"))
default_lat = float(os.getenv("DEFAULT_LAT", "37.65"))
default_lng = float(os.getenv("DEFAULT_LNG", "-122.1"))
default_zoom = int(os.getenv("DEFAULT_ZOOM", "10"))

cache = ScoreCache()
sampler = Sampler(bbox=bbox, step_meters=step_meters)

app = FastAPI(title="walkscore-mapper", docs_url="/docs")


@app.get("/api/config")
def get_config():
    return {
        "googleMapsApiKey": os.getenv("GOOGLE_MAPS_API_KEY", ""),
        "bbox": bbox.asdict(),
        "stepMeters": step_meters,
        "defaultCenter": {"lat": default_lat, "lng": default_lng},
        "defaultZoom": default_zoom,
        "dataSource": "OpenStreetMap (Overpass API)",
    }


@app.get("/api/scores")
def get_scores():
    points = cache.all()
    return {"count": len(points), "points": points}


@app.post("/api/sample")
async def start_sample(force: bool = False):
    if sampler.state.running:
        raise HTTPException(status_code=409, detail="sampler already running")
    asyncio.create_task(sampler.run(force_refetch=force))
    return {"started": True, "status": sampler.status()}


@app.get("/api/sample/status")
def sample_status():
    return sampler.status()


@app.post("/api/sample/stop")
def stop_sample():
    sampler.stop()
    return {"stopped": True, "status": sampler.status()}


@app.get("/api/health")
def health():
    return {"ok": True, "port": PORT, "cached": cache.count()}


PUBLIC_DIR = Path(__file__).parent / "public"
app.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="static")


if __name__ == "__main__":
    if not os.getenv("GOOGLE_MAPS_API_KEY"):
        print("WARN: GOOGLE_MAPS_API_KEY not set — frontend will fail to load Maps")
    print(f"walkscore-mapper listening on http://{HOST}:{PORT}")
    print(f"bbox={bbox.asdict()} step={step_meters}m cached={cache.count()}")
    print("data source: OpenStreetMap (Overpass API) — no key required")
    uvicorn.run("server:app", host=HOST, port=PORT, reload=False)
