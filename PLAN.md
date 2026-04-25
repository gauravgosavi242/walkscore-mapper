# walkscore-mapper — Implementation Plan

## Goal
Visualize walkability, transit access, and bikeability across the SF Bay Area as toggleable heatmaps. Local-first, no per-call API limits.

## Architecture

```
┌────────────────────┐         ┌──────────────────────┐         ┌──────────────────┐
│  Browser (index)   │ ◄─────► │  FastAPI server.py   │         │  Overpass API    │
│  Google Maps JS    │  /api   │  Sampler + scoring   │ ◄─────► │  (OSM data)      │
│  HeatmapLayer x3   │         │  SQLite cache        │ (1x)    └──────────────────┘
└────────────────────┘         │  Amenity index       │
                               └──────────────────────┘
```

## Data flow

1. Operator runs `python scripts/sample.py` (or hits `POST /api/sample`).
2. Sampler calls Overpass API **twice**:
   - All amenities in bbox (one query, ~40k results for Bay Area)
   - All public transit stops in bbox (one query, ~37k results)
3. Sampler builds two scipy KD-trees for fast spatial lookups.
4. For each grid point: query trees within 1 mi (walk) / 0.5 mi (transit), score 0–100.
5. Persist to SQLite + emit `data/scores.json`.
6. Frontend hits `/api/scores` → renders 3 toggleable heatmap layers.

## Scoring algorithm — walk score

For each grid point:

1. Find amenities within 1 mile via KD-tree.
2. Group by category (9 categories from OSM `amenity=`, `shop=`, `leisure=`, `tourism=` tags).
3. For each category, take top-N nearest, apply distance decay weight (0.25 mi=1.0, 1 mi=0.0).
4. Sum saturation × max_points across categories; cap at 100.

Categories + max_points sum to 100:

| Category      | max count | max points |
|---------------|-----------|------------|
| Grocery       | 1         | 18         |
| Restaurant    | 15        | 18         |
| Shopping      | 8         | 13         |
| Coffee        | 4         | 8          |
| Bank          | 2         | 6          |
| Park          | 3         | 9          |
| School        | 3         | 9          |
| Books         | 1         | 5          |
| Entertainment | 5         | 14         |
| **Total**     |           | **100**    |

Reference: Walk Score's published methodology — https://www.walkscore.com/methodology.shtml

## Transit score

Count public transport stops (bus, BART, Caltrain, Muni, tram, train station) within 0.5 mi. Apply sqrt scaling so density saturates gradually:

```
score = sqrt(stop_count) * 13
```

Capped at 100. OSM Bay Area transit data is dense — full credit by ~60 stops.

## Bike score

Best-effort proxy: total amenity density within 1 mi. Higher density correlates with cycling-friendly urban fabric.

## Cache schema (SQLite)

```sql
CREATE TABLE scores (
  lat_key TEXT NOT NULL,
  lng_key TEXT NOT NULL,
  lat REAL, lng REAL,
  walk INTEGER, transit INTEGER, bike INTEGER,
  fetched_at INTEGER,
  PRIMARY KEY (lat_key, lng_key)
);
```

Plus persisted OSM data:
- `data/amenities.json` — full amenity list (~3 MB for Bay Area)
- `data/transit_stops.json` — full stop list (~1 MB)

## Why this beats Walk Score API

| Aspect | Walk Score API | OSM-based (this project) |
|---|---|---|
| API key | Required | Not needed |
| Quota | 5k calls/day | None (one Overpass query per refresh) |
| 22k-point Bay Area sample | 5 days | ~90 seconds |
| Re-score (algorithm tweak) | Re-runs all API calls | Instant — local data |
| Score methodology | Black-box | Transparent, tunable |

## Endpoints

| Method | Path                     | Description                                  |
|--------|--------------------------|----------------------------------------------|
| GET    | `/`                      | Static `index.html`                          |
| GET    | `/docs`                  | Swagger UI                                   |
| GET    | `/api/config`            | `{googleMapsApiKey, bbox, defaultCenter}`    |
| GET    | `/api/scores`            | Score array                                  |
| POST   | `/api/sample`            | Trigger sampler (background task)            |
| GET    | `/api/sample/status`     | Progress (phase + counts)                    |
| POST   | `/api/sample/stop`       | Stop in-flight sampler                       |

## Files

- `server.py` — FastAPI app, routes, static serve.
- `lib/cache.py` — SQLite wrapper (stdlib sqlite3).
- `lib/osm_walkability.py` — Overpass client, KD-tree, scoring algorithm.
- `lib/sampler.py` — grid generator + job runner with phases.
- `scripts/sample.py` — CLI entry point.
- `public/index.html` — UI shell with glassmorphism panel.
- `public/map.js` — heatmap rendering, zoom-reactive radius/opacity.
- `public/styles.css` — Inter font, modern layout.
- `.env.example` — single key needed (Google Maps).
- `requirements.txt` — fastapi, uvicorn, httpx, scipy, python-dotenv.

## Portability

Python 3.10+. Single venv. No native dependencies (scipy ships wheels).
`.env` for keys/config. Tar excludes `.venv`, `data/`, `.env`.
