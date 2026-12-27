"""Reading and writing tags.

All format-specific knowledge lives in mediafile (format-independent field mapping on top of
mutagen). This module adds validation, multi-value display, and a single-write-per-file API.
"""

from __future__ import annotations

import calendar
import contextlib
import logging
import os
import re
from collections.abc import Iterable, Mapping
from typing import Any, Final

from mediafile import Image, ImageType, MediaFile
from mutagen.apev2 import APEv2
from mutagen.asf import ASFTags
from mutagen.id3 import ID3
from mutagen.mp4 import MP4Tags

from .formats import LOSSLESS_FORMATS, format_label
from .track import Field, FieldKind, Track

log = logging.getLogger(__name__)


class _Unchanged:
    """Sentinel type: "leave the artwork as it is"."""

    _instance: _Unchanged | None = None

    def __new__(cls) -> _Unchanged:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "UNCHANGED"


UNCHANGED: Final = _Unchanged()

ArtChange = bytes | None | _Unchanged
"""``bytes`` replaces the artwork, ``None`` removes it, ``UNCHANGED`` leaves it alone."""


class TagError(Exception):
    """A file could not be read or written. The message is suitable for display."""


#: Field → mediafile attribute for plain (text/int/bool) fields.
_ATTRS: Final[dict[Field, str]] = {
    Field.TITLE: "title",
    Field.ARTIST: "artist",
    Field.ALBUM: "album",
    Field.ALBUMARTIST: "albumartist",
    Field.GENRE: "genre",
    Field.COMPOSER: "composer",
    Field.COMMENT: "comments",
    Field.LYRICS: "lyrics",
    Field.TRACK: "track",
    Field.TRACKTOTAL: "tracktotal",
    Field.DISC: "disc",
    Field.DISCTOTAL: "disctotal",
    Field.BPM: "bpm",
    Field.COMPILATION: "comp",
}

#: Raw keys used to show *all* values of fields that can hold several (e.g. two artists).
_MULTI_KEYS: Final[dict[Field, dict[str, str]]] = {
    Field.ARTIST: {
        "id3": "TPE1",
        "vorbis": "artist",
        "mp4": "\xa9ART",
        "asf": "Author",
        "ape": "Artist",
    },
    Field.ALBUMARTIST: {
        "id3": "TPE2",
        "vorbis": "albumartist",
        "mp4": "aART",
        "asf": "WM/AlbumArtist",
        "ape": "Album Artist",
    },
    Field.GENRE: {
        "id3": "TCON",
        "vorbis": "genre",
        "mp4": "\xa9gen",
        "asf": "WM/Genre",
        "ape": "Genre",
    },
    Field.COMPOSER: {
        "id3": "TCOM",
        "vorbis": "composer",
        "mp4": "\xa9wrt",
        "asf": "WM/Composer",
        "ape": "Composer",
    },
}

MULTI_VALUE_SEPARATOR: Final = "; "

_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_DATE_RE = re.compile(r"^\s*(\d{4})(?:[-/.](\d{1,2})(?:[-/.](\d{1,2}))?)?(?:[T ].*)?\s*$")
_PAIR_RE = re.compile(r"^\s*(\d*)\s*(?:/\s*(\d*)\s*)?$")
_TRUE = frozenset({"1", "true", "yes", "y", "on", "x"})
_FALSE = frozenset({"", "0", "false", "no", "n", "off"})


# --------------------------------------------------------------------------- validation
def parse_date(value: str) -> tuple[int, int | None, int | None]:
    """Parse ``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD`` (``/`` and ``.`` also accepted).

    Raises ``ValueError`` with a user-facing message when the value is not a valid date.
    """
    m = _DATE_RE.match(value)
    if not m:
        raise ValueError("Use YYYY, YYYY-MM or YYYY-MM-DD (for example 2017 or 2017-10-06).")
    year = int(m.group(1))
    month = int(m.group(2)) if m.group(2) else None
    day = int(m.group(3)) if m.group(3) else None
    if year < 1:
        raise ValueError("The year must be greater than 0.")
    if month is not None and not 1 <= month <= 12:
        raise ValueError("The month must be between 1 and 12.")
    if day is not None:
        assert month is not None
        last = calendar.monthrange(year, month)[1]
        if not 1 <= day <= last:
            raise ValueError(f"The day must be between 1 and {last} for that month.")
    return year, month, day


def format_date(year: int | None, month: int | None, day: int | None) -> str:
    if not year:
        return ""
    if month and day:
        return f"{year:04d}-{month:02d}-{day:02d}"
    if month:
        return f"{year:04d}-{month:02d}"
    return f"{year:04d}"


def parse_number_pair(value: str) -> tuple[int | None, int | None]:
    """Parse ``"3"``, ``"03"``, ``"3/12"`` or ``"/12"`` into ``(number, total)``."""
    m = _PAIR_RE.match(value)
    if not m:
        raise ValueError("Use a whole number, optionally followed by /total (for example 3/12).")
    number = int(m.group(1)) if m.group(1) else None
    total = int(m.group(2)) if m.group(2) else None
    for n in (number, total):
        if n is not None and not 1 <= n <= 9999:
            raise ValueError("Numbers must be between 1 and 9999.")
    return number, total


def normalize_value(field: Field, value: str) -> str:
    """Validate user input for *field* and return its canonical form.

    An empty result means "remove this tag". Raises ``ValueError`` with a message that can be
    shown next to the field.
    """
    kind = field.kind
    if kind is FieldKind.TEXT:
        return value.strip()
    if kind is FieldKind.MULTILINE:
        return value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if kind is FieldKind.DATE:
        if not value.strip():
            return ""
        return format_date(*parse_date(value))
    if kind is FieldKind.BOOLEAN:
        v = value.strip().lower()
        if v in _TRUE:
            return "1"
        if v in _FALSE:
            return ""
        raise ValueError("Use yes or no.")
    # INTEGER
    stripped = value.strip()
    if not stripped:
        return ""
    if field is Field.BPM:
        try:
            bpm = round(float(stripped.replace(",", ".")))
        except ValueError:
            raise ValueError("BPM must be a number.") from None
        if not 1 <= bpm <= 999:
            raise ValueError("BPM must be between 1 and 999.")
        return str(bpm)
    number, total = parse_number_pair(stripped)
    if field in (Field.TRACK, Field.DISC):
        if number is None and total is None:
            return ""
        if total is not None:
            return f"{number or ''}/{total}"
        return str(number)
    if total is not None:
        raise ValueError("Enter a single whole number.")
    return "" if number is None else str(number)


def image_mime(data: bytes) -> str | None:
    """Return ``image/jpeg`` or ``image/png`` for supported artwork, else ``None``."""
    if data.startswith(_JPEG_MAGIC):
        return "image/jpeg"
    if data.startswith(_PNG_MAGIC):
        return "image/png"
    return None


# ------------------------------------------------------------------------------ reading
def _describe(exc: BaseException, path: str) -> str:
    text = str(exc) or type(exc).__name__
    for prefix in (f"{path}: ", f"'{path}': ", f"{path!r}: "):
        text = text.replace(prefix, "")
    return text.strip() or type(exc).__name__


def _tag_flavour(tags: Any) -> str | None:
    """Classify a mutagen tag container."""
    if isinstance(tags, ID3):
        return "id3"
    if isinstance(tags, MP4Tags):
        return "mp4"
    if isinstance(tags, ASFTags):
        return "asf"
    if isinstance(tags, APEv2):
        return "ape"
    if hasattr(tags, "vendor"):  # VComment (FLAC, Ogg Vorbis/Opus/FLAC)
        return "vorbis"
    return None


def _raw_values(tags: Any, flavour: str, key: str) -> list[str]:
    try:
        if flavour == "id3":
            values: list[str] = []
            for frame in tags.getall(key):
                values.extend(frame.genres if key == "TCON" else frame.text)
            return [str(v) for v in values]
        if flavour == "ape":
            item = tags.get(key)
            return str(item).split("\0") if item is not None else []
        items = tags.get(key) or []
        return [str(v) for v in items]
    except Exception:  # pragma: no cover - defensive: never fail a read over display sugar
        return []


def _joined_values(tags: Any, flavour: str | None, field: Field, fallback: str) -> str:
    if flavour is None:
        return fallback
    values = [v.strip() for v in _raw_values(tags, flavour, _MULTI_KEYS[field][flavour])]
    values = [v for v in dict.fromkeys(values) if v]
    if len(values) > 1:
        return MULTI_VALUE_SEPARATOR.join(values)
    return fallback


def _total_from_pair(tags: Any, flavour: str | None, key: str) -> int | None:
    """Recover a total stored as ``"3/12"`` in a Vorbis/APE number field."""
    if flavour not in ("vorbis", "ape"):
        return None
    for raw in _raw_values(tags, flavour, key):
        try:
            _, total = parse_number_pair(raw)
        except ValueError:
            continue
        if total:
            return total
    return None


def _int_text(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return ""
    return str(value)


def _read_tags(mf: MediaFile) -> dict[Field, str]:
    mg = mf.mgfile
    raw_tags = getattr(mg, "tags", None)
    flavour = _tag_flavour(raw_tags) if raw_tags is not None else None
    tags: dict[Field, str] = {}

    for field in (Field.TITLE, Field.ALBUM, Field.COMMENT, Field.LYRICS):
        value = getattr(mf, _ATTRS[field])
        if value:
            tags[field] = str(value).strip() if field.kind is FieldKind.TEXT else str(value)
    for field in (Field.ARTIST, Field.ALBUMARTIST, Field.GENRE, Field.COMPOSER):
        value = str(getattr(mf, _ATTRS[field]) or "").strip()
        value = _joined_values(raw_tags, flavour, field, value)
        if value:
            tags[field] = value

    for field in (Field.TRACK, Field.TRACKTOTAL, Field.DISC, Field.DISCTOTAL, Field.BPM):
        text = _int_text(getattr(mf, _ATTRS[field]))
        if text:
            tags[field] = text
    if Field.TRACKTOTAL not in tags:
        total = _total_from_pair(
            raw_tags, flavour, "tracknumber" if flavour == "vorbis" else "Track"
        )
        if total:
            tags[Field.TRACKTOTAL] = str(total)
    if Field.DISCTOTAL not in tags:
        total = _total_from_pair(raw_tags, flavour, "discnumber" if flavour == "vorbis" else "Disc")
        if total:
            tags[Field.DISCTOTAL] = str(total)

    year = mf.year if isinstance(mf.year, int) else None
    date = format_date(year, mf.month or None, mf.day or None)
    if date:
        tags[Field.DATE] = date
    if mf.comp:
        tags[Field.COMPILATION] = "1"
    return tags


def _read_info(track: Track, mf: MediaFile) -> None:
    info = getattr(mf.mgfile, "info", None)
    track.format = format_label(mf.format)
    track.duration = float(getattr(info, "length", 0) or mf.length or 0.0)
    bitrate = getattr(info, "bitrate", 0) or mf.bitrate or 0
    if not bitrate and track.duration > 0:
        bitrate = track.size * 8 / track.duration
    track.bitrate = int(bitrate)
    track.sample_rate = int(getattr(info, "sample_rate", 0) or mf.samplerate or 0)
    bits = getattr(info, "bits_per_sample", 0)
    lossless = track.format in LOSSLESS_FORMATS
    track.bit_depth = int(bits) if lossless and isinstance(bits, int) and bits > 1 else 0
    channels = getattr(info, "channels", 0) or mf.channels or 0
    track.channels = int(channels)


def read_track(path: str, st: os.stat_result | None = None) -> Track:
    """Read one file. Never raises for unreadable audio: the problem is stored in ``error``."""
    if st is None:
        st = os.stat(path)
    track = Track(path=path, size=st.st_size, mtime_ns=st.st_mtime_ns)
    try:
        mf = MediaFile(path)
        _read_info(track, mf)
        track.tags = _read_tags(mf)
        track.has_art = bool(mf.images)
    except Exception as exc:
        track.error = _describe(exc, path)
        log.debug("Could not read %s: %s", path, track.error)
    return track


def read_art(path: str) -> bytes | None:
    """Return the embedded front cover (or the first picture), or ``None``."""
    try:
        mf = MediaFile(path)
    except Exception as exc:
        raise TagError(_describe(exc, path)) from exc
    images = mf.images or []
    for image in images:
        if image.type == ImageType.front:
            return bytes(image.data)
    return bytes(images[0].data) if images else None


def snapshot(path: str, fields: Iterable[Field]) -> dict[Field, str]:
    """Current values of *fields* (``""`` when missing), used to build undo entries."""
    track = read_track(path)
    if track.error:
        raise TagError(track.error)
    return {f: track.tag(f) for f in fields}


# ------------------------------------------------------------------------------ writing
def _delete(mf: MediaFile, attr: str) -> None:
    with contextlib.suppress(KeyError, AttributeError, ValueError):  # already absent
        delattr(mf, attr)


def _apply(mf: MediaFile, field: Field, value: str, explicit: Mapping[Field, Any]) -> None:
    kind = field.kind
    if kind is FieldKind.DATE:
        if not value:
            for attr in ("year", "month", "day"):
                _delete(mf, attr)
            return
        year, month, day = parse_date(value)
        mf.year = year
        if month is None:
            _delete(mf, "month")
        else:
            mf.month = month
        if day is None:
            _delete(mf, "day")
        else:
            mf.day = day
        return

    attr = _ATTRS[field]
    if kind is FieldKind.BOOLEAN:
        if value == "1":
            mf.comp = True
        else:
            _delete(mf, attr)
        return

    if kind is FieldKind.INTEGER:
        if not value:
            _delete(mf, attr)
            return
        if field in (Field.TRACK, Field.DISC):
            number, total = parse_number_pair(value)
            total_field = Field.TRACKTOTAL if field is Field.TRACK else Field.DISCTOTAL
            if number is None:
                _delete(mf, attr)
            else:
                setattr(mf, attr, number)
            if total is not None and total_field not in explicit:
                setattr(mf, _ATTRS[total_field], total)
            return
        setattr(mf, attr, int(value))
        return

    if value:
        setattr(mf, attr, value)
    else:
        _delete(mf, attr)


def write_changes(
    path: str,
    changes: Mapping[Field, str | None],
    *,
    art: ArtChange = UNCHANGED,
    id3v23: bool = True,
    preserve_mtime: bool = False,
) -> None:
    """Apply *changes* (``None`` or ``""`` removes a tag) and *art* with one write.

    Raises ``ValueError`` for invalid values (before touching the file) and ``TagError`` when
    the file cannot be read or saved.
    """
    normalized = {f: normalize_value(f, v or "") for f, v in changes.items()}
    if isinstance(art, bytes) and image_mime(art) is None:
        raise ValueError("Artwork must be a JPEG or PNG image.")
    if not normalized and art is UNCHANGED:
        return

    st = os.stat(path) if preserve_mtime else None
    try:
        mf = MediaFile(path, id3v23=id3v23)
    except Exception as exc:
        raise TagError(_describe(exc, path)) from exc

    for field, value in normalized.items():
        _apply(mf, field, value, normalized)
    if art is None:
        mf.images = []
    elif isinstance(art, bytes):
        mf.images = [Image(data=art, desc="", type=ImageType.front)]

    try:
        mf.save()
    except Exception as exc:
        raise TagError(_describe(exc, path)) from exc
    if st is not None:
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
