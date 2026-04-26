/* global google */

const METRICS = ['walk', 'transit', 'bike'];

const GRADIENT = [
  'rgba(255,204,203,0)',
  'rgba(255,204,203,0.85)',
  '#FFCCCB',
  '#FFCCCB',
  '#FFCCCB',
  '#FFB1AE',
  '#FFA500',
  '#FFA500',
  '#FFA500',
  '#FFA500',
  '#7FB400',
  '#3F9A00',
  '#1E8200',
  '#0F7400',
  '#076800',
  '#006400',
];

const MAP_STYLE = [
  { elementType: 'geometry', stylers: [{ color: '#f5f5f5' }] },
  { elementType: 'labels.icon', stylers: [{ visibility: 'off' }] },
  { elementType: 'labels.text.fill', stylers: [{ color: '#616161' }] },
  { elementType: 'labels.text.stroke', stylers: [{ color: '#f5f5f5' }] },
  { featureType: 'administrative.land_parcel', elementType: 'labels.text.fill', stylers: [{ color: '#bdbdbd' }] },
  { featureType: 'poi', elementType: 'geometry', stylers: [{ color: '#eeeeee' }] },
  { featureType: 'poi', elementType: 'labels.text.fill', stylers: [{ color: '#757575' }] },
  { featureType: 'poi.park', elementType: 'geometry', stylers: [{ color: '#e5f5e0' }] },
  { featureType: 'poi.park', elementType: 'labels.text.fill', stylers: [{ color: '#558b2f' }] },
  { featureType: 'road', elementType: 'geometry', stylers: [{ color: '#ffffff' }] },
  { featureType: 'road.arterial', elementType: 'labels.text.fill', stylers: [{ color: '#757575' }] },
  { featureType: 'road.highway', elementType: 'geometry', stylers: [{ color: '#dadada' }] },
  { featureType: 'road.highway', elementType: 'labels.text.fill', stylers: [{ color: '#616161' }] },
  { featureType: 'road.local', elementType: 'labels.text.fill', stylers: [{ color: '#9e9e9e' }] },
  { featureType: 'transit.line', elementType: 'geometry', stylers: [{ color: '#e5e5e5' }] },
  { featureType: 'transit.station', elementType: 'geometry', stylers: [{ color: '#eeeeee' }] },
  { featureType: 'water', elementType: 'geometry', stylers: [{ color: '#c9d6e8' }] },
  { featureType: 'water', elementType: 'labels.text.fill', stylers: [{ color: '#5d7a99' }] },
];

const state = {
  map: null,
  layers: {},
  visible: { walk: true, transit: false, bike: false },
  points: [],
};

const $ = (id) => document.getElementById(id);

function setStatus(text, tone = 'info') {
  const el = $('status');
  el.textContent = text;
  if (tone === 'error') {
    el.style.background = 'rgba(239, 68, 68, 0.1)';
    el.style.borderColor = 'rgba(239, 68, 68, 0.25)';
  } else if (tone === 'success') {
    el.style.background = 'rgba(34, 197, 94, 0.1)';
    el.style.borderColor = 'rgba(34, 197, 94, 0.25)';
  } else {
    el.style.background = '';
    el.style.borderColor = '';
  }
}

function radiusForZoom(zoom) {
  // Tuned for 500m grid: scales exponentially with zoom but is clamped to
  // [14, 150] px. Below z11 the floor (14) keeps low-zoom blobs visible;
  // above ~z14 the ceiling (150) dominates so radius does not blow up at z18.
  const base = 22;
  return Math.max(14, Math.min(150, Math.round(base * Math.pow(2, zoom - 11))));
}

function opacityForZoom(zoom) {
  // Intentional: opacity DECREASES past z12. At low zoom blobs barely overlap
  // so we want them solid; at high zoom many blobs stack per pixel and full
  // opacity would over-saturate (especially with all 3 layers on). Floor 0.30
  // keeps them visible at z18.
  const o = 0.55 - 0.025 * Math.max(0, zoom - 12);
  return Math.max(0.30, Math.min(0.65, o));
}

function buildWeightedPoints(metric) {
  const arr = [];
  for (const p of state.points) {
    const v = p[metric];
    if (typeof v === 'number' && v >= 0) {
      arr.push({ location: new google.maps.LatLng(p.lat, p.lng), weight: v });
    }
  }
  return arr;
}

function rebuildLayers() {
  for (const m of METRICS) {
    if (state.layers[m]) state.layers[m].setMap(null);
    const layer = new google.maps.visualization.HeatmapLayer({
      data: buildWeightedPoints(m),
      dissipating: true,
      maxIntensity: 100,
      gradient: GRADIENT,
      radius: radiusForZoom(state.map.getZoom()),
      opacity: opacityForZoom(state.map.getZoom()),
    });
    state.layers[m] = layer;
    if (state.visible[m]) layer.setMap(state.map);
  }
}

function applyZoomScaling() {
  const z = state.map.getZoom();
  const r = radiusForZoom(z);
  const o = opacityForZoom(z);
  for (const m of METRICS) {
    const l = state.layers[m];
    if (!l) continue;
    l.set('radius', r);
    l.set('opacity', o);
  }
}

function bindToggles() {
  const map = { walk: 'toggleWalk', transit: 'toggleTransit', bike: 'toggleBike' };
  for (const [metric, id] of Object.entries(map)) {
    const el = $(id);
    el.checked = state.visible[metric];
    el.addEventListener('change', () => {
      state.visible[metric] = el.checked;
      const layer = state.layers[metric];
      if (!layer) return;
      layer.setMap(el.checked ? state.map : null);
    });
  }
}

function fmt(n) {
  if (n == null) return '—';
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k';
  return String(n);
}

function updateSamplerUI(s) {
  $('metaCached').textContent = fmt(s.cached);
  $('metaApi').textContent = fmt(s.apiCalls);
  $('metaErrors').textContent = fmt(s.errors);
  if (s.total > 0) {
    const pct = (s.processed / s.total) * 100;
    $('metaProgress').textContent = pct.toFixed(0) + '%';
    $('progressFill').style.width = pct + '%';
  } else {
    $('metaProgress').textContent = '—';
    $('progressFill').style.width = '0%';
  }
  if (s.lastError) {
    setStatus('Error: ' + s.lastError.slice(0, 50), 'error');
  } else if (s.running) {
    setStatus(`Sampling… ${s.processed}/${s.total}`);
  }
}

async function loadScores() {
  const r = await fetch('/api/scores');
  const data = await r.json();
  state.points = data.points || [];
  if (!state.points.length) {
    setStatus('No data — click Run Sample', 'info');
  } else {
    setStatus(`${state.points.length.toLocaleString()} points loaded`, 'success');
  }
  rebuildLayers();
}

let pollTimer = null;
async function pollSampler() {
  try {
    const s = await fetch('/api/sample/status').then((r) => r.json());
    updateSamplerUI(s);
    if (s.running) {
      clearTimeout(pollTimer);
      pollTimer = setTimeout(pollSampler, 1500);
    } else if (s.finishedAt) {
      await loadScores();
    }
  } catch (e) {
    setStatus('Status error: ' + e.message, 'error');
  }
}

function bindSamplerButtons() {
  $('btnSample').addEventListener('click', async () => {
    setStatus('Starting sampler…');
    try {
      const r = await fetch('/api/sample', { method: 'POST' });
      const j = await r.json();
      if (j.error) {
        setStatus(j.error, 'error');
        return;
      }
      pollSampler();
    } catch (e) {
      setStatus('Failed to start: ' + e.message, 'error');
    }
  });
  $('btnStop').addEventListener('click', async () => {
    await fetch('/api/sample/stop', { method: 'POST' });
    setStatus('Sampler stopped');
    pollSampler();
  });
}

window.initMap = async function initMap() {
  const cfg = window.__APP_CONFIG__;
  state.map = new google.maps.Map($('map'), {
    center: cfg.defaultCenter,
    zoom: cfg.defaultZoom,
    mapTypeId: 'roadmap',
    streetViewControl: false,
    mapTypeControl: false,
    fullscreenControl: false,
    zoomControl: true,
    zoomControlOptions: { position: google.maps.ControlPosition.RIGHT_CENTER },
    maxZoom: 18,
    styles: MAP_STYLE,
    backgroundColor: '#e2e8f0',
    gestureHandling: 'greedy',
  });

  window.__appMap__ = state.map;  // exposed for headless screenshots
  state.map.addListener('zoom_changed', applyZoomScaling);

  bindToggles();
  bindSamplerButtons();
  await loadScores();
  pollSampler();
};
