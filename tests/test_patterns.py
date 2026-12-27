from __future__ import annotations

import pytest

from music_tag_editor.core.patterns import (
    FILENAME_PRESETS,
    FOLDER_PRESETS,
    PARSE_PRESETS,
    TemplateError,
    first_artist,
    make_filename,
    parse_filename,
    parse_template,
    render,
    render_folders,
    sanitize_component,
    template_fields,
    track_values,
)
from music_tag_editor.core.track import Field, Track

VALUES = {
    "title": "Blinding Lights",
    "artist": "The Weeknd feat. Someone",
    "first_artist": "The Weeknd",
    "album": "After Hours",
    "albumartist": "",
    "track": "3",
    "disc": "",
    "year": "2020",
}


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("{title}", "Blinding Lights"),
        ("{title}[ - {first_artist}]", "Blinding Lights - The Weeknd"),
        ("{title}[ ({first_artist})]", "Blinding Lights (The Weeknd)"),
        ("[{track:02} ]{title}", "03 Blinding Lights"),
        ("[{disc}-][{track:02} ]{title}", "03 Blinding Lights"),
        ("{title}[ - {albumartist}]", "Blinding Lights"),
        ("{albumartist|first_artist} - {title}", "The Weeknd - Blinding Lights"),
        ("{albumartist|Unknown Artist}", "Unknown Artist"),
        (r"\[{year}\] {album}", "[2020] After Hours"),
    ],
)
def test_render(template: str, expected: str) -> None:
    result = render(template, VALUES)
    assert result.text == expected
    assert result.ok


def test_render_reports_missing_required_fields() -> None:
    result = render("{albumartist} - {title}", VALUES)
    assert result.missing == ("albumartist",)
    assert not result.ok


def test_every_preset_parses() -> None:
    for _, template in FILENAME_PRESETS + FOLDER_PRESETS:
        parse_template(template)
    for _, template in PARSE_PRESETS:
        parse_template(template, for_parsing=True)


@pytest.mark.parametrize(
    "template", ["{title", "title}", "[{title}", "{title}]", "{}", "{nope}", "{title|}x}"]
)
def test_template_errors(template: str) -> None:
    with pytest.raises(TemplateError):
        render(template, VALUES)


def test_template_fields() -> None:
    assert template_fields("[{track:02} ]{title|filename} - {albumartist|artist}") == [
        "track",
        "title",
        "filename",
        "albumartist",
        "artist",
    ]


def test_render_folders_keeps_slashes_in_values_inside_one_folder() -> None:
    values = {"albumartist": "AC/DC", "album": "Back in Black", "year": ""}
    parts, missing = render_folders("{albumartist}/[{year} - ]{album}", values)
    assert parts == ["AC-DC", "Back in Black"]
    assert missing == ()


def test_render_folders_fallback_and_empty_template() -> None:
    parts, missing = render_folders("{albumartist|first_artist|Unknown Artist}", {})
    assert (parts, missing) == (["Unknown Artist"], ())
    assert render_folders("", VALUES) == ([], ())


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Arijit Singh & Harshdeep Kaur", "Arijit Singh"),
        ("Archit & Smit,Nikhil D'Souza", "Archit"),
        ("A feat. B", "A"),
        ("A ft B", "A"),
        ("A featuring B", "A"),
        ("Daft Punk", "Daft Punk"),  # v1 split "ft" inside words: "Da" + "Punk"
        ("Loft Society", "Loft Society"),
        ("Artist", "Artist"),
    ],
)
def test_first_artist(value: str, expected: str) -> None:
    assert first_artist(value) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ('What: "Is" <This>?', "What Is This"),
        ("AC/DC", "AC-DC"),
        ("back\\slash", "back-slash"),
        ("  lots   of   space  ", "lots of space"),
        ("...Ready For It?", "Ready For It"),
        ("trailing dots...", "trailing dots"),
        ("CON", "CON_"),
        ("com1.mp3", "com1.mp3_"),
        ("tab\there", "tab here"),
        ("e\u0301", "\u00e9"),  # NFD -> NFC
    ],
)
def test_sanitize_component(name: str, expected: str) -> None:
    assert sanitize_component(name) == expected


def test_sanitize_with_replacement() -> None:
    assert sanitize_component("a?b*c", replacement="_") == "a_b_c"


def test_make_filename_limits_bytes_and_keeps_extension() -> None:
    name = make_filename("é" * 300, "flac")
    assert name.endswith(".flac")
    assert len(name.encode("utf-8")) <= 255
    assert make_filename("???", ".mp3") == ""


@pytest.mark.parametrize(
    ("template", "stem", "expected"),
    [
        (
            "{track} - {artist} - {title}",
            "01 - Daft Punk - One More Time",
            {Field.TRACK: "1", Field.ARTIST: "Daft Punk", Field.TITLE: "One More Time"},
        ),
        ("{artist} - {title}", "A - B - C", {Field.ARTIST: "A", Field.TITLE: "B - C"}),
        ("{track}. {title}", "7. Seven", {Field.TRACK: "7", Field.TITLE: "Seven"}),
        ("{ignore} - {title}", "junk - Song", {Field.TITLE: "Song"}),
        ("{year} {album}", "1999 Album Name", {Field.DATE: "1999", Field.ALBUM: "Album Name"}),
    ],
)
def test_parse_filename(template: str, stem: str, expected: dict) -> None:
    assert parse_filename(template, stem) == expected


def test_parse_filename_no_match() -> None:
    assert parse_filename("{track} - {title}", "No number here") is None


@pytest.mark.parametrize(
    "template", ["{title} - {title}", "[{track} ]{title}", "{albumartist|artist}", "just text"]
)
def test_parse_filename_template_errors(template: str) -> None:
    with pytest.raises(TemplateError):
        parse_filename(template, "anything")


def test_track_values() -> None:
    track = Track(
        path="/music/old name.mp3",
        format="MP3",
        tags={
            Field.TITLE: "T",
            Field.ARTIST: "A & B",
            Field.TRACK: "3",
            Field.DATE: "2017-10-06",
        },
    )
    values = track_values(track)
    assert values["first_artist"] == "A"
    assert values["year"] == "2017"
    assert values["date"] == "2017-10-06"
    assert values["filename"] == "old name"
    assert values["format"] == "MP3"
