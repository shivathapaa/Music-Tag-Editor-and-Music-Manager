"""The open library: its folders, the track cache, and scanning in the background."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.cache import TrackCache
from ..core.scanner import Scanner, ScanStats, is_under, merge_roots
from ..core.track import Track
from .library_model import LibraryModel
from .workers import Task, TaskContext, TaskManager

log = logging.getLogger(__name__)

#: Most tracks added to the table at once: large (cached) libraries pour in a slice at a time,
#: so the window stays responsive.
FLUSH_LIMIT = 2000


class Library(QObject):
    scan_started = Signal()
    #: ``ScanStats`` (``None`` when the scan failed).
    scan_finished = Signal(object)
    roots_changed = Signal()
    #: Tracks were added, removed or changed (summaries and completers listen).
    contents_changed = Signal()

    def __init__(
        self,
        model: LibraryModel,
        tasks: TaskManager,
        cache_path: str | None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.model = model
        self._tasks = tasks
        try:
            self.cache = TrackCache(cache_path)
        except Exception as exc:  # e.g. a read-only profile: keep working without a disk cache
            log.warning("Library cache unavailable (%s); using memory only.", exc)
            self.cache = TrackCache(None)
        self.roots: list[str] = []
        self._scan: Task | None = None
        self._pending: list[Track] = []
        # A finished scan whose last tracks are still being added (see _flush).
        self._finishing: tuple[tuple[ScanStats, set[str]], list[str], bool] | None = None
        self._written_during_scan: set[str] = set()
        self._flush_timer = QTimer(self)
        self._flush_timer.setSingleShot(True)
        self._flush_timer.timeout.connect(self._flush)
        # At most a few updates a second: summaries go over every track.
        self._contents_timer = QTimer(self)
        self._contents_timer.setSingleShot(True)
        self._contents_timer.setInterval(120)
        self._contents_timer.timeout.connect(self.contents_changed)
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.dataChanged):
            signal.connect(self._contents_changed_soon)

    # ------------------------------------------------------------------- roots
    def open(self, paths: Iterable[str]) -> None:
        """Replace the library with *paths* (folders and/or files)."""
        self.cancel_scan()
        self.roots = merge_roots([], paths)
        self.model.clear()
        self.roots_changed.emit()
        self._start_scan(self.roots, full=True)

    def add(self, paths: Iterable[str]) -> None:
        new = [p for p in merge_roots([], paths) if not is_under(p, self.roots)]
        if not new:
            return
        self.roots = merge_roots(self.roots, new)
        self.roots_changed.emit()
        if self.is_scanning():
            # Simplest correct behaviour: restart a full scan including the new folders.
            self.cancel_scan()
            self._start_scan(self.roots, full=True)
        else:
            self._start_scan(new, full=False)

    def read_files(self, paths: Iterable[str]) -> None:
        """Read files that are back in the library's folders (e.g. moved back by an undo).

        Unlike :meth:`add`, this never adds roots: files outside the library stay outside.
        """
        files = [p for p in paths if is_under(p, self.roots) and self.model.track_for(p) is None]
        if not files:
            return
        if self.is_scanning():
            self.cancel_scan()
            self._start_scan(self.roots, full=True)
        else:
            self._start_scan(files, full=False)

    def reload(self) -> None:
        if not self.roots:
            return
        self.cancel_scan()
        self._start_scan(self.roots, full=True)

    def close(self) -> None:
        self.cancel_scan()
        self.roots = []
        self.model.clear()
        self.roots_changed.emit()

    def missing_roots(self) -> list[str]:
        return [r for r in self.roots if not os.path.exists(r)]

    def _contents_changed_soon(self, *_args: object) -> None:
        if not self._contents_timer.isActive():
            self._contents_timer.start(400 if self.is_scanning() else 120)

    # ------------------------------------------------------------------ scanning
    def is_scanning(self) -> bool:
        return self._scan is not None or self._finishing is not None

    def cancel_scan(self) -> None:
        if self.is_scanning():
            if self._scan is not None:
                self._scan.cancel()
            self._scan = None  # late results from it are ignored (see _start_scan)
            self._finishing = None
            self._flush_timer.stop()
            self._pending.clear()
            self.model.flush()
            self.scan_finished.emit(ScanStats(cancelled=True))

    def _start_scan(self, roots: list[str], *, full: bool) -> None:
        scanner = Scanner(self.cache)
        roots = list(roots)
        self._written_during_scan.clear()

        def run(ctx: TaskContext) -> tuple[ScanStats, set[str]]:
            seen: set[str] = set()

            def on_tracks(batch: list[Track]) -> None:
                seen.update(t.path for t in batch)
                ctx.partial(batch)

            stats = scanner.scan(
                roots, on_tracks, on_progress=ctx.progress, cancel=ctx.cancel, batch_size=500
            )
            return stats, seen

        holder: list[Task] = []

        def current() -> bool:
            return bool(holder) and self._scan is holder[0]

        def on_partial(batch: list[Track]) -> None:
            if current():
                self._on_batch(batch)

        def on_result(result: tuple[ScanStats, set[str]]) -> None:
            if current():
                self._on_scan_done(result, roots, full)

        def on_error(message: str, _details: str) -> None:
            if current():
                self._on_scan_failed(message)

        task = self._tasks.run(
            run,
            title="Loading library" if full else "Adding to library",
            on_partial=on_partial,
            on_result=on_result,
            on_error=on_error,
        )
        holder.append(task)  # callbacks run later on this thread, so this is in time
        self._scan = task
        self.scan_started.emit()

    def _on_batch(self, batch: list[Track]) -> None:
        if self._written_during_scan:
            batch = [t for t in batch if t.path not in self._written_during_scan]
        self._pending.extend(batch)
        if not self._flush_timer.isActive():
            # The first rows appear immediately; later ones are grouped.
            self._flush_timer.start(0 if not self.model.rowCount() else 120)

    def _flush(self) -> None:
        batch, self._pending = self._pending[:FLUSH_LIMIT], self._pending[FLUSH_LIMIT:]
        if self._written_during_scan:
            batch = [t for t in batch if t.path not in self._written_during_scan]
        if batch:
            self.model.add_tracks(batch)
        if self._pending:
            self._flush_timer.start(0)
        elif self._finishing is not None:
            finishing, self._finishing = self._finishing, None
            self._finish_scan(*finishing)

    def _on_scan_done(
        self, result: tuple[ScanStats, set[str]], roots: list[str], full: bool
    ) -> None:
        self._scan = None
        self._finishing = (result, roots, full)  # completed once the last tracks are shown
        self._flush_timer.stop()
        self._flush()

    def _finish_scan(
        self, result: tuple[ScanStats, set[str]], roots: list[str], full: bool
    ) -> None:
        stats, seen = result
        if full and not stats.cancelled:
            existing = [r for r in roots if os.path.exists(r)]
            gone = [
                path
                for path in self.model.paths()
                if path not in seen
                and path not in self._written_during_scan
                and is_under(path, existing)
            ]
            self.model.remove_paths(gone)
        self.model.flush()
        self._written_during_scan.clear()
        self.scan_finished.emit(stats)

    def _on_scan_failed(self, message: str) -> None:
        log.error("Scanning failed: %s", message)
        self._scan = None
        self._flush_timer.stop()
        batch, self._pending = self._pending, []
        if batch:
            self.model.add_tracks(batch)
        self.model.flush()
        self.scan_finished.emit(None)

    # ------------------------------------------------------------- after writes
    def note_writing(self, paths: Iterable[str]) -> None:
        """Files about to be written: ignore stale versions from a running scan."""
        if self.is_scanning():
            self._written_during_scan.update(paths)

    def apply_saved(
        self, tracks: list[Track], renamed: list[tuple[str, str]] | None = None
    ) -> None:
        """Fresh tracks after a save (and the renames it did)."""
        renamed = renamed or []
        if self._scan is not None:
            self._written_during_scan.update(new for _, new in renamed)
        if renamed:
            self.cache.move_many(renamed)
        self.cache.put_many(tracks)
        self.model.relocate(renamed, fresh=tracks)

    def apply_moves(self, pairs: list[tuple[str, str]], *, keep_in_library: bool) -> None:
        """Files were moved (by a tool or an undo)."""
        if not pairs:
            return
        self.cache.move_many(pairs)
        if keep_in_library:
            # Only follow tracks the library shows: files it never had (other file types, or
            # files sorted from a folder outside the library) don't make their folder a root.
            outside = [
                new
                for old, new in pairs
                if not is_under(new, self.roots) and self.model.track_for(old) is not None
            ]
            if outside:
                folders = {os.path.dirname(p) for p in outside}
                common = os.path.commonpath(list(folders)) if len(folders) > 1 else folders.pop()
                self.roots = merge_roots(self.roots, [common])
                self.roots_changed.emit()
            self.model.relocate(pairs)
        else:
            self.model.remove_paths(old for old, _ in pairs)

    def apply_copies(self, pairs: list[tuple[str, str]]) -> None:
        if not pairs:
            return
        self.cache.copy_many(pairs)
        if any(is_under(new, self.roots) for _, new in pairs):
            self.reload()

    def forget(self, paths: Iterable[str]) -> None:
        """Files were deleted (moved to the Trash)."""
        paths = list(paths)
        self.cache.remove_many(paths)
        self.model.remove_paths(paths)

    def shutdown(self) -> None:
        if self._scan is not None:
            self._scan.cancel()
        self._tasks.wait(15_000)
        self.cache.close()
