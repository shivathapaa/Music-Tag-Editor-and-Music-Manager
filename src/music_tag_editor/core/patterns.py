"""Name templates: render tags into file/folder names, parse names back into tags, and make
names safe on every operating system.

Template syntax::

    {title}                 a field value
    {track:02}              zero-padded number
    {albumartist|artist|Unknown Artist}
                            first non-empty alternative; an alternative that is not a field
                            name is used as literal text
    [{track:02} - ]{title}  optional section: dropped when a field inside it is empty
    /                       folder separator (folder templates only)
    \\[ \\] \\{ \\} \\\\    literal brackets/braces/backslash
"""

from __future__ import annotations

import functools
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from .track import Field, Track

#: Fields usable in templates, with a short description for the UI.
TEMPLATE_FIELDS: Final[dict[str, str]] = {
    "title": "Title",
    "artist": "Artist (as tagged)",
    "first_artist": "First artist only (drops feat., &, commas)",
    "album": "Album",
    "albumartist": "Album artist",
    "first_albumartist": "First album artist only",
    "track": "Track number",
    "tracktotal": "Total tracks",
    "disc": "Disc number",
    "disctotal": "Total discs",
    "year": "Year",
    "date": "Full date",
    "genre": "Genre",
    "composer": "Composer",
    "bpm": "BPM",
    "format": "Format (MP3, FLAC, ...)",
    "filename": "Current file name (without extension)",
}

#: Template field → tag field for parsing file names into tags.
PARSE_FIELDS: Final[dict[str, Field]] = {
    "title": Field.TITLE,
    "artist": Field.ARTIST,
    "album": Field.ALBUM,
    "albumartist": Field.ALBUMARTIST,
    "genre": Field.GENRE,
    "composer": Field.COMPOSER,
    "comment": Field.COMMENT,
    "year": Field.DATE,
    "track": Field.TRACK,
    "tracktotal": Field.TRACKTOTAL,
    "disc": Field.DISC,
    "disctotal": Field.DISCTOTAL,
    "bpm": Field.BPM,
}
_NUMERIC_PARSE_FIELDS: Final = frozenset(
    {"track", "tracktotal", "disc", "disctotal", "year", "bpm"}
)
_IGNORE_FIELDS: Final = frozenset({"ignore", "_", "*"})

FILENAME_PRESETS: Final[list[tuple[str, str]]] = [
    ("Title", "{title}"),
    ("Title - Artist", "{title}[ - {first_artist}]"),
    ("Artist - Title", "[{first_artist} - ]{title}"),
    ("Title (Artist)", "{title}[ ({first_artist})]"),
    ("Title - Album", "{title}[ - {album}]"),
    ("Title - Album Artist", "{title}[ - {albumartist}]"),
    ("Track Title", "[{track:02} ]{title}"),
    ("Track. Title", "[{track:02}. ]{title}"),
    ("Track Title - Artist", "[{track:02} ]{title}[ - {first_artist}]"),
    ("Disc-Track Title", "[{disc}-][{track:02} ]{title}"),
    ("Artist - Album - Track - Title", "[{first_artist} - ][{album} - ][{track:02} - ]{title}"),
]

FOLDER_PRESETS: Final[list[tuple[str, str]]] = [
    ("Artist", "{first_artist|Unknown Artist}"),
    ("Album Artist", "{albumartist|first_artist|Unknown Artist}"),
    ("Album", "{album|Unknown Album}"),
    ("Album Artist / Album", "{albumartist|first_artist|Unknown Artist}/{album|Unknown Album}"),
    (
        "Album Artist / Year - Album",
        "{albumartist|first_artist|Unknown Artist}/[{year} - ]{album|Unknown Album}",
    ),
    ("Genre / Artist", "{genre|Unknown Genre}/{first_artist|Unknown Artist}"),
    ("No sub-folders", ""),
]

PARSE_PRESETS: Final[list[tuple[str, str]]] = [
    ("Artist - Title", "{artist} - {title}"),
    ("Title - Artist", "{title} - {artist}"),
    ("Track - Title", "{track} - {title}"),
    ("Track. Title", "{track}. {title}"),
    ("Track Title", "{track} {title}"),
    ("Track - Artist - Title", "{track} - {artist} - {title}"),
    ("Artist - Album - Track - Title", "{artist} - {album} - {track} - {title}"),
]

_ARTIST_SPLIT = re.compile(r"\s*(?:[,;/&]|\b(?:feat|ft|vs)\b\.?|\bfeaturing\b)\s*", re.IGNORECASE)
_SPEC_RE = re.compile(r"^0?\d{1,2}$")
_ILLEGAL_RE = re.compile(r'[<>:"|?*\x00-\x1f\x7f]')
_SPACES_RE = re.compile(r"\s+")
_RESERVED: Final = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
MAX_COMPONENT_BYTES: Final = 255


class TemplateError(ValueError):
    """The template is malformed; the message explains why."""


# ------------------------------------------------------------------------------ helpers
def first_artist(value: str) -> str:
    """``"Arijit Singh & Harshdeep Kaur"`` → ``"Arijit Singh"`` (keeps ``"Daft Punk"``)."""
    for part in _ARTIST_SPLIT.split(value):
        if part.strip():
            return part.strip()
    return value.strip()


def track_values(track: Track) -> dict[str, str]:
    """All template variables for *track*."""
    artist = track.tag(Field.ARTIST)
    albumartist = track.tag(Field.ALBUMARTIST)
    date = track.tag(Field.DATE)
    number = track.tag(Field.TRACK).split("/")[0]
    disc = track.tag(Field.DISC).split("/")[0]
    return {
        "title": track.tag(Field.TITLE),
        "artist": artist,
        "first_artist": first_artist(artist) if artist else "",
        "album": track.tag(Field.ALBUM),
        "albumartist": albumartist,
        "first_albumartist": first_artist(albumartist) if albumartist else "",
        "track": number,
        "tracktotal": track.tag(Field.TRACKTOTAL),
        "disc": disc,
        "disctotal": track.tag(Field.DISCTOTAL),
        "year": date[:4],
        "date": date,
        "genre": track.tag(Field.GENRE),
        "composer": track.tag(Field.COMPOSER),
        "bpm": track.tag(Field.BPM),
        "format": track.format,
        "filename": track.stem,
    }


def _truncate_utf8(text: str, max_bytes: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore").rstrip(" .")


def sanitize_component(name: str, replacement: str = "") -> str:
    """Make one path component valid on Windows, macOS and Linux.

    Removes (or replaces) characters Windows forbids, turns slashes into dashes, collapses
    whitespace, drops leading/trailing dots and spaces, and avoids reserved device names.
    """
    name = unicodedata.normalize("NFC", name)
    name = name.replace("/", "-").replace("\\", "-")
    name = _SPACES_RE.sub(" ", name)  # tabs/newlines become spaces before control chars go
    name = _ILLEGAL_RE.sub(replacement, name)
    name = _SPACES_RE.sub(" ", name).strip()
    name = name.lstrip(". ").rstrip(". ")
    if name.split(".")[0].upper() in _RESERVED:
        name = f"{name}_"
    return _truncate_utf8(name, MAX_COMPONENT_BYTES)


def make_filename(stem: str, extension: str, replacement: str = "") -> str:
    """Sanitize *stem* and append *extension* (``"flac"`` or ``".flac"``), within 255 bytes."""
    ext = extension if not extension or extension.startswith(".") else f".{extension}"
    stem = sanitize_component(stem, replacement)
    if not stem:
        return ""
    budget = MAX_COMPONENT_BYTES - len(ext.encode("utf-8"))
    return _truncate_utf8(stem, budget) + ext


# ------------------------------------------------------------------------------ parsing
@dataclass(frozen=True, slots=True)
class _Literal:
    text: str


@dataclass(frozen=True, slots=True)
class _FieldRef:
    alternatives: tuple[str, ...]
    width: int


@dataclass(frozen=True, slots=True)
class _Optional:
    children: tuple[_Literal | _FieldRef | _Optional, ...]


_Node = _Literal | _FieldRef | _Optional


def _parse_field(body: str, known: frozenset[str]) -> _FieldRef:
    width = 0
    if ":" in body:
        head, spec = body.rsplit(":", 1)
        if _SPEC_RE.match(spec.strip()):
            body, width = head, int(spec.strip())
    alternatives = tuple(a.strip() for a in body.split("|"))
    if not alternatives or not alternatives[0]:
        raise TemplateError("Empty field: write a name between the braces, like {title}.")
    if alternatives[0] not in known:
        raise TemplateError(f"Unknown field {{{alternatives[0]}}}.")
    return _FieldRef(alternatives, width)


_RENDER_NAMES: Final = frozenset(TEMPLATE_FIELDS)
_PARSE_NAMES: Final = frozenset(PARSE_FIELDS) | _IGNORE_FIELDS


@functools.lru_cache(maxsize=128)
def parse_template(template: str, for_parsing: bool = False) -> tuple[_Node, ...]:
    """Parse *template* into nodes. Raises ``TemplateError`` with a helpful message.

    With *for_parsing* the field names allowed are those that can be read from a file name
    (including ``{ignore}``); otherwise those that can be rendered.
    """
    known = _PARSE_NAMES if for_parsing else _RENDER_NAMES
    stack: list[list[_Node]] = [[]]
    literal: list[str] = []

    def flush() -> None:
        if literal:
            stack[-1].append(_Literal("".join(literal)))
            literal.clear()

    i = 0
    while i < len(template):
        ch = template[i]
        if ch == "\\" and i + 1 < len(template) and template[i + 1] in "[]{}\\":
            literal.append(template[i + 1])
            i += 2
            continue
        if ch == "{":
            end = template.find("}", i + 1)
            if end < 0:
                raise TemplateError("A '{' is not closed with '}'.")
            flush()
            stack[-1].append(_parse_field(template[i + 1 : end], known))
            i = end + 1
            continue
        if ch == "}":
            raise TemplateError("A '}' has no matching '{'.")
        if ch == "[":
            flush()
            stack.append([])
        elif ch == "]":
            if len(stack) == 1:
                raise TemplateError("A ']' has no matching '['.")
            flush()
            group = stack.pop()
            stack[-1].append(_Optional(tuple(group)))
        else:
            literal.append(ch)
        i += 1
    if len(stack) != 1:
        raise TemplateError("A '[' is not closed with ']'.")
    flush()
    return tuple(stack[0])


def template_fields(template: str) -> list[str]:
    """Field names referenced by *template* (first alternatives), in order."""
    names: list[str] = []

    def walk(nodes: tuple[_Node, ...]) -> None:
        for node in nodes:
            if isinstance(node, _FieldRef):
                names.extend(a for a in node.alternatives if a in TEMPLATE_FIELDS)
            elif isinstance(node, _Optional):
                walk(node.children)

    walk(parse_template(template))
    return list(dict.fromkeys(names))


# ---------------------------------------------------------------------------- rendering
@dataclass(frozen=True, slots=True)
class RenderResult:
    text: str
    missing: tuple[str, ...]  # required fields that were empty

    @property
    def ok(self) -> bool:
        return not self.missing and bool(self.text.strip())


def _render_nodes(
    nodes: tuple[_Node, ...], values: Mapping[str, str], value_filter: str | None
) -> tuple[str, list[str]]:
    out: list[str] = []
    missing: list[str] = []
    for node in nodes:
        if isinstance(node, _Literal):
            out.append(node.text)
        elif isinstance(node, _FieldRef):
            text = ""
            for alt in node.alternatives:
                # An alternative that is not a field name is literal fallback text.
                text = values.get(alt, "").strip() if alt in TEMPLATE_FIELDS else alt
                if text:
                    break
            if not text:
                missing.append(node.alternatives[0])
                continue
            if node.width and text.isdigit():
                text = text.zfill(node.width)
            if value_filter is not None:
                text = text.replace("/", value_filter).replace("\\", value_filter)
            out.append(text)
        else:
            text, inner_missing = _render_nodes(node.children, values, value_filter)
            if not inner_missing:
                out.append(text)
    return "".join(out), missing


def render(template: str, values: Mapping[str, str]) -> RenderResult:
    """Render a single-component template (a file name stem, no folders)."""
    text, missing = _render_nodes(parse_template(template), values, value_filter="-")
    return RenderResult(text, tuple(dict.fromkeys(missing)))


def render_folders(
    template: str, values: Mapping[str, str], replacement: str = ""
) -> tuple[list[str], tuple[str, ...]]:
    """Render a folder template into sanitized path components.

    Slashes inside tag values become dashes; slashes written in the template separate folders.
    Empty components are dropped.
    """
    text, missing = _render_nodes(parse_template(template), values, value_filter="-")
    parts = [sanitize_component(p, replacement) for p in re.split(r"[/\\]", text)]
    return [p for p in parts if p], tuple(dict.fromkeys(missing))


# ------------------------------------------------------------------- filename → tags
@functools.lru_cache(maxsize=64)
def compile_parser(template: str) -> re.Pattern[str]:
    """Compile a "tags from file name" template into an anchored regular expression."""
    pattern: list[str] = ["^"]
    used: set[str] = set()
    for node in parse_template(template, for_parsing=True):
        if isinstance(node, _Optional):
            raise TemplateError("Optional sections [...] can't be used when reading file names.")
        if isinstance(node, _Literal):
            for chunk in re.split(r"(\s+)", node.text):
                if not chunk:
                    continue
                pattern.append(r"\s+" if chunk.isspace() else re.escape(chunk))
            continue
        name = node.alternatives[0]
        if len(node.alternatives) > 1:
            raise TemplateError("Alternatives with '|' can't be used when reading file names.")
        if name in _IGNORE_FIELDS:
            pattern.append(r".+?")
            continue
        if name not in PARSE_FIELDS:
            raise TemplateError(f"{{{name}}} can't be read from a file name.")
        if name in used:
            raise TemplateError(f"{{{name}}} appears more than once.")
        used.add(name)
        group = r"\d+" if name in _NUMERIC_PARSE_FIELDS else r".+?"
        pattern.append(f"(?P<{name}>{group})")
    pattern.append("$")
    if not used:
        raise TemplateError("Use at least one field, for example {artist} - {title}.")
    return re.compile("".join(pattern))


def parse_filename(template: str, stem: str) -> dict[Field, str] | None:
    """Extract tag values from a file name *stem*, or ``None`` when it doesn't match."""
    match = compile_parser(template).match(stem.strip())
    if match is None:
        return None
    values: dict[Field, str] = {}
    for name, raw in match.groupdict().items():
        value = raw.strip()
        if name in ("track", "tracktotal", "disc", "disctotal", "bpm") and value.isdigit():
            value = str(int(value))
        if value:
            values[PARSE_FIELDS[name]] = value
    return values
