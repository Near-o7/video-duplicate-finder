from pathlib import Path
import json
import os
import sqlite3
import time

ALGORITHM_VERSION = "phash63-temporal-v2-1s"


def data_dir():
    override = os.environ.get("VIDEO_DUPLICATE_FINDER_DATA_DIR")
    root = Path(override) if override else Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))) / "ComparadorVideos"
    root.mkdir(parents=True, exist_ok=True)
    return root


class Cache:
    """Fingerprint cache keyed by path and validated by size, time, device, inode and algorithm.

    Writes are grouped into transactions. A crash loses at most the last
    uncommitted entries, which are simply computed again on the next scan.
    """

    COMMIT_EVERY = 200
    COMMIT_SECONDS = 2.0

    def __init__(self, path=None):
        self.db = sqlite3.connect(path or data_dir() / "cache.sqlite3", timeout=30)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS entries (path TEXT PRIMARY KEY, stamp TEXT, payload TEXT)")
        self.uncommitted = 0
        self.last_commit = time.monotonic()

    @staticmethod
    def stamp(record):
        return f"{record.size}:{record.mtime_ns}:{record.device}:{record.inode}:{ALGORITHM_VERSION}"

    def get(self, record):
        row = self.db.execute("SELECT stamp, payload FROM entries WHERE path=?", (record.key,)).fetchone()
        if row and row[0] == self.stamp(record):
            try:
                payload = json.loads(row[1])
            except (ValueError, TypeError):
                return {}
            if isinstance(payload, dict):
                return payload
        return {}

    def put(self, record, **updates):
        """Store top-level values, keeping the other values of a still-valid entry."""
        if not updates:
            return
        assignments = ", ".join("?, excluded.payload -> ?" for _ in updates)
        paths = [f'$."{key}"' for key in updates]
        self.db.execute(
            "INSERT INTO entries (path, stamp, payload) VALUES (?, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET payload = CASE "
            "WHEN entries.stamp = excluded.stamp AND json_valid(entries.payload) AND json_type(entries.payload) = 'object' "
            f"THEN json_set(entries.payload, {assignments}) ELSE excluded.payload END, stamp = excluded.stamp",
            (record.key, self.stamp(record), json.dumps(updates), *[value for path in paths for value in (path, path)]))
        self.uncommitted += 1
        if self.uncommitted >= self.COMMIT_EVERY or time.monotonic() - self.last_commit >= self.COMMIT_SECONDS:
            self.commit()

    def commit(self):
        self.db.commit()
        self.uncommitted = 0
        self.last_commit = time.monotonic()

    def close(self):
        try:
            self.commit()
        finally:
            self.db.close()
