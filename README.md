# walkscore-mapper

Interactive heatmaps of **Walkability**, **Transit**, and **Bike** scores across the SF Bay Area. Python/FastAPI backend, Google Maps frontend, OpenStreetMap-based scoring (no Walk Score API key needed). Calibrated to Walk Score ground truth — **walk MAE = 6.1**, **transit MAE = 7.1** on 79 scraped Bay Area anchors.

![Bay Area walkability heatmap](docs/screenshots/01-bay-area-walk.png)

## Features

- **No Walk Score API key required** — scoring computed locally from OpenStreetMap via Overpass.
- Auto-tuned against scraped Walk Score ground truth (`scripts/scrape_anchors.py` + `scripts/autotune.py`).
- Three toggleable Google Maps `HeatmapLayer`s (walk / transit / bike).
- Custom 0–100 gradient: light red (0–39) → orange (40–79) → deep green (80–100).
- Radius and opacity scale dynamically with zoom (max zoom 18).
- FastAPI backend with auto-generated `/docs` (Swagger UI).
- SQLite cache + persisted OSM dataset. Re-scoring is instant.
- Full Bay Area (88k points, 500m grid) scored in **~10 seconds** after data fetch ([measured](#performance) on M2 Pro).
- Smooth continuous heatmap (no grid artifacts) — overlapping radii blend to match Walk Score's Explore look.

## Screenshots

| Walk Score only (default) | All three layers stacked |
|---|---|
| ![](docs/screenshots/01-bay-area-walk.png) | ![](docs/screenshots/03-all-layers.png) |

| Side panel close-up | SF zoomed in (zoom 13) |
|---|---|
| ![](docs/screenshots/05-side-panel.png) | ![](docs/screenshots/04-sf-zoomed.png) |

## Run it locally

### 1. Get a Google Maps API key (~5 min, free)

1. Open https://console.cloud.google.com → sign in
2. **Select a project** dropdown → **NEW PROJECT** → name it anything → **Create**
3. Left menu → **APIs & Services** → **Library** → search **Maps JavaScript API** → click → **ENABLE**
4. **APIs & Services** → **Credentials** → **+ CREATE CREDENTIALS** → **API key** → copy the key (looks like `AIzaSy...`)
5. Click the key to edit it:
   - **Application restrictions** → **HTTP referrers** → add `http://localhost:*/*`
   - **API restrictions** → **Restrict key** → check **Maps JavaScript API**
   - **Save**
6. Billing prompt: required for free tier, but you get $200/month credit (~28k loads). Personal use ≈ $0.

### 2. Clone + install

```bash
git clone https://github.com/gauravgosavi242/walkscore-mapper
cd walkscore-mapper
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure

```bash
cp .env.example .env
# edit .env — paste your GOOGLE_MAPS_API_KEY
```

### 4. Fetch OSM data + score the grid (~3 minutes, one-time)

```bash
python scripts/sample.py
```

Phases printed live:
- `fetching_amenities` — ~90s, one Overpass query for all Bay Area amenities
- `fetching_transit` — ~15s, public transit stops
- `fetching_intersections` — ~150s, walkable street nodes (tiled)
- `scoring` — ~3s for 22k grid points (KD-tree spatial lookup)

Output cached in `data/cache.db` + `data/*.json`. Re-runs skip the fetch unless `--force`.

### 5. Start the server

```bash
python server.py
```

Open http://localhost:8080 — heatmap loads automatically from cache.

| Variable              | Default      | Required? |
|-----------------------|--------------|-----------|
| `GOOGLE_MAPS_API_KEY` | —            | **yes**   |
| `PORT`                | `8080`       | no        |

## How scoring works

For each grid point:

1. **Walk score**: count amenities within 1 mile across 9 categories (groceries, restaurants, shopping, coffee, banks, parks, schools, books, entertainment), apply distance-decay weighting (full credit < 0.25 mi, linear decay to 0 at 1 mi), sum to 0–100.
2. **Transit score**: count public transit stops within 0.5 mi (bus, BART, Caltrain, Muni, light rail), sqrt-scaled.
3. **Bike score**: best-effort proxy from amenity density.

Reference: https://www.walkscore.com/methodology.shtml

## Configuration (`.env`)

| Variable              | Default      | Purpose                                |
|-----------------------|--------------|----------------------------------------|
| `PORT`                | `8080`       | Uvicorn listen port                    |
| `HOST`                | `0.0.0.0`    | Uvicorn bind address                   |
| `GOOGLE_MAPS_API_KEY` | —            | Google Maps JS key (visualization lib) |
| `BBOX_LAT_MIN`        | `37.0`       | Bounding box south edge                |
| `BBOX_LAT_MAX`        | `38.5`       | Bounding box north edge                |
| `BBOX_LNG_MIN`        | `-123.0`     | Bounding box west edge                 |
| `BBOX_LNG_MAX`        | `-121.5`     | Bounding box east edge                 |
| `STEP_METERS`         | `500`        | Grid resolution in meters (lower = smoother heatmap) |
| `DEFAULT_LAT`         | `37.65`      | Initial map center latitude            |
| `DEFAULT_LNG`         | `-122.1`     | Initial map center longitude           |
| `DEFAULT_ZOOM`        | `10`         | Initial zoom level                     |

### Changing the port

```bash
PORT=3000 python server.py          # one-shot
echo 'PORT=3000' >> .env            # persistent
```

## Scripts

| Command                                | Description                          |
|----------------------------------------|--------------------------------------|
| `python server.py`                     | Run FastAPI server (uvicorn)         |
| `python scripts/sample.py`             | Fetch OSM data + score grid          |
| `python scripts/sample.py --status`    | Print cached point count and exit    |
| `python scripts/sample.py --step 2000` | Override grid resolution             |
| `python scripts/sample.py --force`     | Force re-fetch OSM data              |

## API

| Method | Path                  | Description                                         |
|--------|-----------------------|-----------------------------------------------------|
| GET    | `/`                   | Static frontend                                     |
| GET    | `/docs`               | Swagger UI (FastAPI auto-generated)                 |
| GET    | `/api/config`         | `{googleMapsApiKey, bbox, defaultCenter, ...}`      |
| GET    | `/api/scores`         | Cached `{count, points: [{lat,lng,walk,transit,bike}]}` |
| POST   | `/api/sample?force=true` | Trigger grid sampler (async background task)     |
| GET    | `/api/sample/status`  | Sampler progress (phases: fetching_amenities, fetching_transit, scoring) |
| POST   | `/api/sample/stop`    | Stop in-flight sampler                              |
| GET    | `/api/health`         | Liveness                                            |

## Layout

```
walkscore-mapper/
├── server.py                  # FastAPI app, routes, static serve
├── scripts/sample.py          # CLI grid sampler
├── lib/
│   ├── cache.py               # SQLite (stdlib sqlite3) cache
│   ├── osm_walkability.py     # Overpass client, scoring algorithm, KD-tree
│   └── sampler.py             # Grid generator + async job runner
├── public/
│   ├── index.html             # UI shell + glassmorphism side panel
│   ├── styles.css             # Modern layout, Inter font
│   └── map.js                 # Google Maps init, heatmap layers
├── data/                      # Generated — SQLite, amenities cache (gitignored)
├── requirements.txt
├── .env.example
├── PLAN.md
└── README.md
```

## Grid sizing reference

| `STEP_METERS` | Approx. points | Score time | Visual quality                |
|---------------|----------------|------------|-------------------------------|
| 2000          | ~5.5k          | ~3s        | coarse, visible blocks        |
| 1000          | ~22k           | ~3s        | grid pattern at high zoom     |
| **500** (default) | **~88k**   | **~10s**   | **smooth continuous heatmap** |
| 250           | ~352k          | ~45s       | overkill for 1mi-radius scoring |

## Performance

Scoring phase only (with OSM data already cached). Measured on Apple M2 Pro, 32 GB RAM, Python 3.13:

| Phase                       | Time   | Notes                                            |
|-----------------------------|--------|--------------------------------------------------|
| KD-tree index build         | 0.5s   | 83k amenities + 37k stops + 531k intersections   |
| Score 88k points + persist  | 9.7s   | per-row `INSERT` + `commit` to SQLite            |
| **Total**                   | **~10s** | matches feature-list claim                     |

Overpass fetch (Phase 1, one-time, gated by network): `fetching_amenities` ~90s, `fetching_transit` ~15s, `fetching_intersections` ~150s.

Reproduce: `python scripts/sample.py --force` and read `[phase] scoring` to `[sampler] done` timestamps.

### Step-aware cache

The cache records the `STEP_METERS` value used to populate it. If you change the grid resolution and re-run `python scripts/sample.py`, the sampler **wipes prior scores automatically** to prevent mixed-density rows from coexisting (which would render as overlapping heatmaps with grid artifacts). OSM amenity/transit/intersection caches are unaffected — only the scored grid is rebuilt.

## Packaging for another machine

```bash
tar --exclude='.venv' --exclude='__pycache__' --exclude='.env' \
    -czf walkscore-mapper.tgz walkscore-mapper/
```

On the recipient machine:

```bash
tar -xzf walkscore-mapper.tgz
cd walkscore-mapper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add Google Maps key + pick port
python scripts/sample.py
python server.py
```

Requirements: Python 3.10+.

## Troubleshooting

- **"GOOGLE_MAPS_API_KEY missing"** — edit `.env`, restart server.
- **Empty heatmap** — run `python scripts/sample.py` first.
- **Overpass 429 / timeout** — public Overpass API rate-limited; retry in a few minutes or run a private Overpass instance.
- **`ModuleNotFoundError`** — activate venv first: `source .venv/bin/activate`.

## Data attribution

Walkability scores derived from © OpenStreetMap contributors, available under the [ODbL](https://www.openstreetmap.org/copyright). Transit and amenity coverage depends on local OSM mapping completeness — Bay Area is well-mapped.

## License

MIT.
