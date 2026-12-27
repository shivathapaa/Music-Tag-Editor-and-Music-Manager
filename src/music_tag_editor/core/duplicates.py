"""Find duplicate tracks by comparing normalized tags (not file names)."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from .formats import LOSSLESS_FORMATS
from .track import Field, Track

_FEAT_BRACKETED = re.compile(r"\s*[(\[]\s*(?:feat|ft|featuring|with)\b\.?[^)\]]*[)\]]", re.I)
_FEAT_TRAILING = re.compile(r"\s+(?:feat|ft|featuring)\b\.?\s.*$", re.I)
_VERSION_BRACKETED = re.compile(
    r"\s*[(\[][^)\]]*\b(?:remaster(?:ed)?|deluxe|bonus(?: track)?|explicit|clean|mono|stereo|"
    r"album version|single version)\b[^)\]]*[)\]]",
    re.I,
)
_VERSION_TRAILING = re.compile(r"\s+-\s+(?:\d{4}\s+)?(?:digital\s+)?remaster(?:ed)?\b.*$", re.I)
_APOSTROPHES = re.compile(r"['\u2019\u02bc`]")  # '  ’  ʼ  `
_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)
_SPACES = re.compile(r"\s+")

#: Combinations offered in the UI, mirroring the options of version 1.
PRESETS: list[tuple[str, tuple[Field, ...]]] = [
    ("Title and Artist", (Field.TITLE, Field.ARTIST)),
    ("Title and Album", (Field.TITLE, Field.ALBUM)),
    ("Title and Album Artist", (Field.TITLE, Field.ALBUMARTIST)),
    ("Title, Artist and Album", (Field.TITLE, Field.ARTIST, Field.ALBUM)),
    ("Title only", (Field.TITLE,)),
]


@dataclass(slots=True)
class DuplicateOptions:
    fields: tuple[Field, ...] = (Field.TITLE, Field.ARTIST)
    ignore_punctuation: bool = True
    ignore_featuring: bool = True
    ignore_version_tags: bool = True
    duration_tolerance: float = 0.0  # seconds; 0 = durations are not compared


@dataclass(slots=True)
class DuplicateGroup:
    key: tuple[str, ...]
    tracks: list[Track] = field(default_factory=list)  # best copy first

    @property
    def best(self) -> Track:
        return self.tracks[0]

    @property
    def others(self) -> list[Track]:
        return self.tracks[1:]


def normalize_text(value: str, opts: DuplicateOptions) -> str:
    text = value
    if opts.ignore_featuring:
        text = _FEAT_TRAILING.sub("", _FEAT_BRACKETED.sub("", text))
    if opts.ignore_version_tags:
        text = _VERSION_TRAILING.sub("", _VERSION_BRACKETED.sub("", text))
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    if opts.ignore_punctuation:
        text = text.replace("&", " and ")
        text = _APOSTROPHES.sub("", text)  # "Don't" and "Dont" are the same word
        text = _NON_WORD.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def quality_key(track: Track) -> tuple[int, int, int, int, int, int, int]:
    """Higher is better: lossless, bitrate, sample rate, bit depth, has artwork, size."""
    return (
        int(track.format in LOSSLESS_FORMATS),
        track.bitrate,
        track.sample_rate,
        track.bit_depth,
        int(track.has_art),
        track.size,
        -len(track.path),  # prefer the shallower/shorter path on ties
    )


def _split_by_duration(tracks: list[Track], tolerance: float) -> list[list[Track]]:
    if tolerance <= 0:
        return [tracks]
    ordered = sorted(tracks, key=lambda t: t.duration)
    clusters: list[list[Track]] = [[ordered[0]]]
    for track in ordered[1:]:
        if track.duration - clusters[-1][-1].duration <= tolerance:
            clusters[-1].append(track)
        else:
            clusters.append([track])
    return clusters


def find_duplicates(
    tracks: Iterable[Track], opts: DuplicateOptions
) -> tuple[list[DuplicateGroup], int]:
    """Group duplicates. Returns ``(groups, skipped)`` where *skipped* counts tracks that
    lacked one of the compared fields (they are never matched on empty values)."""
    if not opts.fields:
        raise ValueError("Choose at least one field to compare.")
    buckets: dict[tuple[str, ...], list[Track]] = defaultdict(list)
    skipped = 0
    for track in tracks:
        if track.error:
            continue
        key = tuple(normalize_text(track.tag(f), opts) for f in opts.fields)
        if not all(key):
            skipped += 1
            continue
        buckets[key].append(track)

    groups: list[DuplicateGroup] = []
    for key, members in buckets.items():
        if len(members) < 2:
            continue
        for cluster in _split_by_duration(members, opts.duration_tolerance):
            if len(cluster) >= 2:
                ranked = sorted(cluster, key=quality_key, reverse=True)
                groups.append(DuplicateGroup(key, ranked))
    groups.sort(key=lambda g: g.key)
    return groups, skipped
