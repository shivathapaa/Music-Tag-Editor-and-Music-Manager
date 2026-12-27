"""The library search language.

========================  ===============================================================
``daft punk``             every word appears somewhere (tags, file name or format)
``"get lucky"``           a phrase
``artist:daft``           inside one field: title artist album albumartist genre year
                          composer comment lyrics file folder path format ext
``year:>=2000``           numeric comparison (``<  <=  >  >=  =``) on year track disc bpm
                          bitrate (kbps) duration (seconds or m:ss) samplerate
``-live``  ``-genre:pop``  exclude matches
``missing:art``           an empty field (or no artwork / no error); ``has:`` is the opposite
========================  ===============================================================

Matching is case- and accent-insensitive.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from .track import Field, Track, fold

_TOKEN_RE: Final = re.compile(r'(-?)(?:([A-Za-z]+):)?(?:"([^"]*)"?|(\S+))')
_NUMBER_OP_RE: Final = re.compile(r"^(<=|>=|<|>|=)?\s*(\d+(?:[.:]\d+)?)$")
_LEADING_INT_RE: Final = re.compile(r"\s*(\d+)")

TextGetter = Callable[[Track], str]
NumberGetter = Callable[[Track], float | None]


def _tag(f: Field) -> TextGetter:
    return lambda t: t.tags.get(f, "")


def _leading_int(f: Field) -> NumberGetter:
    def get(t: Track) -> float | None:
        m = _LEADING_INT_RE.match(t.tags.get(f, ""))
        return float(m.group(1)) if m else None

    return get


_TEXT_FIELDS: Final[dict[str, TextGetter]] = {
    "title": _tag(Field.TITLE),
    "artist": _tag(Field.ARTIST),
    "album": _tag(Field.ALBUM),
    "albumartist": _tag(Field.ALBUMARTIST),
    "genre": _tag(Field.GENRE),
    "year": _tag(Field.DATE),
    "date": _tag(Field.DATE),
    "composer": _tag(Field.COMPOSER),
    "comment": _tag(Field.COMMENT),
    "lyrics": _tag(Field.LYRICS),
    "track": _tag(Field.TRACK),
    "disc": _tag(Field.DISC),
    "bpm": _tag(Field.BPM),
    "file": lambda t: t.filename,
    "filename": lambda t: t.filename,
    "folder": lambda t: t.folder,
    "path": lambda t: t.path,
    "format": lambda t: t.format,
    "ext": lambda t: t.extension,
}

_NUMBER_FIELDS: Final[dict[str, NumberGetter]] = {
    "year": _leading_int(Field.DATE),
    "track": _leading_int(Field.TRACK),
    "disc": _leading_int(Field.DISC),
    "bpm": _leading_int(Field.BPM),
    "bitrate": lambda t: round(t.bitrate / 1000) if t.bitrate else None,
    "duration": lambda t: round(t.duration) if t.duration else None,
    "samplerate": lambda t: t.sample_rate or None,
}

#: Numeric fields where a bare value (no operator) still means a substring match.
_SUBSTRING_BY_DEFAULT: Final = frozenset({"year"})

_PRESENCE: Final[dict[str, Callable[[Track], bool]]] = {
    "art": lambda t: t.has_art,
    "artwork": lambda t: t.has_art,
    "cover": lambda t: t.has_art,
    "error": lambda t: bool(t.error),
}


@dataclass(frozen=True, slots=True)
class _Term:
    test: Callable[[Track], bool]
    negate: bool = False


@dataclass(frozen=True, slots=True)
class Query:
    """A parsed search. An empty query matches everything."""

    text: str = ""
    terms: tuple[_Term, ...] = field(default=())

    def __bool__(self) -> bool:
        return bool(self.terms)

    def matches(self, track: Track) -> bool:
        return all(term.test(track) != term.negate for term in self.terms)


def _parse_number(name: str, text: str) -> float | None:
    if name == "duration" and ":" in text:
        minutes, _, seconds = text.partition(":")
        return float(minutes) * 60 + float(seconds or 0)
    if ":" in text:
        return None
    number = float(text)
    if name == "samplerate" and number < 1000:  # "44.1" means kHz
        number *= 1000
    return number


def _compare(get: NumberGetter, op: str, target: float) -> Callable[[Track], bool]:
    def test(t: Track) -> bool:
        value = get(t)
        if value is None:
            return False
        if op == "<":
            return value < target
        if op == "<=":
            return value <= target
        if op == ">":
            return value > target
        if op == ">=":
            return value >= target
        return value == target

    return test


def _contains(get: TextGetter, needle: str) -> Callable[[Track], bool]:
    return lambda t: needle in fold(get(t))


def _anywhere(needle: str) -> Callable[[Track], bool]:
    return lambda t: needle in t.search_text


def _non_empty(get: TextGetter) -> Callable[[Track], bool]:
    return lambda t: bool(get(t).strip())


def _negated(test: Callable[[Track], bool]) -> Callable[[Track], bool]:
    return lambda t: not test(t)


def _field_term(name: str, value: str) -> Callable[[Track], bool] | None:
    if name in ("has", "missing"):
        key = value.casefold()
        present = _PRESENCE.get(key)
        if present is None:
            getter = _TEXT_FIELDS.get(key)
            if getter is None:
                return None
            present = _non_empty(getter)
        return present if name == "has" else _negated(present)

    numeric = _NUMBER_FIELDS.get(name)
    if numeric is not None:
        m = _NUMBER_OP_RE.match(value)
        if m and (m.group(1) or name not in _SUBSTRING_BY_DEFAULT):
            try:
                target = _parse_number(name, m.group(2))
            except ValueError:
                target = None
            if target is not None:
                return _compare(numeric, m.group(1) or "=", target)

    getter = _TEXT_FIELDS.get(name)
    if getter is None:
        return None
    return _contains(getter, fold(value))


def _is_unfinished_field(token: str) -> bool:
    """``artist:`` while the user is still typing the value."""
    name = token[:-1].casefold()
    return token.endswith(":") and (
        name in _TEXT_FIELDS or name in _NUMBER_FIELDS or name in ("has", "missing")
    )


def parse_query(text: str) -> Query:
    """Parse the search box text. Unknown ``name:`` prefixes are searched as plain text."""
    terms: list[_Term] = []
    for m in _TOKEN_RE.finditer(text):
        negate = bool(m.group(1))
        name = (m.group(2) or "").casefold()
        quoted, bare = m.group(3), m.group(4)
        value = quoted if quoted is not None else (bare or "")
        if name:
            if not value.strip() and _is_unfinished_field(f"{name}:"):
                continue
            test = _field_term(name, value.strip()) if value.strip() else None
            if test is None:
                # Not a field we know ("re:stacks"): search for the whole token.
                raw = f"{m.group(2)}:{value}"
                terms.append(_Term(_anywhere(fold(raw)), negate))
            else:
                terms.append(_Term(test, negate))
            continue
        if not value.strip() or _is_unfinished_field(value):
            continue
        terms.append(_Term(_anywhere(fold(value)), negate))
    return Query(text, tuple(terms))
