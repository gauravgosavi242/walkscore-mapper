const path = require('path');
const fs = require('fs');
const Database = require('better-sqlite3');

const DATA_DIR = path.join(__dirname, '..', 'data');
const DB_PATH = path.join(DATA_DIR, 'cache.db');

function ensureDataDir() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
}

function key(lat, lng) {
  return [lat.toFixed(4), lng.toFixed(4)];
}

class ScoreCache {
  constructor(dbPath = DB_PATH) {
    ensureDataDir();
    this.db = new Database(dbPath);
    this.db.pragma('journal_mode = WAL');
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS scores (
        lat_key TEXT NOT NULL,
        lng_key TEXT NOT NULL,
        lat REAL NOT NULL,
        lng REAL NOT NULL,
        walk INTEGER,
        transit INTEGER,
        bike INTEGER,
        fetched_at INTEGER NOT NULL,
        PRIMARY KEY (lat_key, lng_key)
      );
      CREATE INDEX IF NOT EXISTS idx_scores_latlng ON scores(lat, lng);
    `);
    this.getStmt = this.db.prepare(
      'SELECT walk, transit, bike, fetched_at FROM scores WHERE lat_key=? AND lng_key=?'
    );
    this.upsertStmt = this.db.prepare(`
      INSERT INTO scores (lat_key, lng_key, lat, lng, walk, transit, bike, fetched_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(lat_key, lng_key) DO UPDATE SET
        walk=excluded.walk,
        transit=excluded.transit,
        bike=excluded.bike,
        fetched_at=excluded.fetched_at
    `);
    this.allStmt = this.db.prepare(
      'SELECT lat, lng, walk, transit, bike FROM scores WHERE walk IS NOT NULL'
    );
    this.countStmt = this.db.prepare('SELECT COUNT(*) AS n FROM scores');
  }

  get(lat, lng) {
    const [lk, gk] = key(lat, lng);
    return this.getStmt.get(lk, gk);
  }

  put(lat, lng, walk, transit, bike) {
    const [lk, gk] = key(lat, lng);
    this.upsertStmt.run(lk, gk, lat, lng, walk, transit, bike, Date.now());
  }

  all() {
    return this.allStmt.all();
  }

  count() {
    return this.countStmt.get().n;
  }

  close() {
    this.db.close();
  }
}

module.exports = { ScoreCache, DATA_DIR };
