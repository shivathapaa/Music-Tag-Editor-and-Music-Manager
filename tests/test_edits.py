from __future__ import annotations

import os
from collections.abc import Callable

from music_tag_editor.core import edits
from music_tag_editor.core.edits import EditOptions, FileEdit, apply_edits, undo_edits
from music_tag_editor.core.tags import read_art, read_track, write_changes
from music_tag_editor.core.track import Field

OPTS = EditOptions()


def test_batch_edit_with_rename_and_art_then_undo(
    copy_fixture: Callable[..., str], jpeg: bytes, png: bytes
) -> None:
    a = copy_fixture("silence.mp3", "lib/a.mp3")
    b = copy_fixture("silence.flac", "lib/b.flac")
    write_changes(a, {Field.TITLE: "Old A", Field.ALBUM: "Album"}, art=png)
    write_changes(b, {Field.TITLE: "Old B"})

    result = apply_edits(
        [
            FileEdit(a, {Field.TITLE: "New A", Field.ALBUM: None}, art=jpeg, new_name="New A.mp3"),
            FileEdit(b, {Field.TITLE: "New B", Field.GENRE: "Jazz"}),
        ],
        OPTS,
    )
    assert not result.failures
    new_a = os.path.join(os.path.dirname(a), "New A.mp3")
    assert result.renamed == [(a, new_a)]
    assert not os.path.exists(a)
    assert {t.path: t.tag(Field.TITLE) for t in result.tracks} == {new_a: "New A", b: "New B"}
    assert read_art(new_a) == jpeg
    assert Field.ALBUM not in read_track(new_a).tags

    undone = undo_edits(result.records, OPTS)
    assert not undone.failures
    assert os.path.exists(a) and not os.path.exists(new_a)
    assert read_track(a).tags == {Field.TITLE: "Old A", Field.ALBUM: "Album"}
    assert read_art(a) == png
    assert read_track(b).tags == {Field.TITLE: "Old B"}


def test_rename_conflict_keeps_tags_and_reports(copy_fixture: Callable[..., str]) -> None:
    a = copy_fixture("silence.mp3", "a.mp3")
    copy_fixture("silence.mp3", "taken.mp3")
    result = apply_edits([FileEdit(a, {Field.TITLE: "T"}, new_name="taken.mp3")], OPTS)
    assert read_track(a).tag(Field.TITLE) == "T"
    assert result.renamed == []
    assert len(result.failures) == 1 and "not renamed" in result.failures[0][1]


def test_unreadable_and_invalid_edits_fail_individually(
    copy_fixture: Callable[..., str], tmp_path
) -> None:
    good = copy_fixture("silence.ogg")
    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"nope" * 50)
    result = apply_edits(
        [
            FileEdit(str(broken), {Field.TITLE: "x"}),
            FileEdit(good, {Field.DATE: "not a date"}),
            FileEdit(good, {Field.TITLE: "fine"}),
        ],
        OPTS,
    )
    assert len(result.failures) == 2
    assert read_track(good).tags == {Field.TITLE: "fine"}


def test_art_undo_is_dropped_for_huge_batches(
    copy_fixture: Callable[..., str], jpeg: bytes, monkeypatch
) -> None:
    monkeypatch.setattr(edits, "ART_UNDO_LIMIT", 1)
    paths = [copy_fixture("silence.mp3", f"{i}.mp3") for i in range(2)]
    result = apply_edits([FileEdit(p, art=jpeg) for p in paths], OPTS)
    assert result.art_undo_dropped
    assert all(r.art_before is edits.UNCHANGED for r in result.records)


def test_undo_restores_a_total_typed_into_the_number_field(
    copy_fixture: Callable[..., str],
) -> None:
    with_total = copy_fixture("silence.mp3", "lib/a.mp3")
    without = copy_fixture("silence.flac", "lib/b.flac")
    write_changes(with_total, {Field.TRACK: "3", Field.TRACKTOTAL: "12", Field.DISC: "1/2"})
    write_changes(without, {Field.TRACK: "3"})
    before = {p: read_track(p).tags for p in (with_total, without)}

    # "4/10" in the Track field also sets the total; undo must put the old total back.
    result = apply_edits(
        [
            FileEdit(with_total, {Field.TRACK: "4/10", Field.DISC: "2/3"}),
            FileEdit(without, {Field.TRACK: "4/10"}),
        ],
        OPTS,
    )
    assert not result.failures
    assert read_track(with_total).tag(Field.TRACKTOTAL) == "10"
    assert read_track(with_total).tag(Field.DISCTOTAL) == "3"
    assert read_track(without).tag(Field.TRACKTOTAL) == "10"

    assert not undo_edits(result.records, OPTS).failures
    assert {p: read_track(p).tags for p in (with_total, without)} == before
