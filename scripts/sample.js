#!/usr/bin/env node
require('dotenv').config();
const { Sampler } = require('../lib/sampler');
const { ScoreCache } = require('../lib/cache');

const bbox = {
  latMin: parseFloat(process.env.BBOX_LAT_MIN ?? '37.0'),
  latMax: parseFloat(process.env.BBOX_LAT_MAX ?? '38.5'),
  lngMin: parseFloat(process.env.BBOX_LNG_MIN ?? '-123.0'),
  lngMax: parseFloat(process.env.BBOX_LNG_MAX ?? '-121.5'),
};
const stepMeters = parseInt(process.env.STEP_METERS ?? '1000', 10);
const delayMs = parseInt(process.env.API_DELAY_MS ?? '200', 10);

if (process.argv.includes('--status')) {
  const cache = new ScoreCache();
  console.log(JSON.stringify({ cached: cache.count() }, null, 2));
  process.exit(0);
}

if (!process.env.WALKSCORE_API_KEY) {
  console.error('WALKSCORE_API_KEY missing — copy .env.example to .env and set your key');
  process.exit(1);
}

const sampler = new Sampler({
  apiKey: process.env.WALKSCORE_API_KEY,
  bbox,
  stepMeters,
  delayMs,
});

process.on('SIGINT', () => {
  console.log('\n[sampler] caught SIGINT, stopping...');
  sampler.stop();
});

(async () => {
  console.log(`[sampler] bbox=${JSON.stringify(bbox)} step=${stepMeters}m delay=${delayMs}ms`);
  const final = await sampler.run({
    onProgress: (s) => {
      const pct = ((s.processed / s.total) * 100).toFixed(1);
      process.stdout.write(
        `\r[sampler] ${s.processed}/${s.total} (${pct}%) cache=${s.cacheHits} api=${s.apiCalls} err=${s.errors}`
      );
    },
  });
  console.log(`\n[sampler] done: ${JSON.stringify(final, null, 2)}`);
})().catch((err) => {
  console.error('[sampler] fatal:', err.message);
  process.exit(1);
});
