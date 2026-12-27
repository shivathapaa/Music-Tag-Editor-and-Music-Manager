"""Duplicates, sort-by-type, text operations and version comparison."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from music_tag_editor.core.duplicates import DuplicateOptions, find_duplicates, normalize_text
from music_tag_editor.core.fileops import OpKind, Status
from music_tag_editor.core.sorter import count_by_extension, parse_extensions, plan_sort
from music_tag_editor.core.textops import (
    CaseStyle,
    change_case,
    clean_whitespace,
    find_replace,
    number_tracks,
)
from music_tag_editor.core.track import Field, Track
from music_tag_editor.core.version import is_newer, parse_version


def track(
    path: str, fmt: str = "MP3", bitrate: int = 128_000, duration: float = 200, **tags: str
) -> Track:
    return Track(
        path=path,
        size=bitrate // 8 * int(duration),
        format=fmt,
        bitrate=bitrate,
        duration=duration,
        tags={Field(k): v for k, v in tags.items()},
    )


# --------------------------------------------------------------------------- duplicates
@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Blinding Lights", "blinding lights"),
        ("Blinding Lights (feat. X)", "Blinding Lights"),
        ("Blinding Lights feat. X", "Blinding Lights"),
        ("Song - Remastered 2011", "Song"),
        ("Song (2011 Remaster)", "Song"),
        ("Beyoncé", "Beyonce"),
        ("Rock & Roll!", "rock and roll"),
        ("Don't Stop Me Now!", "dont stop me now"),
        ("Don\u2019t Stop", "Don't Stop"),
    ],
)
def test_normalize_equivalences(a: str, b: str) -> None:
    opts = DuplicateOptions()
    assert normalize_text(a, opts) == normalize_text(b, opts)


def test_live_versions_are_not_merged() -> None:
    opts = DuplicateOptions()
    assert normalize_text("Song (Live)", opts) != normalize_text("Song", opts)


def test_find_duplicates_ranks_best_copy_first() -> None:
    tracks = [
        track("/a/song.mp3", title="Song", artist="Band"),
        track("/b/Song.flac", fmt="FLAC", bitrate=900_000, title="song", artist="band"),
        track("/c/song (1).mp3", bitrate=320_000, title="Song!", artist="Band"),
        track("/d/other.mp3", title="Other", artist="Band"),
        track("/e/notitle.mp3", artist="Band"),
    ]
    groups, skipped = find_duplicates(tracks, DuplicateOptions())
    assert skipped == 1
    assert len(groups) == 1
    assert [t.path for t in groups[0].tracks] == ["/b/Song.flac", "/c/song (1).mp3", "/a/song.mp3"]
    assert groups[0].best.path == "/b/Song.flac"


def test_duration_tolerance_splits_different_recordings() -> None:
    tracks = [
        track("/a.mp3", duration=200, title="Song", artist="Band"),
        track("/b.mp3", duration=201, title="Song", artist="Band"),
        track("/c.mp3", duration=320, title="Song", artist="Band"),  # extended mix
    ]
    groups, _ = find_duplicates(tracks, DuplicateOptions(duration_tolerance=3))
    assert [sorted(t.path for t in g.tracks) for g in groups] == [["/a.mp3", "/b.mp3"]]
    groups, _ = find_duplicates(tracks, DuplicateOptions())
    assert len(groups[0].tracks) == 3


def test_find_duplicates_requires_fields() -> None:
    with pytest.raises(ValueError):
        find_duplicates([], DuplicateOptions(fields=()))


# ------------------------------------------------------------------------------ sorter
def test_parse_extensions() -> None:
    assert parse_extensions("mp3, .FLAC  *.txt;mp3") == ["mp3", "flac", "txt"]
    with pytest.raises(ValueError):
        parse_extensions("mp3, not an extension!")


def make_tree(root: Path) -> None:
    for rel in ["a/song.MP3", "a/cover.jpg", "b/c/notes.TXT", "b/c/track.flac", ".hidden/x.mp3"]:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(rel.encode())


def test_plan_sort_keeps_structure_and_ignores_case(tmp_path: Path) -> None:
    src, dst = tmp_path / "src", tmp_path / "dst"
    make_tree(src)
    ops = plan_sort(str(src), str(dst), ["mp3", "txt"])
    assert sorted(Path(op.dst).relative_to(dst).as_posix() for op in ops) == [
        "a/song.MP3",
        "b/c/notes.TXT",
    ]
    assert count_by_extension(ops) == {"mp3": 1, "txt": 1}


def test_plan_sort_flatten_numbers_conflicts(tmp_path: Path) -> None:
    src, dst = tmp_path / "src", tmp_path / "dst"
    for rel in ["x/a.mp3", "y/a.mp3"]:
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_bytes(b"1")
    ops = plan_sort(str(src), str(dst), ["mp3"], keep_structure=False, kind=OpKind.COPY)
    assert sorted(Path(op.dst).name for op in ops) == ["a (1).mp3", "a.mp3"]
    assert all(op.status is Status.READY for op in ops)


def test_plan_sort_skips_destination_inside_source(tmp_path: Path) -> None:
    src = tmp_path / "src"
    make_tree(src)
    dst = src / "sorted"
    (dst / "old").mkdir(parents=True)
    (dst / "old" / "already.mp3").write_bytes(b"1")
    ops = plan_sort(str(src), str(dst), ["mp3"])
    assert [Path(op.src).name for op in ops] == ["song.MP3"]
    with pytest.raises(ValueError):
        plan_sort(str(src), str(src), ["mp3"])
    with pytest.raises(ValueError):
        plan_sort(str(src), str(dst), [])


# ----------------------------------------------------------------------------- textops
@pytest.mark.parametrize(
    ("text", "style", "expected"),
    [
        ("don't stop me now", CaseStyle.TITLE, "Don't Stop Me Now"),
        ("HELLO WORLD", CaseStyle.TITLE, "Hello World"),
        ("live at the BBC with DJ snake", CaseStyle.TITLE, "Live At The BBC With DJ Snake"),
        ("rocky II", CaseStyle.TITLE, "Rocky II"),
        ("AC/DC back in black", CaseStyle.TITLE, "AC/DC Back In Black"),
        ("THE QUICK BROWN FOX", CaseStyle.SENTENCE, "The quick brown fox"),
        ("Live At The BBC", CaseStyle.SENTENCE, "Live at the BBC"),
        ("i think i can", CaseStyle.SENTENCE, "I think I can"),
        ("Mixed Case", CaseStyle.UPPER, "MIXED CASE"),
        ("Mixed Case", CaseStyle.LOWER, "mixed case"),
        ("2pac 99 problems", CaseStyle.TITLE, "2Pac 99 Problems"),
    ],
)
def test_change_case(text: str, style: CaseStyle, expected: str) -> None:
    assert change_case(text, style) == expected


def test_find_replace() -> None:
    assert find_replace("Feat. A feat. B", "feat.", "ft.") == "ft. A ft. B"
    assert find_replace("Feat. A feat. B", "feat.", "ft.", match_case=True) == "Feat. A ft. B"
    assert find_replace("a.b", ".", "-") == "a-b"  # literal by default
    assert find_replace("Track 01", r"\d+", "#", use_regex=True) == "Track #"
    assert find_replace("x", "", "y") == "x"
    assert find_replace("a", "a", "\\1") == "\\1"
    with pytest.raises(re.error):
        find_replace("x", "(", "", use_regex=True)


def test_clean_whitespace() -> None:
    assert clean_whitespace("  a   b \t c  ") == "a b c"
    assert clean_whitespace(" line  one \n  line two ") == "line one\nline two"


def test_number_tracks_per_album() -> None:
    tracks = [
        track("/1", album="A", artist="X"),
        track("/2", album="B", artist="X"),
        track("/3", album="A", artist="X"),
    ]
    changes = number_tracks(tracks)
    assert changes["/1"] == {Field.TRACK: "1", Field.TRACKTOTAL: "2"}
    assert changes["/3"] == {Field.TRACK: "2", Field.TRACKTOTAL: "2"}
    assert changes["/2"] == {Field.TRACK: "1", Field.TRACKTOTAL: "1"}
    flat = number_tracks(tracks, per_album=False, set_total=False)
    assert [flat[p][Field.TRACK] for p in ("/1", "/2", "/3")] == ["1", "2", "3"]


# ----------------------------------------------------------------------------- version
def test_parse_version() -> None:
    assert parse_version("v2.1.0") == ((2, 1, 0), False)
    assert parse_version("2.1") == ((2, 1, 0), False)
    assert parse_version("2.1.0-rc.1") == ((2, 1, 0), True)
    assert parse_version("garbage") is None


@pytest.mark.parametrize(
    ("candidate", "current", "newer"),
    [
        ("v2.0.1", "2.0.0", True),
        ("v2.1.0", "2.0.9", True),
        ("v2.0.0", "2.0.0", False),
        ("v1.9.0", "2.0.0", False),
        ("v2.1.0-rc.1", "2.0.0", False),  # pre-releases are never offered
        ("v2.0.0", "2.0.0-rc.1", True),
        ("nonsense", "2.0.0", False),
    ],
)
def test_is_newer(candidate: str, current: str, newer: bool) -> None:
    assert is_newer(candidate, current) is newer
