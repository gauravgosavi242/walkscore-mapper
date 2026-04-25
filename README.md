# walkscore-mapper

Interactive heatmaps of **Walk Score**, **Transit Score**, and **Bike Score** across the SF Bay Area (South Bay, East Bay, Silicon Valley). Node.js + Express backend, Google Maps Visualization frontend, SQLite cache, grid sampler.

## Features

- Three toggleable Google Maps `HeatmapLayer`s (walk / transit / bike).
- Custom 0–100 gradient: light red (0–39) → orange (40–79) → deep green (80–100).
- Radius and opacity scale dynamically with zoom (max zoom 18).
- Server-side grid sampler with configurable bounding box and resolution.
- SQLite cache prevents redundant Walk Score API calls. Resumable.
- Express proxy keeps the Walk Score API key server-side.
- Configurable port via `.env` (default `8080`).

## Quick start

```bash
git clone <this repo>   # or unzip the export
cd walkscore-mapper
cp .env.example .env    # then edit .env with your keys
npm install
npm start               # serves http://localhost:8080
```

Open `http://localhost:<PORT>` in a browser. On first launch the cache is empty — click **Run grid sample** in the side panel (or run `npm run sample` from a terminal) to populate it. The grid run may take a while; the API has a 5000-call/day free-tier quota.

## Required keys

| Variable              | Where to get one                                                              |
|-----------------------|-------------------------------------------------------------------------------|
| `WALKSCORE_API_KEY`   | https://www.walkscore.com/professional/api-sign-up.php                        |
| `GOOGLE_MAPS_API_KEY` | https://console.cloud.google.com — enable **Maps JavaScript API**             |

## Configuration (`.env`)

| Variable              | Default      | Purpose                                  |
|-----------------------|--------------|------------------------------------------|
| `PORT`                | `8080`       | Express listen port                      |
| `HOST`                | `0.0.0.0`    | Express bind address                     |
| `WALKSCORE_API_KEY`   | —            | Walk Score API key                       |
| `GOOGLE_MAPS_API_KEY` | —            | Google Maps JS key (visualization lib)   |
| `BBOX_LAT_MIN`        | `37.0`       | Bounding box south edge                  |
| `BBOX_LAT_MAX`        | `38.5`       | Bounding box north edge                  |
| `BBOX_LNG_MIN`        | `-123.0`     | Bounding box west edge                   |
| `BBOX_LNG_MAX`        | `-121.5`     | Bounding box east edge                   |
| `STEP_METERS`         | `1000`       | Grid resolution (lower = denser)         |
| `API_DELAY_MS`        | `200`        | Pacing between Walk Score calls          |
| `DEFAULT_LAT`         | `37.65`      | Initial map center latitude              |
| `DEFAULT_LNG`         | `-122.1`     | Initial map center longitude             |
| `DEFAULT_ZOOM`        | `10`         | Initial zoom                             |

### Changing the port

```bash
# one-shot
PORT=3000 npm start

# persistent
echo 'PORT=3000' >> .env
npm start
```

## Scripts

| Command                | Description                                       |
|------------------------|---------------------------------------------------|
| `npm start`            | Run Express server                                |
| `npm run dev`          | Run with `--watch` (auto-restart on file changes) |
| `npm run sample`       | Run grid sampler from CLI (resumable)             |
| `npm run sample:status`| Print cached point count and exit                 |

## API

| Method | Path                     | Description                                    |
|--------|--------------------------|------------------------------------------------|
| GET    | `/`                      | Static frontend                                |
| GET    | `/api/config`            | `{googleMapsApiKey, bbox, defaultCenter, ...}` |
| GET    | `/api/scores`            | Cached `{count, points: [{lat,lng,walk,transit,bike}]}` |
| POST   | `/api/sample`            | Trigger grid sampler (background)              |
| GET    | `/api/sample/status`     | Sampler progress                               |
| POST   | `/api/sample/stop`       | Stop in-flight sampler                         |
| GET    | `/api/health`            | Liveness                                       |

## Layout

```
walkscore-mapper/
├── server.js              # Express server, routes, port config
├── scripts/sample.js      # CLI grid sampler
├── lib/
│   ├── cache.js           # SQLite (better-sqlite3) cache
│   ├── walkscore.js       # Walk Score client w/ retry + 429 backoff
│   └── sampler.js         # Grid generator + sampling job
├── public/
│   ├── index.html         # UI shell + side panel
│   ├── styles.css         # Layout
│   └── map.js             # Google Maps init, heatmap layers, zoom scaling
├── data/                  # Generated — SQLite cache + scores.json (gitignored)
├── package.json
├── .env.example
├── PLAN.md
└── README.md
```

## Packaging for another machine

The repo is portable — clone or zip and any Node 18+ host can run it:

```bash
# minimal export — excludes node_modules and the local cache
tar --exclude='node_modules' --exclude='data' --exclude='.env' \
    -czf walkscore-mapper.tgz walkscore-mapper/

# include the warmed cache so the recipient skips the sampler
tar --exclude='node_modules' --exclude='.env' \
    -czf walkscore-mapper-with-cache.tgz walkscore-mapper/
```

On the recipient machine:

```bash
tar -xzf walkscore-mapper.tgz
cd walkscore-mapper
cp .env.example .env   # fill in keys; pick a port
npm install            # rebuilds better-sqlite3 native binding for the local platform
npm start
```

Notes:

- `better-sqlite3` ships native bindings — `npm install` must run on the target machine, never copy `node_modules`.
- The `data/cache.db` SQLite file is portable across platforms; bundle it to skip a fresh sampler run.
- No API keys are baked into the build. Each operator supplies their own `.env`.

## Grid sizing reference

| `STEP_METERS` | Approx. points (default bbox) | Free-tier days needed |
|---------------|-------------------------------|------------------------|
| 2000          | ~5.5k                         | ~1                     |
| 1000          | ~22k                          | ~5                     |
| 500           | ~88k                          | ~18                    |

Walk Score's free tier is 5000 calls/day. The cache makes runs resumable — re-run `npm run sample` the next day to continue.

## Troubleshooting

- **"GOOGLE_MAPS_API_KEY missing"** banner — `.env` not loaded or key blank. Restart server after editing `.env`.
- **All scores `null`** — invalid Walk Score key or quota exceeded. Check server logs.
- **Heatmap looks washed out at high zoom** — expected at zoom 16+; the radius scales but individual points are sparse at 1km grid. Resample at `STEP_METERS=500` for tighter coverage.
- **`better-sqlite3` install fails** — needs a C/C++ toolchain. macOS: `xcode-select --install`. Linux: `apt-get install build-essential python3`.

## License

MIT.
