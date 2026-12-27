from __future__ import annotations

import os
from collections.abc import Callable

import mutagen
import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TPE1

from music_tag_editor.core.tags import (
    UNCHANGED,
    TagError,
    image_mime,
    normalize_value,
    parse_date,
    parse_number_pair,
    read_art,
    read_track,
    snapshot,
    write_changes,
)
from music_tag_editor.core.track import Field

from .conftest import AUDIO_FIXTURES

FULL = {
    Field.TITLE: "Tïtle ✓",
    Field.ARTIST: "Artist A",
    Field.ALBUM: "Album",
    Field.ALBUMARTIST: "Album Artist",
    Field.GENRE: "Rock",
    Field.DATE: "2017-10-06",
    Field.TRACK: "3",
    Field.TRACKTOTAL: "12",
    Field.DISC: "1",
    Field.DISCTOTAL: "2",
    Field.COMPOSER: "Composer",
    Field.COMMENT: "A comment\nwith two lines",
    Field.LYRICS: "La la la",
    Field.BPM: "120",
    Field.COMPILATION: "1",
}


@pytest.mark.parametrize("name", AUDIO_FIXTURES)
def test_read_untagged_fixture(name: str, copy_fixture: Callable[..., str]) -> None:
    track = read_track(copy_fixture(name))
    assert track.error is None
    assert track.tags == {}
    assert not track.has_art
    assert track.format
    assert track.duration > 0
    assert track.sample_rate > 0
    assert track.size > 0 and track.mtime_ns > 0


@pytest.mark.parametrize("name", AUDIO_FIXTURES)
def test_full_round_trip_and_removal(
    name: str, copy_fixture: Callable[..., str], jpeg: bytes
) -> None:
    path = copy_fixture(name)
    write_changes(path, FULL, art=jpeg)
    track = read_track(path)
    assert track.tags == FULL
    assert track.has_art
    assert read_art(path) == jpeg

    # Clearing a field removes it; v1 could not do this.
    write_changes(path, {Field.TITLE: "", Field.COMMENT: None, Field.DATE: "", Field.BPM: ""})
    track = read_track(path)
    for removed in (Field.TITLE, Field.COMMENT, Field.DATE, Field.BPM):
        assert removed not in track.tags
    assert track.tag(Field.ARTIST) == "Artist A"

    write_changes(path, {}, art=None)
    assert not read_track(path).has_art
    assert read_art(path) is None


@pytest.mark.parametrize("name", ["silence.mp3", "silence.flac", "silence.m4a", "silence.ogg"])
def test_add_art_to_file_without_art_and_replace(
    name: str, copy_fixture: Callable[..., str], jpeg: bytes, png: bytes
) -> None:
    path = copy_fixture(name)
    write_changes(path, {}, art=png)  # v1 raised IndexError here
    assert read_art(path) == png
    write_changes(path, {}, art=jpeg)
    assert read_art(path) == jpeg


def test_partial_dates(copy_fixture: Callable[..., str]) -> None:
    path = copy_fixture("silence.flac")
    write_changes(path, {Field.DATE: "2017-10-06"})
    write_changes(path, {Field.DATE: "2019"})
    assert read_track(path).tag(Field.DATE) == "2019"
    write_changes(path, {Field.DATE: "2020/3"})
    assert read_track(path).tag(Field.DATE) == "2020-03"


def test_track_with_total_in_one_field(copy_fixture: Callable[..., str]) -> None:
    path = copy_fixture("silence.mp3")
    write_changes(path, {Field.TRACK: "4/10"})
    track = read_track(path)
    assert (track.tag(Field.TRACK), track.tag(Field.TRACKTOTAL)) == ("4", "10")
    # An explicit total wins over the one typed in the track field.
    write_changes(path, {Field.TRACK: "5/11", Field.TRACKTOTAL: "20"})
    track = read_track(path)
    assert (track.tag(Field.TRACK), track.tag(Field.TRACKTOTAL)) == ("5", "20")


def test_vorbis_total_written_as_pair_by_other_taggers(copy_fixture: Callable[..., str]) -> None:
    path = copy_fixture("silence.flac")
    f = FLAC(path)
    f["TRACKNUMBER"] = ["3/12"]
    f.save()
    track = read_track(path)
    assert (track.tag(Field.TRACK), track.tag(Field.TRACKTOTAL)) == ("3", "12")


def test_multiple_values_are_shown_and_survive_unrelated_edits(
    copy_fixture: Callable[..., str],
) -> None:
    path = copy_fixture("silence.mp3")
    tags = ID3()
    tags.add(TPE1(encoding=3, text=["Alpha", "Beta"]))
    tags.save(path, v2_version=4)
    assert read_track(path).tag(Field.ARTIST) == "Alpha; Beta"
    write_changes(path, {Field.TITLE: "Only the title"}, id3v23=False)
    assert ID3(path).getall("TPE1")[0].text == ["Alpha", "Beta"]


@pytest.mark.parametrize(("id3v23", "expected"), [(True, (2, 3, 0)), (False, (2, 4, 0))])
def test_id3_version(copy_fixture: Callable[..., str], id3v23: bool, expected: tuple) -> None:
    path = copy_fixture("silence.mp3")
    write_changes(path, {Field.TITLE: "Version"}, id3v23=id3v23)
    assert mutagen.File(path).tags.version == expected


def test_preserve_modification_time(copy_fixture: Callable[..., str]) -> None:
    path = copy_fixture("silence.ogg")
    os.utime(path, ns=(1_600_000_000_000_000_000, 1_600_000_000_000_000_000))
    write_changes(path, {Field.TITLE: "Keep my mtime"}, preserve_mtime=True)
    assert os.stat(path).st_mtime_ns == 1_600_000_000_000_000_000
    write_changes(path, {Field.TITLE: "Touch it"})
    assert os.stat(path).st_mtime_ns != 1_600_000_000_000_000_000


def test_invalid_values_never_touch_the_file(copy_fixture: Callable[..., str]) -> None:
    path = copy_fixture("silence.mp3")
    before = os.stat(path).st_mtime_ns
    with pytest.raises(ValueError):
        write_changes(path, {Field.TITLE: "ok", Field.DATE: "2017-13-01"})
    with pytest.raises(ValueError):
        write_changes(path, {}, art=b"GIF89a not supported")
    assert os.stat(path).st_mtime_ns == before
    assert read_track(path).tags == {}


def test_no_changes_is_a_no_op(copy_fixture: Callable[..., str]) -> None:
    path = copy_fixture("silence.mp3")
    before = os.stat(path).st_mtime_ns
    write_changes(path, {}, art=UNCHANGED)
    assert os.stat(path).st_mtime_ns == before


def test_unreadable_file_is_flagged_not_raised(tmp_path) -> None:
    path = tmp_path / "broken.mp3"
    path.write_bytes(b"definitely not audio" * 20)
    track = read_track(str(path))
    assert track.error
    assert str(path) not in track.error  # message is short, without the path
    with pytest.raises(TagError):
        write_changes(str(path), {Field.TITLE: "x"})
    with pytest.raises(TagError):
        read_art(str(path))
    with pytest.raises(TagError):
        snapshot(str(path), [Field.TITLE])


def test_snapshot(copy_fixture: Callable[..., str]) -> None:
    path = copy_fixture("silence.flac")
    write_changes(path, {Field.TITLE: "T", Field.TRACK: "2"})
    assert snapshot(path, [Field.TITLE, Field.TRACK, Field.ALBUM]) == {
        Field.TITLE: "T",
        Field.TRACK: "2",
        Field.ALBUM: "",
    }


# ------------------------------------------------------------------------- validation
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2017", (2017, None, None)),
        ("2017-10", (2017, 10, None)),
        ("2017-10-06", (2017, 10, 6)),
        ("2017/10/6", (2017, 10, 6)),
        ("2017.1.2", (2017, 1, 2)),
        ("2017-10-06T12:00:00Z", (2017, 10, 6)),
        ("2024-02-29", (2024, 2, 29)),
    ],
)
def test_parse_date_valid(value: str, expected: tuple) -> None:
    assert parse_date(value) == expected


@pytest.mark.parametrize("value", ["17", "2017-13", "2017-02-30", "2023-02-29", "abcd", "0000"])
def test_parse_date_invalid(value: str) -> None:
    with pytest.raises(ValueError):
        parse_date(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("3", (3, None)),
        ("03", (3, None)),
        ("3/12", (3, 12)),
        (" 3 / 12 ", (3, 12)),
        ("/12", (None, 12)),
    ],
)
def test_parse_number_pair(value: str, expected: tuple) -> None:
    assert parse_number_pair(value) == expected


@pytest.mark.parametrize("value", ["0", "x", "3/x", "10000", "-1"])
def test_parse_number_pair_invalid(value: str) -> None:
    with pytest.raises(ValueError):
        parse_number_pair(value)


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        (Field.TITLE, "  padded  ", "padded"),
        (Field.COMMENT, "line\r\nnext  ", "line\nnext"),
        (Field.TRACK, "07", "7"),
        (Field.TRACK, "7/12", "7/12"),
        (Field.TRACKTOTAL, " 12 ", "12"),
        (Field.BPM, "120.4", "120"),
        (Field.DATE, "2017/1/2", "2017-01-02"),
        (Field.COMPILATION, "Yes", "1"),
        (Field.COMPILATION, "no", ""),
        (Field.DATE, "  ", ""),
    ],
)
def test_normalize_value(field: Field, value: str, expected: str) -> None:
    assert normalize_value(field, value) == expected


@pytest.mark.parametrize(
    ("field", "value"),
    [
        (Field.TRACKTOTAL, "3/12"),
        (Field.BPM, "fast"),
        (Field.BPM, "0"),
        (Field.COMPILATION, "maybe"),
    ],
)
def test_normalize_value_rejects(field: Field, value: str) -> None:
    with pytest.raises(ValueError):
        normalize_value(field, value)


def test_image_mime(jpeg: bytes, png: bytes) -> None:
    assert image_mime(jpeg) == "image/jpeg"
    assert image_mime(png) == "image/png"
    assert image_mime(b"GIF89a") is None
