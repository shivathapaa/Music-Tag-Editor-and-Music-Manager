"""Safe, previewable, undoable file operations (rename, move, copy).

Operations are *planned* first (so the UI can show exactly what will happen), then executed.
Nothing is ever overwritten. Every executed batch is recorded in a persistent journal so it can
be undone, even after the application restarts.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import sys
import threading
import time
import unicodedata
import uuid
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int], None]

#: Windows and macOS file systems are case-insensitive by default.
CASE_INSENSITIVE_FS = sys.platform in ("win32", "darwin")


class OpKind(StrEnum):
    MOVE = "move"
    COPY = "copy"


class Status(StrEnum):
    READY = "ready"
    UNCHANGED = "unchanged"
    CONFLICT = "conflict"
    SKIPPED = "skipped"
    ERROR = "error"
    DONE = "done"


class ConflictPolicy(StrEnum):
    SKIP = "skip"
    NUMBER = "number"  # "Song (1).mp3"


@dataclass(slots=True)
class PlannedOp:
    src: str
    dst: str
    kind: OpKind = OpKind.MOVE
    status: Status = Status.READY
    note: str = ""


def path_key(path: str) -> str:
    """Comparison key for *path* that matches how the file system compares names."""
    key = unicodedata.normalize("NFC", os.path.normpath(os.path.abspath(path)))
    return key.casefold() if CASE_INSENSITIVE_FS else key


def _is_case_only_change(src: str, dst: str) -> bool:
    return src != dst and path_key(src) == path_key(dst)


def _numbered(dst: str, n: int) -> str:
    folder, name = os.path.split(dst)
    stem, ext = os.path.splitext(name)
    return os.path.join(folder, f"{stem} ({n}){ext}")


def plan(
    pairs: Iterable[tuple[str, str]],
    kind: OpKind = OpKind.MOVE,
    policy: ConflictPolicy = ConflictPolicy.SKIP,
) -> list[PlannedOp]:
    """Turn ``(source, destination)`` pairs into checked operations.

    Detects unchanged names, destinations that already exist, and several sources that would
    end up with the same name. With ``ConflictPolicy.NUMBER`` conflicting names get a
    ``" (1)"``-style suffix instead of being skipped.
    """
    ops: list[PlannedOp] = []
    taken: set[str] = set()
    pairs = list(pairs)
    sources = {path_key(src) for src, _ in pairs} if kind is OpKind.MOVE else set()
    for src, dst in pairs:
        op = PlannedOp(src, dst, kind)
        ops.append(op)
        if not os.path.lexists(src):
            op.status, op.note = Status.ERROR, "The file no longer exists."
            continue
        if src == dst:
            op.status = Status.UNCHANGED
            continue
        key = path_key(dst)
        case_only = kind is OpKind.MOVE and _is_case_only_change(src, dst)
        occupied = key in taken or (
            not case_only and (os.path.lexists(dst) or (key in sources and key != path_key(src)))
        )
        if occupied:
            if policy is ConflictPolicy.NUMBER:
                n = 1
                while True:
                    candidate = _numbered(dst, n)
                    ckey = path_key(candidate)
                    if ckey not in taken and ckey not in sources and not os.path.lexists(candidate):
                        break
                    n += 1
                op.dst, key = candidate, path_key(candidate)
                op.note = "Renamed to avoid overwriting an existing file."
            else:
                op.status = Status.CONFLICT
                op.note = (
                    "Another file in this batch gets the same name."
                    if key in taken
                    else "A file with this name already exists."
                )
                continue
        taken.add(key)
    return ops


# -------------------------------------------------------------------------------- journal
@dataclass(slots=True)
class JournalEntry:
    title: str
    ops: list[dict[str, Any]] = field(default_factory=list)
    dirs_created: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created: float = field(default_factory=time.time)
    undone: bool = False

    @property
    def count(self) -> int:
        return len(self.ops)


class Journal:
    """Recent file-operation batches, persisted as JSON lines (newest last)."""

    def __init__(self, path: str | os.PathLike[str] | None = None, max_entries: int = 50) -> None:
        self.path = os.fspath(path) if path is not None else None
        self.max_entries = max_entries
        self._lock = threading.Lock()
        self._entries: list[JournalEntry] = []
        self._load()

    def _load(self) -> None:
        if not self.path or not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        data = json.loads(line)
                        self._entries.append(JournalEntry(**data))
                    except (ValueError, TypeError):
                        continue  # tolerate a truncated last line
        except OSError as exc:
            log.warning("Could not read the undo journal: %s", exc)

    def _save(self) -> None:
        if not self.path:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        tmp = f"{self.path}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for entry in self._entries:
                fh.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
        os.replace(tmp, self.path)

    def append(self, entry: JournalEntry) -> None:
        with self._lock:
            self._entries.append(entry)
            self._entries = self._entries[-self.max_entries :]
            self._save()

    def entries(self) -> list[JournalEntry]:
        with self._lock:
            return list(self._entries)

    def last_undoable(self) -> JournalEntry | None:
        with self._lock:
            for entry in reversed(self._entries):
                if not entry.undone:
                    return entry
        return None

    def mark_undone(self, entry_id: str) -> None:
        with self._lock:
            for entry in self._entries:
                if entry.id == entry_id:
                    entry.undone = True
            self._save()


# ------------------------------------------------------------------------------ execution
@dataclass(slots=True)
class ExecResult:
    done: list[PlannedOp] = field(default_factory=list)
    failed: list[PlannedOp] = field(default_factory=list)
    entry: JournalEntry | None = None
    cancelled: bool = False

    @property
    def moved_pairs(self) -> list[tuple[str, str]]:
        return [(op.src, op.dst) for op in self.done if op.kind is OpKind.MOVE]

    @property
    def copied_pairs(self) -> list[tuple[str, str]]:
        return [(op.src, op.dst) for op in self.done if op.kind is OpKind.COPY]


def _ensure_parent(path: str) -> list[str]:
    """Create the parent folders of *path*; return the ones created (outermost first)."""
    created: list[str] = []
    parent = os.path.dirname(path)
    missing: list[str] = []
    while parent and not os.path.isdir(parent):
        missing.append(parent)
        new_parent = os.path.dirname(parent)
        if new_parent == parent:
            break
        parent = new_parent
    for folder in reversed(missing):
        os.mkdir(folder)
        created.append(folder)
    return created


def _rename_case_only(src: str, dst: str) -> None:
    tmp = os.path.join(os.path.dirname(src), f".mte-{uuid.uuid4().hex[:8]}.tmp")
    os.rename(src, tmp)
    try:
        os.rename(tmp, dst)
    except OSError:
        os.rename(tmp, src)
        raise


def _move(src: str, dst: str) -> None:
    if _is_case_only_change(src, dst):
        _rename_case_only(src, dst)
        return
    if os.path.lexists(dst):
        raise FileExistsError(f"Destination exists: {dst}")
    shutil.move(src, dst)


def _remove_empty_dirs(folders: Iterable[str], inside: Iterable[str]) -> None:
    """Remove emptied folders, climbing upwards but never leaving (or deleting) *inside* roots."""
    roots = [os.path.join(path_key(r), "") for r in inside]
    for folder in sorted(set(folders), key=len, reverse=True):
        current = folder
        while current and any(path_key(current).startswith(r) for r in roots):
            try:
                os.rmdir(current)  # only succeeds for empty folders
            except OSError:
                break
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent


def execute(
    ops: Iterable[PlannedOp],
    title: str,
    *,
    journal: Journal | None = None,
    progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    remove_empty_source_dirs: bool = False,
    cleanup_roots: Iterable[str] = (),
) -> ExecResult:
    """Run every ``READY`` operation. Failures are collected, never raised.

    With *remove_empty_source_dirs*, folders emptied by moves are deleted, but only strictly
    inside *cleanup_roots* (typically the library folders).
    """
    todo = [op for op in ops if op.status is Status.READY]
    result = ExecResult()
    entry = JournalEntry(title=title)
    for i, op in enumerate(todo, start=1):
        if cancel is not None and cancel.is_set():
            result.cancelled = True
            break
        try:
            entry.dirs_created.extend(_ensure_parent(op.dst))
            if op.kind is OpKind.MOVE:
                _move(op.src, op.dst)
            else:
                if os.path.lexists(op.dst):
                    raise FileExistsError(f"Destination exists: {op.dst}")
                shutil.copy2(op.src, op.dst)
            st = os.stat(op.dst)
            entry.ops.append(
                {
                    "kind": op.kind.value,
                    "src": op.src,
                    "dst": op.dst,
                    "size": st.st_size,
                    "mtime_ns": st.st_mtime_ns,
                }
            )
            op.status = Status.DONE
            result.done.append(op)
        except OSError as exc:
            op.status, op.note = Status.ERROR, exc.strerror or str(exc)
            result.failed.append(op)
            log.warning("%s %s -> %s failed: %s", op.kind, op.src, op.dst, exc)
        if progress:
            progress(i, len(todo))

    if remove_empty_source_dirs:
        _remove_empty_dirs(
            (os.path.dirname(op.src) for op in result.done if op.kind is OpKind.MOVE),
            cleanup_roots,
        )
    if entry.ops:
        result.entry = entry
        if journal is not None:
            journal.append(entry)
    return result


@dataclass(slots=True)
class UndoResult:
    restored: list[tuple[str, str]] = field(default_factory=list)  # (from, back_to)
    removed_copies: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def undo(entry: JournalEntry, progress: ProgressCallback | None = None) -> UndoResult:
    """Reverse *entry*: move files back and delete copies that weren't modified since."""
    result = UndoResult()
    ops = list(reversed(entry.ops))
    for i, op in enumerate(ops, start=1):
        src, dst = op["src"], op["dst"]
        try:
            if op["kind"] == OpKind.MOVE.value:
                if not os.path.lexists(dst):
                    result.skipped.append(f"{dst} is gone; it was not moved back.")
                elif os.path.lexists(src) and not _is_case_only_change(dst, src):
                    result.skipped.append(f"{src} exists again; {dst} was left in place.")
                else:
                    _ensure_parent(src)
                    _move(dst, src)
                    result.restored.append((dst, src))
            else:
                if not os.path.lexists(dst):
                    continue
                st = os.stat(dst)
                if st.st_size != op.get("size") or st.st_mtime_ns != op.get("mtime_ns"):
                    result.skipped.append(f"{dst} was changed after copying; it was kept.")
                else:
                    os.remove(dst)
                    result.removed_copies.append(dst)
        except OSError as exc:
            result.skipped.append(f"{dst}: {exc.strerror or exc}")
        if progress:
            progress(i, len(ops))
    for folder in reversed(entry.dirs_created):
        with contextlib.suppress(OSError):
            os.rmdir(folder)
    entry.undone = True
    return result
