require('dotenv').config();
const path = require('path');
const express = require('express');
const { ScoreCache } = require('./lib/cache');
const { Sampler } = require('./lib/sampler');

const PORT = parseInt(process.env.PORT, 10) || 8080;
const HOST = process.env.HOST || '0.0.0.0';

const bbox = {
  latMin: parseFloat(process.env.BBOX_LAT_MIN ?? '37.0'),
  latMax: parseFloat(process.env.BBOX_LAT_MAX ?? '38.5'),
  lngMin: parseFloat(process.env.BBOX_LNG_MIN ?? '-123.0'),
  lngMax: parseFloat(process.env.BBOX_LNG_MAX ?? '-121.5'),
};
const stepMeters = parseInt(process.env.STEP_METERS ?? '1000', 10);
const delayMs = parseInt(process.env.API_DELAY_MS ?? '200', 10);
const defaultLat = parseFloat(process.env.DEFAULT_LAT ?? '37.65');
const defaultLng = parseFloat(process.env.DEFAULT_LNG ?? '-122.1');
const defaultZoom = parseInt(process.env.DEFAULT_ZOOM ?? '10', 10);

const cache = new ScoreCache();
const sampler = new Sampler({
  apiKey: process.env.WALKSCORE_API_KEY,
  bbox,
  stepMeters,
  delayMs,
});

const app = express();
app.use(express.json());
app.use(express.static(path.join(__dirname, 'public')));

app.get('/api/config', (req, res) => {
  res.json({
    googleMapsApiKey: process.env.GOOGLE_MAPS_API_KEY || '',
    bbox,
    stepMeters,
    defaultCenter: { lat: defaultLat, lng: defaultLng },
    defaultZoom,
  });
});

app.get('/api/scores', (req, res) => {
  const rows = cache.all();
  res.json({ count: rows.length, points: rows });
});

app.post('/api/sample', async (req, res) => {
  if (sampler.state.running) {
    return res.status(409).json({ error: 'sampler already running', status: sampler.status() });
  }
  if (!process.env.WALKSCORE_API_KEY) {
    return res.status(400).json({ error: 'WALKSCORE_API_KEY not configured' });
  }
  sampler.run().catch((err) => {
    console.error('[sampler]', err.message);
  });
  res.json({ started: true, status: sampler.status() });
});

app.get('/api/sample/status', (req, res) => {
  res.json(sampler.status());
});

app.post('/api/sample/stop', (req, res) => {
  sampler.stop();
  res.json({ stopped: true, status: sampler.status() });
});

app.get('/api/health', (req, res) => {
  res.json({ ok: true, port: PORT, cached: cache.count() });
});

app.listen(PORT, HOST, () => {
  console.log(`walkscore-mapper listening on http://${HOST}:${PORT}`);
  console.log(`bbox=${JSON.stringify(bbox)} step=${stepMeters}m cached=${cache.count()}`);
  if (!process.env.WALKSCORE_API_KEY) console.warn('WARN: WALKSCORE_API_KEY not set — sampler disabled');
  if (!process.env.GOOGLE_MAPS_API_KEY) console.warn('WARN: GOOGLE_MAPS_API_KEY not set — frontend will fail to load Maps');
});
