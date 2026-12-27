"""Supported audio formats and file-system filtering rules."""

from __future__ import annotations

import os
import stat
import sys

#: Extensions (lower-case, with dot) the library scanner picks up.
AUDIO_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".mp3",
        ".m4a",
        ".m4b",
        ".flac",
        ".ogg",
        ".oga",
        ".opus",
        ".wav",
        ".aif",
        ".aiff",
        ".aifc",
        ".wma",
        ".ape",
        ".wv",
        ".mpc",
        ".dsf",
    }
)

#: Short, human-friendly labels for the format names reported by mediafile.
_FORMAT_LABELS: dict[str, str] = {
    "OGG": "Vorbis",
    "WAVE": "WAV",
    "Windows Media": "WMA",
    "DSD Stream File": "DSF",
    "Musepack": "MPC",
    "Monkey's Audio": "APE",
}

#: Formats that store audio without loss (used to rank duplicate copies).
LOSSLESS_FORMATS: frozenset[str] = frozenset(
    {"FLAC", "ALAC", "WAV", "AIFF", "APE", "WavPack", "DSF"}
)

#: Folder names that never contain a user's music.
_SKIPPED_DIRS: frozenset[str] = frozenset(
    {
        "$recycle.bin",
        "system volume information",
        "@eadir",
        "#recycle",
        "lost+found",
        "__macosx",
    }
)

_IS_WINDOWS = sys.platform == "win32"


def format_label(mediafile_format: str | None) -> str:
    """Return a short label such as ``"FLAC"`` or ``"Vorbis"`` for display."""
    if not mediafile_format:
        return ""
    return _FORMAT_LABELS.get(mediafile_format, mediafile_format)


def is_audio_file(name: str) -> bool:
    """True if *name* has a supported audio extension (case-insensitive)."""
    return os.path.splitext(name)[1].lower() in AUDIO_EXTENSIONS


def is_hidden_entry(entry: os.DirEntry[str]) -> bool:
    """True for dot-files (incl. macOS ``._`` AppleDouble files) and Windows hidden files."""
    if entry.name.startswith("."):
        return True
    if _IS_WINDOWS:
        try:
            attrs = int(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0))
        except OSError:
            return False
        return bool(attrs & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))
    return False


def is_skipped_dir(entry: os.DirEntry[str]) -> bool:
    """True for hidden folders and well-known system/trash folders."""
    return is_hidden_entry(entry) or entry.name.lower() in _SKIPPED_DIRS
