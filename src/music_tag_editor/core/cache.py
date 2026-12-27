"""A small SQLite cache of parsed tracks, keyed by path and validated by mtime + size.

Re-opening a library only needs a directory walk and a ``stat`` per file; files whose size and
modification time are unchanged are served from here instead of being parsed again.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sqlite3
import threading
from collections.abc import Iterable
from typing import Final

from .track import Track

log = logging.getLogger(__name__)

#: Bump when the reader or the stored representation changes; old caches are discarded.
SCHEMA_VERSION: Final = 1

_CREATE = """
CREATE TABLE IF NOT EXISTS tracks (
    path     TEXT PRIMARY KEY,
    mtime_ns INTEGER NOT NULL,
    size     INTEGER NOT NULL,
    data     TEXT NOT NULL
) WITHOUT ROWID
"""


class TrackCache:
    """Thread-safe; one connection guarded by a lock (writes are batched by callers)."""

    def __init__(self, db_path: str | os.PathLike[str] | None = None) -> None:
        self._path = os.fspath(db_path) if db_path is not None else ":memory:"
        self._lock = threading.RLock()
        self._conn = self._open()

    # ------------------------------------------------------------------ connection
    def _connect(self) -> sqlite3.Connection:
        if self._path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(self._path)), exist_ok=True)
        conn = sqlite3.connect(self._path, check_same_thread=False, isolation_level=None)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version != SCHEMA_VERSION:
                conn.execute("DROP TABLE IF EXISTS tracks")
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.execute(_CREATE)
        except BaseException:
            conn.close()
            raise
        return conn

    def _open(self) -> sqlite3.Connection:
        try:
            return self._connect()
        except sqlite3.DatabaseError as exc:
            log.warning("Track cache is unusable (%s); starting a new one.", exc)
            if self._path != ":memory:":
                for suffix in ("", "-wal", "-shm"):
                    with contextlib.suppress(OSError):
                        os.remove(self._path + suffix)
            return self._connect()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> TrackCache:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # --------------------------------------------------------------------- queries
    def load_all(self) -> dict[str, tuple[int, int, str]]:
        """Every cached row as ``path -> (mtime_ns, size, json)``."""
        with self._lock:
            rows = self._conn.execute("SELECT path, mtime_ns, size, data FROM tracks").fetchall()
        return {path: (mtime, size, data) for path, mtime, size, data in rows}

    def get(self, path: str, mtime_ns: int, size: int) -> Track | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM tracks WHERE path = ? AND mtime_ns = ? AND size = ?",
                (path, mtime_ns, size),
            ).fetchone()
        if row is None:
            return None
        return self.decode(path, mtime_ns, size, row[0])

    @staticmethod
    def decode(path: str, mtime_ns: int, size: int, data: str) -> Track | None:
        try:
            return Track.from_dict(path, size, mtime_ns, json.loads(data))
        except (ValueError, TypeError, AttributeError):
            return None

    # ---------------------------------------------------------------------- writes
    def put_many(self, tracks: Iterable[Track]) -> None:
        rows = [
            (
                t.path,
                t.mtime_ns,
                t.size,
                json.dumps(t.to_dict(), ensure_ascii=False, separators=(",", ":")),
            )
            for t in tracks
        ]
        if not rows:
            return
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.executemany(
                    "INSERT OR REPLACE INTO tracks (path, mtime_ns, size, data) "
                    "VALUES (?, ?, ?, ?)",
                    rows,
                )
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def remove_many(self, paths: Iterable[str]) -> None:
        rows = [(p,) for p in paths]
        if not rows:
            return
        with self._lock:
            self._conn.executemany("DELETE FROM tracks WHERE path = ?", rows)

    def _relocate(self, pairs: Iterable[tuple[str, str]], *, keep_source: bool) -> None:
        pairs = list(pairs)
        if not pairs:
            return
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                for src, dst in pairs:
                    self._conn.execute(
                        "INSERT OR REPLACE INTO tracks (path, mtime_ns, size, data) "
                        "SELECT ?, mtime_ns, size, data FROM tracks WHERE path = ?",
                        (dst, src),
                    )
                    if not keep_source:
                        self._conn.execute("DELETE FROM tracks WHERE path = ?", (src,))
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def move_many(self, pairs: Iterable[tuple[str, str]]) -> None:
        """Follow renamed/moved files (their size and mtime are preserved)."""
        self._relocate(pairs, keep_source=False)

    def copy_many(self, pairs: Iterable[tuple[str, str]]) -> None:
        self._relocate(pairs, keep_source=True)

    def prune(self, roots: Iterable[str], keep: set[str]) -> int:
        """Forget files under *roots* that were not seen in the latest scan."""
        prefixes = [os.path.join(os.path.abspath(r), "") for r in roots]
        with self._lock:
            paths = [row[0] for row in self._conn.execute("SELECT path FROM tracks")]
        stale = [p for p in paths if p not in keep and any(p.startswith(pr) for pr in prefixes)]
        self.remove_many(stale)
        return len(stale)

    def clear(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM tracks")
