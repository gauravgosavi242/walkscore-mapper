const WS_URL = 'https://api.walkscore.com/score';

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

/**
 * Fetch Walk/Transit/Bike scores for a single coordinate.
 * Retries on 429 and transient 5xx with exponential backoff.
 */
async function fetchScore(lat, lng, apiKey, opts = {}) {
  const { maxRetries = 5, baseDelayMs = 500, timeoutMs = 10000 } = opts;
  const url = new URL(WS_URL);
  url.searchParams.set('format', 'json');
  url.searchParams.set('lat', lat.toFixed(6));
  url.searchParams.set('lon', lng.toFixed(6));
  url.searchParams.set('transit', '1');
  url.searchParams.set('bike', '1');
  url.searchParams.set('wsapikey', apiKey);

  let attempt = 0;
  while (true) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const res = await fetch(url, { signal: ctrl.signal });
      clearTimeout(timer);
      if (res.status === 429 || res.status >= 500) {
        if (attempt >= maxRetries) {
          throw new Error(`Walk Score API ${res.status} after ${attempt} retries`);
        }
        const wait = baseDelayMs * Math.pow(2, attempt);
        await sleep(wait);
        attempt += 1;
        continue;
      }
      if (!res.ok) {
        throw new Error(`Walk Score API ${res.status}: ${await res.text()}`);
      }
      const body = await res.json();
      // status: 1=ok, 2=score in progress (retry later), 30=no result, 40=invalid key, 41=daily quota, 42=ip blocked
      if (body.status === 2 && attempt < maxRetries) {
        await sleep(baseDelayMs * Math.pow(2, attempt));
        attempt += 1;
        continue;
      }
      if (body.status === 41) throw new Error('Walk Score daily quota exhausted');
      if (body.status === 40) throw new Error('Walk Score invalid API key');
      return {
        walk: typeof body.walkscore === 'number' ? body.walkscore : null,
        transit: body.transit && typeof body.transit.score === 'number' ? body.transit.score : null,
        bike: body.bike && typeof body.bike.score === 'number' ? body.bike.score : null,
        rawStatus: body.status,
      };
    } catch (err) {
      clearTimeout(timer);
      if (attempt >= maxRetries) throw err;
      await sleep(baseDelayMs * Math.pow(2, attempt));
      attempt += 1;
    }
  }
}

module.exports = { fetchScore, sleep };
