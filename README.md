# walkscore-mapper

Interactive heatmaps of **Walkability**, **Transit**, and **Bike** scores across the SF Bay Area (South Bay, East Bay, Silicon Valley). Python/FastAPI backend, Google Maps Visualization frontend, SQLite cache, OpenStreetMap-based scoring (no Walk Score API key needed).

## Features

- **No API key for scoring** — uses OpenStreetMap data via Overpass API (free, unlimited).
- Faithful replica of Walk Score's published methodology (9 amenity categories, distance decay).
- Three toggleable Google Maps `HeatmapLayer`s (walk / transit / bike).
- Custom 0–100 gradient: light red (0–39) → orange (40–79) → deep green (80–100).
- Radius and opacity scale dynamically with zoom (max zoom 18).
- FastAPI backend with auto-generated `/docs` (Swagger UI).
- SQLite cache + persisted OSM dataset. Re-scoring is instant.
- Configurable port via `.env` (default `8080`).
- **Full Bay Area at 1km resolution scored in ~30 seconds** (vs 5 days for Walk Score API).

## Quick start

```bash
git clone https://github.com/gauravgosavi242/walkscore-mapper
cd walkscore-mapper
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # add GOOGLE_MAPS_API_KEY only
python scripts/sample.py            # ~30s — fetches OSM + scores grid
python server.py                    # http://localhost:8080
```

## Only required key

| Variable              | Where to get one |
|-----------------------|-----------------|
| `GOOGLE_MAPS_API_KEY` | https://console.cloud.google.com — enable **Maps JavaScript API** |

That's it. Walk Score data is computed locally from OSM.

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
| `STEP_METERS`         | `1000`       | Grid resolution (lower = denser)       |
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

| `STEP_METERS` | Approx. points | Time to score (M2 Mac) |
|---------------|----------------|------------------------|
| 2000          | ~5.5k          | ~22s                   |
| 1000          | ~22k           | ~90s                   |
| 500           | ~88k           | ~6 min                 |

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
