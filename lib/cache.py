import sqlite3
import time
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
DB_PATH = DATA_DIR / "cache.db"

DDL = """
CREATE TABLE IF NOT EXISTS scores (
    lat_key TEXT NOT NULL,
    lng_key TEXT NOT NULL,
    lat     REAL NOT NULL,
    lng     REAL NOT NULL,
    walk    INTEGER,
    transit INTEGER,
    bike    INTEGER,
    fetched_at INTEGER NOT NULL,
    PRIMARY KEY (lat_key, lng_key)
);
CREATE INDEX IF NOT EXISTS idx_scores_latlng ON scores(lat, lng);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _key(lat: float, lng: float) -> tuple[str, str]:
    return f"{lat:.4f}", f"{lng:.4f}"


class ScoreCache:
    def __init__(self, db_path: Path = DB_PATH):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(DDL)
        self._conn.commit()

    def get(self, lat: float, lng: float) -> dict | None:
        lk, gk = _key(lat, lng)
        row = self._conn.execute(
            "SELECT walk, transit, bike, fetched_at FROM scores WHERE lat_key=? AND lng_key=?",
            (lk, gk),
        ).fetchone()
        if row is None:
            return None
        return {"walk": row[0], "transit": row[1], "bike": row[2], "fetched_at": row[3]}

    def put(self, lat: float, lng: float, walk: int | None, transit: int | None, bike: int | None):
        lk, gk = _key(lat, lng)
        self._conn.execute(
            """
            INSERT INTO scores (lat_key, lng_key, lat, lng, walk, transit, bike, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(lat_key, lng_key) DO UPDATE SET
                walk=excluded.walk, transit=excluded.transit,
                bike=excluded.bike, fetched_at=excluded.fetched_at
            """,
            (lk, gk, lat, lng, walk, transit, bike, int(time.time() * 1000)),
        )
        self._conn.commit()

    def all(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT lat, lng, walk, transit, bike FROM scores WHERE walk IS NOT NULL"
        ).fetchall()
        return [{"lat": r[0], "lng": r[1], "walk": r[2], "transit": r[3], "bike": r[4]} for r in rows]

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM scores").fetchone()[0]

    def get_meta(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self._conn.commit()

    def clear_scores(self) -> None:
        self._conn.execute("DELETE FROM scores")
        self._conn.commit()

    def close(self):
        self._conn.close()
