# walkscore-mapper

Interactive heatmaps of **Walk Score**, **Transit Score**, and **Bike Score** across the SF Bay Area (South Bay, East Bay, Silicon Valley). Python/FastAPI backend, Google Maps Visualization frontend, SQLite cache, async grid sampler.

## Features

- Three toggleable Google Maps `HeatmapLayer`s (walk / transit / bike).
- Custom 0–100 gradient: light red (0–39) → orange (40–79) → deep green (80–100).
- Radius and opacity scale dynamically with zoom (max zoom 18).
- FastAPI backend with auto-generated `/docs` (Swagger UI).
- Async httpx Walk Score client with retry + 429 backoff.
- SQLite cache prevents redundant Walk Score API calls. Resumable across restarts.
- FastAPI proxy keeps the Walk Score API key server-side.
- Configurable port via `.env` (default `8080`).

## Quick start

```bash
git clone https://github.com/gauravgosavi242/walkscore-mapper
cd walkscore-mapper
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # edit .env — add both API keys
python server.py                # http://localhost:8080
```

Open `http://localhost:8080`. Cache is empty on first run — click **Run Sample** in the side panel (or run `python scripts/sample.py`) to populate it.

## Required keys

| Variable              | Where to get one |
|-----------------------|-----------------|
| `WALKSCORE_API_KEY`   | https://www.walkscore.com/professional/api-sign-up.php |
| `GOOGLE_MAPS_API_KEY` | https://console.cloud.google.com — enable **Maps JavaScript API** |

## Configuration (`.env`)

| Variable              | Default      | Purpose                                |
|-----------------------|--------------|----------------------------------------|
| `PORT`                | `8080`       | Uvicorn listen port                    |
| `HOST`                | `0.0.0.0`    | Uvicorn bind address                   |
| `WALKSCORE_API_KEY`   | —            | Walk Score API key                     |
| `GOOGLE_MAPS_API_KEY` | —            | Google Maps JS key (visualization lib) |
| `BBOX_LAT_MIN`        | `37.0`       | Bounding box south edge                |
| `BBOX_LAT_MAX`        | `38.5`       | Bounding box north edge                |
| `BBOX_LNG_MIN`        | `-123.0`     | Bounding box west edge                 |
| `BBOX_LNG_MAX`        | `-121.5`     | Bounding box east edge                 |
| `STEP_METERS`         | `1000`       | Grid resolution (lower = denser)       |
| `API_DELAY_MS`        | `200`        | Pacing between Walk Score calls (ms)   |
| `DEFAULT_LAT`         | `37.65`      | Initial map center latitude            |
| `DEFAULT_LNG`         | `-122.1`     | Initial map center longitude           |
| `DEFAULT_ZOOM`        | `10`         | Initial zoom level                     |

### Changing the port

```bash
PORT=3000 python server.py          # one-shot
echo 'PORT=3000' >> .env            # persistent
```

## Scripts

| Command                            | Description                             |
|------------------------------------|-----------------------------------------|
| `python server.py`                 | Run FastAPI server (uvicorn)            |
| `python scripts/sample.py`         | Run grid sampler from CLI (resumable)   |
| `python scripts/sample.py --status`| Print cached point count and exit       |
| `python scripts/sample.py --step 2000` | Override grid resolution              |

## API

| Method | Path                  | Description                                         |
|--------|-----------------------|-----------------------------------------------------|
| GET    | `/`                   | Static frontend                                     |
| GET    | `/docs`               | Swagger UI (FastAPI auto-generated)                 |
| GET    | `/api/config`         | `{googleMapsApiKey, bbox, defaultCenter, ...}`      |
| GET    | `/api/scores`         | Cached `{count, points: [{lat,lng,walk,transit,bike}]}` |
| POST   | `/api/sample`         | Trigger grid sampler (async background task)        |
| GET    | `/api/sample/status`  | Sampler progress                                    |
| POST   | `/api/sample/stop`    | Stop in-flight sampler                              |
| GET    | `/api/health`         | Liveness                                            |

## Layout

```
walkscore-mapper/
├── server.py                  # FastAPI app, routes, static serve
├── scripts/sample.py          # CLI grid sampler
├── lib/
│   ├── cache.py               # SQLite (stdlib sqlite3) cache
│   ├── walkscore.py           # Async httpx Walk Score client w/ retry
│   └── sampler.py             # Grid generator + async job runner
├── public/
│   ├── index.html             # UI shell + glassmorphism side panel
│   ├── styles.css             # Modern layout, Inter font
│   └── map.js                 # Google Maps init, heatmap layers, zoom scaling
├── data/                      # Generated — SQLite cache + scores.json (gitignored)
├── requirements.txt
├── .env.example
├── PLAN.md
└── README.md
```

## Packaging for another machine

```bash
# minimal export (no venv, no cache, no secrets)
tar --exclude='.venv' --exclude='data' --exclude='__pycache__' --exclude='.env' \
    -czf walkscore-mapper.tgz walkscore-mapper/

# include warmed cache so recipient skips sampler
tar --exclude='.venv' --exclude='__pycache__' --exclude='.env' \
    -czf walkscore-mapper-with-cache.tgz walkscore-mapper/
```

On the recipient machine:

```bash
tar -xzf walkscore-mapper.tgz
cd walkscore-mapper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add keys + pick port
python server.py
```

Requirements: Python 3.10+.

## Grid sizing reference

| `STEP_METERS` | Approx. points | Free-tier days needed |
|---------------|----------------|-----------------------|
| 2000          | ~5.5k          | ~1                    |
| 1000          | ~22k           | ~5                    |
| 500           | ~88k           | ~18                   |

Cache is resumable — re-run `python scripts/sample.py` the next day to continue.

## Troubleshooting

- **"GOOGLE_MAPS_API_KEY missing"** — edit `.env`, restart server.
- **All scores null** — invalid Walk Score key or quota hit. Check server logs.
- **`ModuleNotFoundError`** — activate venv first: `source .venv/bin/activate`.
- **Port in use** — `PORT=3001 python server.py`.

## License

MIT.
