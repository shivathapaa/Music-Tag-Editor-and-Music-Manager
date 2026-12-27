"""Batch text operations on tag values: case, find & replace, whitespace, numbering."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from enum import StrEnum

from .track import Field, Track

_WORD_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*", re.UNICODE)
_SPACES_RE = re.compile(r"[^\S\n]+")


class CaseStyle(StrEnum):
    TITLE = "Title Case"
    SENTENCE = "Sentence case"
    UPPER = "UPPER CASE"
    LOWER = "lower case"


def _is_acronym(word: str) -> bool:
    return len(word) > 1 and word.isupper()


def change_case(text: str, style: CaseStyle) -> str:
    """Change capitalization. Title/Sentence case keep acronyms (``DJ``, ``AC/DC``, ``II``)
    unless the whole text is upper case."""
    if style is CaseStyle.UPPER:
        return text.upper()
    if style is CaseStyle.LOWER:
        return text.lower()
    keep_acronyms = any(ch.islower() for ch in text)

    if style is CaseStyle.TITLE:

        def title_word(m: re.Match[str]) -> str:
            word = m.group(0)
            if keep_acronyms and _is_acronym(word):
                return word
            return word[:1].upper() + word[1:].lower()

        return _WORD_RE.sub(title_word, text)

    first = True

    def sentence_word(m: re.Match[str]) -> str:
        nonlocal first
        word = m.group(0)
        if keep_acronyms and _is_acronym(word):
            first = False
            return word
        result = word[:1].upper() + word[1:].lower() if first else word.lower()
        if result == "i":
            result = "I"
        first = False
        return result

    return _WORD_RE.sub(sentence_word, text)


def find_replace(
    text: str, find: str, replace: str, *, use_regex: bool = False, match_case: bool = False
) -> str:
    """Replace every occurrence. Raises ``re.error`` for an invalid regular expression."""
    if not find:
        return text
    flags = 0 if match_case else re.IGNORECASE
    pattern = find if use_regex else re.escape(find)
    replacement = replace if use_regex else replace.replace("\\", "\\\\")
    return re.sub(pattern, replacement, text, flags=flags)


def clean_whitespace(text: str) -> str:
    """Collapse runs of spaces/tabs and trim each line."""
    lines = [_SPACES_RE.sub(" ", line).strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def number_tracks(
    tracks: Iterable[Track], *, per_album: bool = True, set_total: bool = True, start: int = 1
) -> dict[str, dict[Field, str]]:
    """Number *tracks* in the given order, optionally restarting for each album (and disc).

    Returns the tag changes per path.
    """
    groups: dict[tuple[str, str, str], list[Track]] = defaultdict(list)
    for track in tracks:
        if per_album:
            artist = track.tag(Field.ALBUMARTIST) or track.tag(Field.ARTIST)
            key = (artist.casefold(), track.tag(Field.ALBUM).casefold(), track.tag(Field.DISC))
        else:
            key = ("", "", "")
        groups[key].append(track)

    changes: dict[str, dict[Field, str]] = {}
    for members in groups.values():
        for i, track in enumerate(members, start=start):
            change = {Field.TRACK: str(i)}
            if set_total:
                change[Field.TRACKTOTAL] = str(len(members) + start - 1)
            changes[track.path] = change
    return changes
