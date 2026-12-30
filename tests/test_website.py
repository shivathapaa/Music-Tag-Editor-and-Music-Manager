"""The website shows what the app does, so its examples are checked against the app's own code."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from music_tag_editor.core.patterns import make_filename, render, render_folders, track_values
from music_tag_editor.core.query import parse_query
from music_tag_editor.core.track import Field, Track

ROOT = Path(__file__).resolve().parent.parent
WEBSITE = ROOT / "website"
PAGE = (WEBSITE / "index.html").read_text(encoding="utf-8")
FIELDS = {
    "data-title": Field.TITLE,
    "data-artist": Field.ARTIST,
    "data-album": Field.ALBUM,
    "data-albumartist": Field.ALBUMARTIST,
    "data-track": Field.TRACK,
    "data-year": Field.DATE,
}


class _Page(HTMLParser):
    """Collects the name examples, the patterns, the searches, the links and the ids."""

    def __init__(self) -> None:
        super().__init__()
        self.path: list[tuple[str, dict[str, str]]] = []
        self.patterns: list[str] = []
        self.searches: list[str] = []
        self.files: set[str] = set()
        self.links: set[str] = set()
        self.ids: set[str] = set()
        self.rows: list[tuple[dict[str, str], str, dict[int, str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        if tag not in {"meta", "link", "img", "source", "input"}:
            self.path.append((tag, values))
        self.ids |= {values["id"]} if "id" in values else set()
        self.links |= {values["href"]} if "href" in values else set()
        self.files |= {values[name] for name in ("src", "srcset") if name in values}
        if "data-title" in values:
            self.rows.append((values, "", {}))

    def handle_endtag(self, tag: str) -> None:
        assert self.path.pop()[0] == tag, f"</{tag}> closes something else"

    def handle_data(self, data: str) -> None:
        if not self.path or not data.strip():
            return
        tag, values = self.path[-1]
        parents = {name for name, _ in self.path}
        if tag == "code":
            (self.patterns if "label" in parents else self.searches).append(data)
        elif tag == "th" and values.get("scope") == "row":
            tags, _, names = self.rows[-1]
            self.rows[-1] = (tags, data, names)
        elif "data-pattern" in values:
            self.rows[-1][2][int(values["data-pattern"])] = data


page = _Page()
page.feed(PAGE)


def _new_name(pattern: str, track: Track) -> str:
    folders, _, stem = pattern.rpartition("/")
    values = track_values(track)
    result = render(stem, values)
    assert result.ok
    name = make_filename(result.text, Path(track.path).suffix)
    return "/".join([*(render_folders(folders, values)[0] if folders else []), name])


@pytest.mark.parametrize("row", page.rows, ids=lambda row: row[1])
def test_new_names_are_what_the_app_gives(row: tuple[dict[str, str], str, dict[int, str]]) -> None:
    attributes, current, names = row
    track = Track(f"/music/{current}", tags={f: attributes[name] for name, f in FIELDS.items()})
    assert len(page.patterns) == 3
    assert names == {n: _new_name(p, track) for n, p in enumerate(page.patterns, start=1)}


def test_searches_find_what_the_page_says() -> None:
    def track(artist: str, year: str, title: str = "A Song", **values: object) -> Track:
        tags = {Field.TITLE: title, Field.ARTIST: artist, Field.DATE: year}
        return Track(f"/music/{title}.mp3", tags=tags, **values)  # type: ignore[arg-type]

    small = track("Queen", "1975", format="MP3", bitrate=128_000, has_art=True)
    live = track("Queen", "1979", "A Song (Live)", format="FLAC", bitrate=900_000, has_art=True)
    bare = track("Beyoncé", "2016", format="MP3", bitrate=320_000)
    found = {
        text: [t for t in (small, live, bare) if parse_query(text).matches(t)]
        for text in page.searches
    }
    assert found == {
        "missing:art": [bare],
        "format:mp3 bitrate:<192": [small],
        "artist:queen year:<1980 -live": [small],
        "beyonce": [bare],
    }


def test_downloads_are_the_ones_in_the_readme() -> None:
    download = re.compile(r"https://[^\s\")]+/releases/latest/download/[^\s\")]+")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert set(download.findall(PAGE)) == set(download.findall(readme))


def test_every_file_and_section_the_page_uses_exists() -> None:
    local = page.files | {link for link in page.links if "://" not in link}
    for target in local - {"./"}:
        if target.startswith("#"):
            assert target[1:] in page.ids, target
        else:
            assert (WEBSITE / target).is_file(), target


def test_the_page_loads_nothing_from_elsewhere() -> None:
    assert not [source for source in page.files if "://" in source]
    assert "://" not in (WEBSITE / "style.css").read_text(encoding="utf-8")
