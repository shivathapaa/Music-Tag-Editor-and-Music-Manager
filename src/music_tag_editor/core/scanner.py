"""Find audio files under a set of roots and read them in parallel, using the cache."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass

from .cache import TrackCache
from .fileops import path_key
from .formats import is_audio_file, is_hidden_entry, is_skipped_dir
from .tags import read_track
from .track import Track

TracksCallback = Callable[[list[Track]], None]
ProgressCallback = Callable[[int, int], None]


@dataclass(slots=True)
class ScanStats:
    total: int = 0
    cached: int = 0
    read: int = 0
    errors: int = 0
    cancelled: bool = False
    elapsed: float = 0.0


def _norm_key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def merge_roots(existing: Iterable[str], added: Iterable[str]) -> list[str]:
    """Combine library folders/files without overlaps.

    A root inside another root is dropped; a new root that contains existing ones replaces
    them. Order is preserved.
    """
    result: list[tuple[str, str]] = []  # (path, key)
    for raw in [*existing, *added]:
        path = os.path.abspath(raw)
        key = path_key(path)
        if any(key == k or key.startswith(os.path.join(k, "")) for _, k in result):
            continue
        inside = os.path.join(key, "")
        result = [(p, k) for p, k in result if not k.startswith(inside)]
        result.append((path, key))
    return [p for p, _ in result]


def is_under(path: str, roots: Iterable[str]) -> bool:
    """Whether *path* is one of *roots* or inside one of them."""
    key = path_key(os.path.abspath(path))
    for root in roots:
        root_key = path_key(os.path.abspath(root))
        if key == root_key or key.startswith(os.path.join(root_key, "")):
            return True
    return False


def discover(
    roots: Iterable[str], cancel: threading.Event | None = None
) -> Iterator[tuple[str, os.stat_result]]:
    """Yield ``(path, stat)`` for every supported audio file under *roots*.

    *roots* may contain folders or individual files. Hidden and system folders are skipped,
    symlinked folders are followed once (cycles are detected), and duplicates from
    overlapping roots are reported only once.
    """
    seen: set[str] = set()
    visited_dirs: set[str] = set()
    for given_root in roots:
        root = os.path.abspath(given_root)
        if os.path.isfile(root):
            key = _norm_key(root)
            if is_audio_file(root) and key not in seen:
                seen.add(key)
                yield root, os.stat(root)
            continue
        stack = [root]
        visited_dirs.add(_norm_key(os.path.realpath(root)))
        while stack:
            if cancel is not None and cancel.is_set():
                return
            folder = stack.pop()
            try:
                with os.scandir(folder) as it:
                    entries = sorted(it, key=lambda e: e.name.casefold())
            except OSError:
                continue
            subdirs: list[str] = []
            for entry in entries:
                try:
                    if entry.is_dir():
                        if is_skipped_dir(entry):
                            continue
                        if entry.is_symlink():
                            real = _norm_key(os.path.realpath(entry.path))
                            if real in visited_dirs:
                                continue
                            visited_dirs.add(real)
                        subdirs.append(entry.path)
                    elif is_audio_file(entry.name) and not is_hidden_entry(entry):
                        key = _norm_key(entry.path)
                        if key in seen:
                            continue
                        seen.add(key)
                        yield entry.path, entry.stat()
                except OSError:
                    continue
            stack.extend(reversed(subdirs))


class Scanner:
    """Reads a library, streaming results to the caller in batches."""

    def __init__(self, cache: TrackCache | None = None, max_workers: int | None = None) -> None:
        self.cache = cache
        # Parsing tags is Python code that holds the GIL, so more readers do not read faster;
        # a few still overlap the waiting for slow disks and network shares.
        self.max_workers = max_workers or min(4, (os.cpu_count() or 4))

    def scan(
        self,
        roots: Iterable[str],
        on_tracks: TracksCallback,
        *,
        on_progress: ProgressCallback | None = None,
        cancel: threading.Event | None = None,
        batch_size: int = 250,
        batch_interval: float = 0.15,
    ) -> ScanStats:
        """Scan *roots*; call *on_tracks* with batches and *on_progress* with ``(done, total)``.

        Callbacks run on the calling thread. Returns statistics; ``cancelled`` is set when
        *cancel* fired before the scan finished.
        """
        started = time.monotonic()
        roots = [os.path.abspath(r) for r in roots]
        stats = ScanStats()
        cancel = cancel or threading.Event()

        files = list(discover(roots, cancel))
        stats.total = len(files)
        if cancel.is_set():
            stats.cancelled = True
            return stats
        if on_progress:
            on_progress(0, stats.total)

        cached_rows = self.cache.load_all() if self.cache else {}
        misses: list[tuple[str, os.stat_result]] = []
        batch: list[Track] = []
        last_emit = time.monotonic()

        def flush(force: bool = False) -> None:
            nonlocal batch, last_emit
            now = time.monotonic()
            if batch and (force or len(batch) >= batch_size or now - last_emit >= batch_interval):
                on_tracks(batch)
                batch = []
                last_emit = now
                if on_progress:
                    on_progress(stats.cached + stats.read, stats.total)

        for path, st in files:
            row = cached_rows.get(path)
            track = None
            if row is not None and row[0] == st.st_mtime_ns and row[1] == st.st_size:
                track = TrackCache.decode(path, st.st_mtime_ns, st.st_size, row[2])
            if track is None:
                misses.append((path, st))
                continue
            stats.cached += 1
            stats.errors += track.error is not None
            batch.append(track)
            flush()
        flush(force=True)

        fresh: list[Track] = []
        if misses:
            with ThreadPoolExecutor(self.max_workers, thread_name_prefix="tag-reader") as pool:
                pending: set[Future[Track]] = set()
                queue = iter(misses)
                # Keep the queue short so cancellation is quick and memory stays flat.
                for path, st in queue:
                    pending.add(pool.submit(read_track, path, st))
                    if len(pending) >= self.max_workers * 4:
                        break
                while pending:
                    done, pending = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
                    for fut in done:
                        track = fut.result()
                        stats.read += 1
                        stats.errors += track.error is not None
                        batch.append(track)
                        fresh.append(track)
                    if cancel.is_set():
                        for fut in pending:
                            fut.cancel()
                        stats.cancelled = True
                        break
                    for path, st in queue:
                        pending.add(pool.submit(read_track, path, st))
                        if len(pending) >= self.max_workers * 4:
                            break
                    flush()
                    if self.cache and len(fresh) >= 500:
                        self.cache.put_many(fresh)
                        fresh = []
        flush(force=True)

        if self.cache:
            self.cache.put_many(fresh)
            if not stats.cancelled:
                # Never prune a root that is merely unavailable (e.g. an unplugged drive).
                present = [r for r in roots if os.path.isdir(r)]
                self.cache.prune(present, {p for p, _ in files})
        stats.elapsed = time.monotonic() - started
        return stats
