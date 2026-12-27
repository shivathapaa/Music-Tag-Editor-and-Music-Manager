from __future__ import annotations

import pytest

from music_tag_editor.core.query import parse_query
from music_tag_editor.core.track import Field, Track, fold

TRACKS = [
    Track(
        "/music/Daft Punk/Random Access Memories/08 Get Lucky.flac",
        format="FLAC",
        duration=369.0,
        bitrate=1_000_000,
        sample_rate=44100,
        has_art=True,
        tags={
            Field.TITLE: "Get Lucky",
            Field.ARTIST: "Daft Punk feat. Pharrell Williams",
            Field.ALBUM: "Random Access Memories",
            Field.GENRE: "Disco",
            Field.DATE: "2013-05-17",
            Field.TRACK: "8",
            Field.BPM: "116",
        },
    ),
    Track(
        "/music/Beyoncé/Lemonade/01 Pray You Catch Me (Live).mp3",
        format="MP3",
        duration=196.0,
        bitrate=320_000,
        sample_rate=48000,
        tags={
            Field.TITLE: "Pray You Catch Me (Live)",
            Field.ARTIST: "Beyoncé",
            Field.ALBUM: "Lemonade",
            Field.GENRE: "R&B",
            Field.DATE: "2016",
            Field.TRACK: "1",
        },
    ),
    Track("/music/Unknown/track03.wav", format="WAV", error="Not an audio file"),
]


def names(query: str) -> list[str]:
    q = parse_query(query)
    return [t.filename for t in TRACKS if q.matches(t)]


def test_fold_is_case_and_accent_insensitive() -> None:
    assert fold("Beyoncé") == "beyonce"
    assert fold("ÆON Straße") == fold("æon strasse")
    assert fold("ＡＢＣ") == "abc"  # full-width compatibility characters


def test_empty_query_matches_everything() -> None:
    assert not parse_query("   ")
    assert len(names("")) == 3


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("lucky", ["08 Get Lucky.flac"]),
        ("LUCKY daft", ["08 Get Lucky.flac"]),  # issue #2: case-insensitive
        ("beyonce", ["01 Pray You Catch Me (Live).mp3"]),  # accent-insensitive
        ('"catch me"', ["01 Pray You Catch Me (Live).mp3"]),
        ('"me catch"', []),
        ("-live", ["08 Get Lucky.flac", "track03.wav"]),
        ("artist:punk", ["08 Get Lucky.flac"]),
        ("album:lucky", []),
        ('artist:"daft punk"', ["08 Get Lucky.flac"]),
        ("-genre:disco", ["01 Pray You Catch Me (Live).mp3", "track03.wav"]),
        ("year:201", ["08 Get Lucky.flac", "01 Pray You Catch Me (Live).mp3"]),
        ("year:>=2014", ["01 Pray You Catch Me (Live).mp3"]),
        ("year:<2014", ["08 Get Lucky.flac"]),
        ("track:1", ["01 Pray You Catch Me (Live).mp3"]),  # numeric equality, not "1" in "18"
        ("bpm:>100", ["08 Get Lucky.flac"]),
        ("bitrate:320", ["01 Pray You Catch Me (Live).mp3"]),
        ("bitrate:>500", ["08 Get Lucky.flac"]),
        ("duration:>5:00", ["08 Get Lucky.flac"]),
        ("duration:<200", ["01 Pray You Catch Me (Live).mp3"]),
        ("samplerate:44.1", ["08 Get Lucky.flac"]),
        ("format:flac", ["08 Get Lucky.flac"]),
        ("ext:mp3", ["01 Pray You Catch Me (Live).mp3"]),
        ("folder:lemonade", ["01 Pray You Catch Me (Live).mp3"]),
        ("file:track03", ["track03.wav"]),
        ("has:art", ["08 Get Lucky.flac"]),
        ("missing:art", ["01 Pray You Catch Me (Live).mp3", "track03.wav"]),
        ("missing:title", ["track03.wav"]),
        ("has:error", ["track03.wav"]),
        ("-has:error -missing:bpm", ["08 Get Lucky.flac"]),
        ("r&b", ["01 Pray You Catch Me (Live).mp3"]),
    ],
)
def test_queries(query: str, expected: list[str]) -> None:
    assert names(query) == expected


def test_unknown_field_prefix_is_plain_text() -> None:
    t = Track("/m/x.mp3", tags={Field.TITLE: "Re:Stacks"})
    assert parse_query("re:stacks").matches(t)
    assert parse_query("Re:Stacks").matches(t)


def test_unfinished_input_does_not_hide_everything() -> None:
    assert len(names("artist:")) == 3
    assert len(names('artist:"')) == 3
    assert names('"get luc') == ["08 Get Lucky.flac"]  # unbalanced quote
    assert names("don't") == []  # apostrophes are ordinary characters
