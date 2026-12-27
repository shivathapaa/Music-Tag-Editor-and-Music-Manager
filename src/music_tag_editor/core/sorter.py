"""Sort any files into another folder by extension (the "Filter Files" tool of version 1)."""

from __future__ import annotations

import os
import re
import threading
from collections import Counter
from collections.abc import Iterable

from .fileops import ConflictPolicy, OpKind, PlannedOp, path_key, plan

EXTENSION_PRESETS: dict[str, tuple[str, ...]] = {
    "Lossy audio": ("mp3", "m4a", "aac", "ogg", "opus", "wma"),
    "Lossless audio": ("flac", "wav", "aif", "aiff", "ape", "wv", "dsf"),
    "Images": ("jpg", "jpeg", "png", "gif", "bmp", "webp"),
    "Playlists & cue sheets": ("m3u", "m3u8", "pls", "cue"),
    "Text & logs": ("txt", "nfo", "log", "pdf", "md"),
    "Videos": ("mp4", "mkv", "avi", "mov", "webm"),
}

_EXT_RE = re.compile(r"^[a-z0-9]{1,12}$")
_SKIPPED_DIRS = frozenset({"$recycle.bin", "system volume information", "@eadir", "#recycle"})


def parse_extensions(text: str) -> list[str]:
    """``"mp3, .FLAC *.txt"`` → ``["mp3", "flac", "txt"]``. Raises ``ValueError`` on junk."""
    result: list[str] = []
    for raw in re.split(r"[\s,;]+", text):
        ext = raw.strip().lower().lstrip("*").lstrip(".")
        if not ext:
            continue
        if not _EXT_RE.match(ext):
            raise ValueError(f"'{raw}' is not a file extension.")
        if ext not in result:
            result.append(ext)
    return result


def plan_sort(
    source: str,
    destination: str,
    extensions: Iterable[str],
    *,
    kind: OpKind = OpKind.MOVE,
    keep_structure: bool = True,
    policy: ConflictPolicy = ConflictPolicy.NUMBER,
    cancel: threading.Event | None = None,
) -> list[PlannedOp]:
    """Plan moving/copying every file with one of *extensions* from *source* to *destination*.

    Matching is case-insensitive. Hidden and system folders are skipped, and so is the
    destination when it lies inside the source.
    """
    source = os.path.abspath(source)
    destination = os.path.abspath(destination)
    if path_key(source) == path_key(destination):
        raise ValueError("Choose a destination folder different from the source folder.")
    wanted = {e.lower().lstrip(".") for e in extensions}
    if not wanted:
        raise ValueError("Add at least one file type.")
    dest_key = path_key(destination)

    pairs: list[tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(source):
        if cancel is not None and cancel.is_set():
            break
        dirnames[:] = sorted(
            d
            for d in dirnames
            if not d.startswith(".")
            and d.lower() not in _SKIPPED_DIRS
            and path_key(os.path.join(dirpath, d)) != dest_key
        )
        rel = os.path.relpath(dirpath, source)
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            ext = os.path.splitext(name)[1][1:].lower()
            if ext not in wanted:
                continue
            target_dir = (
                os.path.join(destination, rel) if keep_structure and rel != "." else destination
            )
            pairs.append((os.path.join(dirpath, name), os.path.join(target_dir, name)))
    return plan(pairs, kind, policy)


def count_by_extension(ops: Iterable[PlannedOp]) -> Counter[str]:
    return Counter(os.path.splitext(op.src)[1][1:].lower() for op in ops)
