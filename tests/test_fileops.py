from __future__ import annotations

import os
from pathlib import Path

import pytest

from music_tag_editor.core.fileops import (
    CASE_INSENSITIVE_FS,
    ConflictPolicy,
    Journal,
    OpKind,
    Status,
    execute,
    plan,
    undo,
)


def touch(path: Path, content: bytes = b"x") -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return str(path)


def test_plan_statuses(tmp_path: Path) -> None:
    a = touch(tmp_path / "a.mp3")
    b = touch(tmp_path / "b.mp3")
    c = touch(tmp_path / "c.mp3")
    ops = plan(
        [
            (a, a),  # unchanged
            (b, str(tmp_path / "a.mp3")),  # destination exists
            (c, str(tmp_path / "new.mp3")),  # fine
            (str(tmp_path / "gone.mp3"), str(tmp_path / "x.mp3")),  # source missing
        ]
    )
    assert [op.status for op in ops] == [
        Status.UNCHANGED,
        Status.CONFLICT,
        Status.READY,
        Status.ERROR,
    ]


def test_plan_detects_collisions_within_the_batch(tmp_path: Path) -> None:
    a = touch(tmp_path / "a.mp3")
    b = touch(tmp_path / "b.mp3")
    dst = str(tmp_path / "out" / "same.mp3")
    ops = plan([(a, dst), (b, dst)])
    assert [op.status for op in ops] == [Status.READY, Status.CONFLICT]

    numbered = plan([(a, dst), (b, dst)], policy=ConflictPolicy.NUMBER)
    assert [op.status for op in numbered] == [Status.READY, Status.READY]
    assert numbered[1].dst == str(tmp_path / "out" / "same (1).mp3")


def test_number_policy_skips_existing_numbers(tmp_path: Path) -> None:
    a = touch(tmp_path / "src" / "song.mp3")
    touch(tmp_path / "dst" / "song.mp3")
    touch(tmp_path / "dst" / "song (1).mp3")
    (op,) = plan([(a, str(tmp_path / "dst" / "song.mp3"))], policy=ConflictPolicy.NUMBER)
    assert op.dst.endswith("song (2).mp3")


def test_execute_move_and_copy_create_folders_and_never_overwrite(tmp_path: Path) -> None:
    a = touch(tmp_path / "a.mp3", b"A")
    b = touch(tmp_path / "b.mp3", b"B")
    move_dst = tmp_path / "deep" / "er" / "a.mp3"
    copy_dst = tmp_path / "copies" / "b.mp3"
    ops = plan([(a, str(move_dst))]) + plan([(b, str(copy_dst))], OpKind.COPY)

    touch(copy_dst, b"someone else's file")  # appears after planning
    result = execute(ops, title="test")
    assert move_dst.read_bytes() == b"A" and not os.path.exists(a)
    assert copy_dst.read_bytes() == b"someone else's file"  # untouched
    assert [op.status for op in ops] == [Status.DONE, Status.ERROR]
    assert result.moved_pairs == [(a, str(move_dst))]
    assert result.entry is not None and result.entry.count == 1


def test_undo_restores_moves_and_removes_unmodified_copies(tmp_path: Path) -> None:
    a = touch(tmp_path / "lib" / "a.mp3", b"A")
    b = touch(tmp_path / "lib" / "b.mp3", b"B")
    c = touch(tmp_path / "lib" / "c.mp3", b"C")
    journal = Journal(tmp_path / "journal.jsonl")
    ops = plan([(a, str(tmp_path / "out" / "x" / "a.mp3"))])
    ops += plan(
        [(b, str(tmp_path / "out" / "b.mp3")), (c, str(tmp_path / "out" / "c.mp3"))], OpKind.COPY
    )
    execute(ops, title="Organize", journal=journal)
    (tmp_path / "out" / "c.mp3").write_bytes(b"edited copy")

    entry = Journal(tmp_path / "journal.jsonl").last_undoable()  # survives a restart
    assert entry is not None and entry.title == "Organize"
    result = undo(entry)
    assert (tmp_path / "lib" / "a.mp3").read_bytes() == b"A"
    assert not (tmp_path / "out" / "b.mp3").exists()
    assert (tmp_path / "out" / "c.mp3").exists()  # modified copy is kept
    assert len(result.skipped) == 1
    assert not (tmp_path / "out" / "x").exists()  # created folder removed again
    journal.mark_undone(entry.id)
    assert Journal(tmp_path / "journal.jsonl").last_undoable() is None


def test_remove_empty_source_dirs_only_inside_roots(tmp_path: Path) -> None:
    root = tmp_path / "library"
    src = touch(root / "Artist" / "Album" / "song.mp3")
    outside_empty = tmp_path / "outside-empty"
    outside_empty.mkdir()
    ops = plan([(src, str(tmp_path / "dest" / "song.mp3"))])
    execute(ops, title="Move", remove_empty_source_dirs=True, cleanup_roots=[str(root)])
    assert not (root / "Artist").exists()
    assert root.exists()  # the root itself is never removed
    assert outside_empty.exists()


def test_no_cleanup_without_roots(tmp_path: Path) -> None:
    src = touch(tmp_path / "a" / "song.mp3")
    execute(
        plan([(src, str(tmp_path / "b" / "song.mp3"))]), title="Move", remove_empty_source_dirs=True
    )
    assert (tmp_path / "a").exists()


@pytest.mark.skipif(not CASE_INSENSITIVE_FS, reason="case-insensitive file systems only")
def test_case_only_rename(tmp_path: Path) -> None:
    src = touch(tmp_path / "song.mp3")
    dst = str(tmp_path / "Song.mp3")
    (op,) = plan([(src, dst)])
    assert op.status is Status.READY
    result = execute([op], title="Rename")
    assert result.done
    assert os.listdir(tmp_path) == ["Song.mp3"]
    assert result.entry is not None
    undo(result.entry)
    assert os.listdir(tmp_path) == ["song.mp3"]


def test_journal_keeps_only_recent_entries(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "j.jsonl", max_entries=3)
    for i in range(5):
        src = touch(tmp_path / f"{i}.mp3")
        execute(plan([(src, str(tmp_path / f"moved{i}.mp3"))]), title=f"op {i}", journal=journal)
    assert [e.title for e in Journal(tmp_path / "j.jsonl").entries()] == ["op 2", "op 3", "op 4"]


def test_journal_tolerates_a_truncated_line(tmp_path: Path) -> None:
    path = tmp_path / "j.jsonl"
    path.write_text('{"title": "ok", "ops": []}\n{"title": "trunc', encoding="utf-8")
    assert [e.title for e in Journal(path).entries()] == ["ok"]
