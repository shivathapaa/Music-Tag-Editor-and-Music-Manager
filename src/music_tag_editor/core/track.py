"""The in-memory representation of one audio file in the library."""

from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from typing import Any


class FieldKind(Enum):
    TEXT = "text"
    MULTILINE = "multiline"
    INTEGER = "integer"
    DATE = "date"
    BOOLEAN = "boolean"


class Field(StrEnum):
    """Tag fields the editor understands. Values are stable identifiers (used in the cache)."""

    TITLE = "title"
    ARTIST = "artist"
    ALBUM = "album"
    ALBUMARTIST = "albumartist"
    GENRE = "genre"
    DATE = "date"
    TRACK = "track"
    TRACKTOTAL = "tracktotal"
    DISC = "disc"
    DISCTOTAL = "disctotal"
    COMPOSER = "composer"
    COMMENT = "comment"
    LYRICS = "lyrics"
    BPM = "bpm"
    COMPILATION = "compilation"

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def kind(self) -> FieldKind:
        return _KINDS.get(self, FieldKind.TEXT)


_LABELS: dict[Field, str] = {
    Field.TITLE: "Title",
    Field.ARTIST: "Artist",
    Field.ALBUM: "Album",
    Field.ALBUMARTIST: "Album Artist",
    Field.GENRE: "Genre",
    Field.DATE: "Year",
    Field.TRACK: "Track",
    Field.TRACKTOTAL: "Total Tracks",
    Field.DISC: "Disc",
    Field.DISCTOTAL: "Total Discs",
    Field.COMPOSER: "Composer",
    Field.COMMENT: "Comment",
    Field.LYRICS: "Lyrics",
    Field.BPM: "BPM",
    Field.COMPILATION: "Compilation",
}

_KINDS: dict[Field, FieldKind] = {
    Field.DATE: FieldKind.DATE,
    Field.TRACK: FieldKind.INTEGER,
    Field.TRACKTOTAL: FieldKind.INTEGER,
    Field.DISC: FieldKind.INTEGER,
    Field.DISCTOTAL: FieldKind.INTEGER,
    Field.BPM: FieldKind.INTEGER,
    Field.COMPILATION: FieldKind.BOOLEAN,
    Field.COMMENT: FieldKind.MULTILINE,
    Field.LYRICS: FieldKind.MULTILINE,
}

#: Fields included in the free-text search haystack.
SEARCHABLE_FIELDS: tuple[Field, ...] = (
    Field.TITLE,
    Field.ARTIST,
    Field.ALBUM,
    Field.ALBUMARTIST,
    Field.GENRE,
    Field.DATE,
    Field.COMPOSER,
    Field.COMMENT,
)


def fold(text: str) -> str:
    """Case- and accent-insensitive form of *text* for search (``"Beyoncé"`` -> ``"beyonce"``)."""
    if text.isascii():
        return text.lower()
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


@dataclass(slots=True)
class Track:
    """One audio file: where it is, what it is, and what its tags say."""

    path: str
    size: int = 0
    mtime_ns: int = 0
    format: str = ""
    duration: float = 0.0
    bitrate: int = 0  # bits per second
    sample_rate: int = 0
    bit_depth: int = 0
    channels: int = 0
    has_art: bool = False
    tags: dict[Field, str] = field(default_factory=dict)
    error: str | None = None
    _search_text: str | None = field(default=None, repr=False, compare=False)

    # ------------------------------------------------------------------ helpers
    def tag(self, f: Field) -> str:
        return self.tags.get(f, "")

    @property
    def filename(self) -> str:
        return os.path.basename(self.path)

    @property
    def stem(self) -> str:
        return os.path.splitext(self.filename)[0]

    @property
    def extension(self) -> str:
        """Lower-case extension without the dot (``"flac"``)."""
        return os.path.splitext(self.path)[1][1:].lower()

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)

    @property
    def search_text(self) -> str:
        """Folded haystack (see :func:`fold`) for free-text search; cached until invalidated."""
        if self._search_text is None:
            parts = [self.filename, self.format]
            parts.extend(self.tags.get(f, "") for f in SEARCHABLE_FIELDS)
            self._search_text = fold("\x1f".join(parts))
        return self._search_text

    def invalidate(self) -> None:
        """Drop cached derived data after tags or path changed."""
        self._search_text = None

    # ------------------------------------------------------------ serialisation
    def to_dict(self) -> dict[str, Any]:
        """Compact representation for the on-disk cache (path/size/mtime stored separately)."""
        data: dict[str, Any] = {
            "f": self.format,
            "d": round(self.duration, 3),
            "b": self.bitrate,
            "s": self.sample_rate,
            "bd": self.bit_depth,
            "c": self.channels,
            "a": self.has_art,
            "t": {str(k): v for k, v in self.tags.items() if v},
        }
        if self.error:
            data["e"] = self.error
        return data

    @classmethod
    def from_dict(cls, path: str, size: int, mtime_ns: int, data: dict[str, Any]) -> Track:
        tags: dict[Field, str] = {}
        for key, value in data.get("t", {}).items():
            try:
                tags[Field(key)] = str(value)
            except ValueError:
                continue  # field removed in a newer version
        return cls(
            path=path,
            size=size,
            mtime_ns=mtime_ns,
            format=str(data.get("f", "")),
            duration=float(data.get("d", 0.0)),
            bitrate=int(data.get("b", 0)),
            sample_rate=int(data.get("s", 0)),
            bit_depth=int(data.get("bd", 0)),
            channels=int(data.get("c", 0)),
            has_art=bool(data.get("a", False)),
            tags=tags,
            error=data.get("e"),
        )
