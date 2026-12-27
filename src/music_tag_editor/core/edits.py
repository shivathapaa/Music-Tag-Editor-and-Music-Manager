"""Batch tag edits (with optional rename) and their undo."""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from . import fileops
from .tags import UNCHANGED, ArtChange, TagError, read_art, read_track, snapshot, write_changes
from .track import Field, Track

log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int], None]

#: Above this many files, previous artwork is not kept in memory for undo.
ART_UNDO_LIMIT = 200


@dataclass(slots=True)
class FileEdit:
    """What to change in one file. ``None`` (or ``""``) in *changes* removes a tag."""

    path: str
    changes: dict[Field, str | None] = field(default_factory=dict)
    art: ArtChange = UNCHANGED
    new_name: str | None = None  # new file name in the same folder, extension included


@dataclass(slots=True)
class EditRecord:
    """What a saved edit replaced, so it can be undone."""

    original_path: str
    path: str
    before: dict[Field, str]
    art_before: ArtChange = UNCHANGED


@dataclass(slots=True)
class EditOptions:
    id3v23: bool = True
    preserve_mtime: bool = False


@dataclass(slots=True)
class EditResult:
    records: list[EditRecord] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)  # fresh state of every touched file
    renamed: list[tuple[str, str]] = field(default_factory=list)
    failures: list[tuple[str, str]] = field(default_factory=list)  # (path, message)
    art_undo_dropped: bool = False
    cancelled: bool = False


def _undo_fields(changes: dict[Field, str | None]) -> list[Field]:
    """The fields an edit can change: "4/10" in Track (or Disc) also sets the total."""
    fields = list(changes)
    for number, total in ((Field.TRACK, Field.TRACKTOTAL), (Field.DISC, Field.DISCTOTAL)):
        if number in changes and total not in changes:
            fields.append(total)
    return fields


def _rename(path: str, new_name: str) -> str:
    """Rename within the folder; returns the new path. Raises ``OSError`` on conflict."""
    dst = os.path.join(os.path.dirname(path), new_name)
    (op,) = fileops.plan([(path, dst)])
    if op.status is fileops.Status.UNCHANGED:
        return path
    if op.status is not fileops.Status.READY:
        raise FileExistsError(op.note or "Cannot rename the file.")
    result = fileops.execute([op], title="Rename")
    if result.failed:
        raise OSError(result.failed[0].note)
    return dst


def apply_edits(
    edits: Sequence[FileEdit],
    options: EditOptions,
    progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> EditResult:
    """Write every edit (one save per file), renaming where requested."""
    result = EditResult()
    keep_art = sum(1 for e in edits if e.art is not UNCHANGED) <= ART_UNDO_LIMIT
    result.art_undo_dropped = not keep_art and any(e.art is not UNCHANGED for e in edits)
    for i, edit in enumerate(edits, start=1):
        if cancel is not None and cancel.is_set():
            result.cancelled = True
            break
        path = edit.path
        try:
            before = snapshot(path, _undo_fields(edit.changes)) if edit.changes else {}
            art_before: ArtChange = UNCHANGED
            if edit.art is not UNCHANGED and keep_art:
                art_before = read_art(path)
            write_changes(
                path,
                edit.changes,
                art=edit.art,
                id3v23=options.id3v23,
                preserve_mtime=options.preserve_mtime,
            )
            new_path = path
            if edit.new_name and edit.new_name != os.path.basename(path):
                try:
                    new_path = _rename(path, edit.new_name)
                except OSError as exc:
                    result.failures.append((path, f"Tags saved, but not renamed: {exc}"))
                if new_path != path:
                    result.renamed.append((path, new_path))
            result.records.append(EditRecord(path, new_path, before, art_before))
            result.tracks.append(read_track(new_path))
        except (TagError, ValueError, OSError) as exc:
            result.failures.append((path, str(exc)))
            log.warning("Saving %s failed: %s", path, exc)
        if progress:
            progress(i, len(edits))
    return result


def undo_edits(
    records: Sequence[EditRecord],
    options: EditOptions,
    progress: ProgressCallback | None = None,
) -> EditResult:
    """Restore the values (and names) recorded by :func:`apply_edits`."""
    result = EditResult()
    for i, rec in enumerate(reversed(records), start=1):
        path = rec.path
        try:
            if rec.path != rec.original_path:
                path = _rename(rec.path, os.path.basename(rec.original_path))
                if path != rec.path:
                    result.renamed.append((rec.path, path))
            changes: dict[Field, str | None] = {f: (v or None) for f, v in rec.before.items()}
            write_changes(
                path,
                changes,
                art=rec.art_before,
                id3v23=options.id3v23,
                preserve_mtime=options.preserve_mtime,
            )
            result.tracks.append(read_track(path))
        except (TagError, ValueError, OSError) as exc:
            result.failures.append((path, str(exc)))
        if progress:
            progress(i, len(records))
    return result
