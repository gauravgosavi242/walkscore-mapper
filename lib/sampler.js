const fs = require('fs');
const path = require('path');
const { ScoreCache, DATA_DIR } = require('./cache');
const { fetchScore, sleep } = require('./walkscore');

const M_PER_DEG_LAT = 111320;

function buildGrid(bbox, stepMeters) {
  const { latMin, latMax, lngMin, lngMax } = bbox;
  const latStep = stepMeters / M_PER_DEG_LAT;
  const points = [];
  for (let lat = latMin; lat <= latMax + 1e-9; lat += latStep) {
    const lngStep = stepMeters / (M_PER_DEG_LAT * Math.cos((lat * Math.PI) / 180));
    for (let lng = lngMin; lng <= lngMax + 1e-9; lng += lngStep) {
      points.push({ lat, lng });
    }
  }
  return points;
}

function exportJson(cache) {
  const out = path.join(DATA_DIR, 'scores.json');
  const rows = cache.all();
  fs.writeFileSync(out, JSON.stringify(rows));
  return { path: out, count: rows.length };
}

class Sampler {
  constructor({ apiKey, bbox, stepMeters, delayMs }) {
    this.apiKey = apiKey;
    this.bbox = bbox;
    this.stepMeters = stepMeters;
    this.delayMs = delayMs;
    this.cache = new ScoreCache();
    this.state = {
      running: false,
      total: 0,
      processed: 0,
      cacheHits: 0,
      apiCalls: 0,
      errors: 0,
      lastError: null,
      startedAt: null,
      finishedAt: null,
    };
    this.abort = false;
  }

  status() {
    return { ...this.state, cached: this.cache.count() };
  }

  async run({ onProgress } = {}) {
    if (this.state.running) throw new Error('Sampler already running');
    if (!this.apiKey) throw new Error('WALKSCORE_API_KEY missing');
    const points = buildGrid(this.bbox, this.stepMeters);
    Object.assign(this.state, {
      running: true,
      total: points.length,
      processed: 0,
      cacheHits: 0,
      apiCalls: 0,
      errors: 0,
      lastError: null,
      startedAt: Date.now(),
      finishedAt: null,
    });
    this.abort = false;

    for (const { lat, lng } of points) {
      if (this.abort) break;
      const cached = this.cache.get(lat, lng);
      if (cached && cached.walk !== null) {
        this.state.cacheHits += 1;
      } else {
        try {
          const s = await fetchScore(lat, lng, this.apiKey);
          this.cache.put(lat, lng, s.walk, s.transit, s.bike);
          this.state.apiCalls += 1;
          if (this.delayMs > 0) await sleep(this.delayMs);
        } catch (err) {
          this.state.errors += 1;
          this.state.lastError = err.message;
          if (/quota|invalid API key/i.test(err.message)) {
            this.abort = true;
            break;
          }
        }
      }
      this.state.processed += 1;
      if (onProgress && this.state.processed % 25 === 0) onProgress(this.status());
    }

    exportJson(this.cache);
    this.state.running = false;
    this.state.finishedAt = Date.now();
    return this.status();
  }

  stop() {
    this.abort = true;
  }
}

module.exports = { Sampler, buildGrid, exportJson };
