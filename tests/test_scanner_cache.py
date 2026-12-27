from __future__ import annotations

import os
import shutil
import sqlite3
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from music_tag_editor.core.cache import TrackCache
from music_tag_editor.core.scanner import Scanner, discover
from music_tag_editor.core.tags import write_changes
from music_tag_editor.core.track import Field, Track

from .conftest import AUDIO_FIXTURES, FIXTURES


@pytest.fixture
def library(tmp_path: Path) -> Path:
    root = tmp_path / "Music"
    for i, name in enumerate(AUDIO_FIXTURES):
        target = root / f"Artist {i % 3}" / f"Album {i % 2}" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / name, target)
    # Noise the scanner must ignore.
    (root / "cover.jpg").write_bytes(b"jpeg")
    (root / "._silence.mp3").write_bytes(b"AppleDouble junk")
    (root / ".hidden").mkdir()
    shutil.copyfile(FIXTURES / "silence.mp3", root / ".hidden" / "secret.mp3")
    (root / "@eaDir").mkdir()
    shutil.copyfile(FIXTURES / "silence.mp3", root / "@eaDir" / "thumb.mp3")
    (root / "UPPER.MP3").write_bytes((FIXTURES / "silence.mp3").read_bytes())
    return root


@pytest.fixture
def make_cache(tmp_path: Path) -> Iterator[Callable[..., TrackCache]]:
    """Caches created through this fixture are closed after the test."""
    caches: list[TrackCache] = []

    def make(name: str = "cache.sqlite") -> TrackCache:
        cache = TrackCache(tmp_path / name)
        caches.append(cache)
        return cache

    yield make
    for cache in caches:
        cache.close()


def scan_all(scanner: Scanner, roots: list[str], **kwargs: object) -> tuple[list[Track], object]:
    tracks: list[Track] = []
    stats = scanner.scan(roots, tracks.extend, **kwargs)  # type: ignore[arg-type]
    return tracks, stats


def test_discover_filters_and_dedupes(library: Path) -> None:
    roots = [str(library), str(library / "Artist 0"), str(library / "UPPER.MP3")]
    found = [os.path.relpath(p, library) for p, _ in discover(roots)]
    assert len(found) == len(set(found)) == len(AUDIO_FIXTURES) + 1
    assert "UPPER.MP3" in found  # extensions are case-insensitive
    assert not any(part.startswith(".") or "@eaDir" in part for part in found)


def test_discover_survives_symlink_loops(tmp_path: Path) -> None:
    root = tmp_path / "lib"
    (root / "sub").mkdir(parents=True)
    shutil.copyfile(FIXTURES / "silence.mp3", root / "sub" / "a.mp3")
    try:
        os.symlink(root, root / "sub" / "loop", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    assert len(list(discover([str(root)]))) == 1


def test_scan_reads_everything_then_uses_the_cache(
    library: Path, make_cache: Callable[..., TrackCache]
) -> None:
    cache = make_cache()
    scanner = Scanner(cache, max_workers=4)
    progress: list[tuple[int, int]] = []
    tracks, stats = scan_all(
        scanner, [str(library)], on_progress=lambda d, t: progress.append((d, t))
    )
    total = len(AUDIO_FIXTURES) + 1
    assert stats.total == total and stats.read == total and stats.cached == 0
    assert len(tracks) == total and all(t.error is None for t in tracks)
    assert progress[-1] == (total, total)

    tracks2, stats2 = scan_all(Scanner(make_cache()), [str(library)])
    assert stats2.cached == total and stats2.read == 0
    assert {t.path: t.tags for t in tracks2} == {t.path: t.tags for t in tracks}


def test_cache_invalidates_changed_files_and_prunes_deleted(
    library: Path, make_cache: Callable[..., TrackCache]
) -> None:
    scanner = Scanner(make_cache())
    tracks, _ = scan_all(scanner, [str(library)])
    changed = next(t.path for t in tracks if t.path.endswith(".flac"))
    deleted = next(t.path for t in tracks if t.path.endswith(".ogg"))
    write_changes(changed, {Field.TITLE: "Changed"})
    os.remove(deleted)

    tracks, stats = scan_all(scanner, [str(library)])
    assert stats.read == 1
    assert next(t for t in tracks if t.path == changed).tag(Field.TITLE) == "Changed"
    assert deleted not in scanner.cache.load_all()  # type: ignore[union-attr]


def test_unavailable_root_keeps_its_cache(
    library: Path, tmp_path: Path, make_cache: Callable[..., TrackCache]
) -> None:
    cache = make_cache()
    scan_all(Scanner(cache), [str(library)])
    before = len(cache.load_all())
    moved = tmp_path / "unplugged"
    library.rename(moved)
    scan_all(Scanner(cache), [str(library)])
    assert len(cache.load_all()) == before


def test_unreadable_files_are_reported_and_cached(
    tmp_path: Path, make_cache: Callable[..., TrackCache]
) -> None:
    root = tmp_path / "lib"
    root.mkdir()
    (root / "broken.flac").write_bytes(b"\x00" * 64)
    cache = make_cache("c.sqlite")
    tracks, stats = scan_all(Scanner(cache), [str(root)])
    assert stats.errors == 1 and tracks[0].error
    _, stats = scan_all(Scanner(cache), [str(root)])
    assert stats.cached == 1 and stats.errors == 1


def test_cancel_stops_the_scan(library: Path) -> None:
    cancel = threading.Event()
    cancel.set()
    tracks, stats = scan_all(Scanner(), [str(library)], cancel=cancel)
    assert stats.cancelled  # type: ignore[attr-defined]
    assert tracks == []


def test_cache_follows_moves_and_copies(
    copy_fixture: Callable[..., str], make_cache: Callable[..., TrackCache]
) -> None:
    from music_tag_editor.core.tags import read_track

    path = copy_fixture("silence.mp3")
    cache = make_cache()
    cache.put_many([read_track(path)])
    cache.move_many([(path, path + ".moved")])
    cache.copy_many([(path + ".moved", path + ".copy")])
    assert set(cache.load_all()) == {path + ".moved", path + ".copy"}


def test_corrupt_or_old_cache_is_rebuilt(tmp_path: Path) -> None:
    db = tmp_path / "cache.sqlite"
    db.write_bytes(b"this is not a database" * 100)
    cache = TrackCache(db)
    cache.put_many([Track(path="/x.mp3", size=1, mtime_ns=1, tags={Field.TITLE: "t"})])
    assert cache.get("/x.mp3", 1, 1) is not None
    assert cache.get("/x.mp3", 2, 1) is None
    cache.close()

    conn = sqlite3.connect(db)
    conn.execute("PRAGMA user_version = 999")
    conn.commit()
    conn.close()
    with TrackCache(db) as fresh:
        assert fresh.load_all() == {}  # schema mismatch -> fresh cache


def test_merge_roots_drops_overlaps(tmp_path: Path) -> None:
    from music_tag_editor.core.scanner import is_under, merge_roots

    music, rock, jazz = tmp_path / "Music", tmp_path / "Music" / "Rock", tmp_path / "Jazz"
    single = tmp_path / "Music" / "Rock" / "song.mp3"
    assert merge_roots([str(rock)], [str(single)]) == [str(rock)]
    assert merge_roots([str(rock), str(jazz)], [str(music)]) == [str(jazz), str(music)]
    assert merge_roots([], [str(music), str(music)]) == [str(music)]
    # A sibling sharing a name prefix is not "inside".
    assert merge_roots([str(music)], [str(tmp_path / "Music2")]) == [
        str(music),
        str(tmp_path / "Music2"),
    ]
    assert is_under(str(single), [str(music)])
    assert is_under(str(music), [str(music)])
    assert not is_under(str(tmp_path / "Music2" / "a.mp3"), [str(music)])
