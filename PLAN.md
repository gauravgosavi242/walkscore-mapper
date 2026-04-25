# Walk Score Bay Area Heatmap — Implementation Plan

## Goal
Visualize Walk Score, Transit Score, and Bike Score across the SF Bay Area (South Bay, East Bay, Silicon Valley) as toggleable Google Maps heatmaps. Local-first, portable Node.js + Express app.

## Architecture

```
┌────────────────────┐         ┌──────────────────────┐         ┌──────────────────┐
│  Browser (index)   │ ◄─────► │  Express server.js   │ ◄─────► │  Walk Score API  │
│  Google Maps JS    │  /api   │  proxy + cache       │         └──────────────────┘
│  HeatmapLayer x3   │         │  grid sampler        │
└────────────────────┘         │  SQLite cache        │
                               └──────────────────────┘
```

- **Backend**: Node.js + Express. Serves static frontend, proxies Walk Score API, runs grid sampler.
- **Cache**: SQLite (`better-sqlite3`) keyed on rounded `(lat,lng)` to dedupe API calls.
- **Config**: `.env` — `PORT`, `WALKSCORE_API_KEY`, `GOOGLE_MAPS_API_KEY`, grid params.
- **Frontend**: Static HTML + JS, Google Maps JS API w/ Visualization library.

## Data Flow

1. Operator runs `npm run sample` → backend iterates grid over bounding box, calls Walk Score API per cell, stores in SQLite + emits `data/scores.json`.
2. User loads `/` → Express serves `index.html`, injects `GOOGLE_MAPS_API_KEY` via `/api/config`.
3. Frontend fetches `/api/scores` → array of `{lat, lng, walk, transit, bike}`.
4. Frontend builds 3 `HeatmapLayer` instances; toggles via checkboxes; rebinds radius/opacity on `zoom_changed`.

## Grid Calculation

- Bounding box: `LAT_MIN=37.0, LAT_MAX=38.5, LNG_MIN=-123.0, LNG_MAX=-121.5`.
- Resolution: `STEP_METERS=1000` (default; configurable via env). 1000m ≈ ~0.009° lat, ~0.0114° lng at 37.7°N.
- Lat step: `meters / 111320`. Lng step: `meters / (111320 * cos(lat))` (recomputed per row).
- Total points at 1km: ~166 lat × ~133 lng ≈ ~22k. At 500m: ~88k. Default 1km balances coverage vs API quota.

## Walk Score API

- Endpoint: `https://api.walkscore.com/score`
- Params: `format=json`, `lat`, `lon`, `wsapikey`, `transit=1`, `bike=1`
- Response: `{walkscore, description, transit:{score}, bike:{score}, ...}`
- Rate limit handling: pluggable delay (`API_DELAY_MS`, default 200ms), retry-on-429 w/ exponential backoff, max retries 5.
- Free tier: 5000 calls/day. Sampler resumable — cache hits skip the wire.

## Cache Schema (SQLite)

```sql
CREATE TABLE scores (
  lat_key TEXT NOT NULL,    -- lat rounded to 4 decimals
  lng_key TEXT NOT NULL,    -- lng rounded to 4 decimals
  lat REAL, lng REAL,
  walk INTEGER, transit INTEGER, bike INTEGER,
  fetched_at INTEGER,
  PRIMARY KEY (lat_key, lng_key)
);
```

4-decimal precision ≈ 11m — dedupe near-duplicate grid points across runs.

## Frontend Heatmap

- Three `google.maps.visualization.HeatmapLayer` — one per metric.
- Weighted points: `{location: LatLng, weight: score}`.
- Custom gradient (16-stop) interpolating:
  - 0–39 → `#FFCCCB` (light red)
  - 40–79 → `#FFA500` (orange)
  - 80–100 → `#006400` (deep green)
- `dissipating: true`, `maxIntensity: 100`.
- Zoom-reactive: `radius = base * 2^(zoom - 11)`, `opacity = 0.4 + 0.04*(zoom-11)` clamped to [0.4, 0.85]. Recomputed on `zoom_changed`.
- Layer toggle: 3 checkboxes; `setMap(null)` / `setMap(map)`.

## Endpoints

| Method | Path           | Description                                  |
|--------|----------------|----------------------------------------------|
| GET    | `/`            | static `index.html`                          |
| GET    | `/api/config`  | `{googleMapsApiKey, bbox, defaultZoom}`      |
| GET    | `/api/scores`  | cached score array                           |
| POST   | `/api/sample`  | trigger grid sampler (background job)        |
| GET    | `/api/sample/status` | progress: fetched/total/errors          |

## Files

- `server.js` — Express, routes, static serve.
- `lib/cache.js` — SQLite wrapper.
- `lib/walkscore.js` — API client w/ retry.
- `lib/sampler.js` — grid iterator + job runner.
- `scripts/sample.js` — CLI entry: `npm run sample`.
- `public/index.html` — UI shell, map div, toggles, legend.
- `public/map.js` — heatmap logic, zoom handler.
- `public/styles.css` — minimal layout.
- `.env.example` — template.
- `README.md` — setup, run, package instructions.

## Portability

- All deps in `package.json`. `npm install && npm start`.
- No global state outside `data/cache.db` and `data/scores.json` (gitignored).
- Port via `PORT` env var. API keys via `.env`.
- Tar/zip excludes `node_modules` and `data/`.
