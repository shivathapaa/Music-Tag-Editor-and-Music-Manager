"""``--self-test FOLDER --report FILE``: prove that a (frozen) build works on this machine.

Windowed builds have no console, so results go to a report file and the exit code. Checks:
the main window, scanning the sample files, a tag and artwork round-trip on copies, image
and TLS support, and that the media backend can load audio.
"""

from __future__ import annotations

import os
import platform
import shutil
import sys
import tempfile
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import APP_NAME, __version__


@dataclass(slots=True)
class Check:
    name: str
    ok: bool
    detail: str


def _wait(condition: Callable[[], bool], timeout: float) -> bool:
    from PySide6.QtWidgets import QApplication

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def run_self_test(fixtures: str, report: str | None) -> int:
    from PySide6.QtCore import QUrl, qVersion
    from PySide6.QtGui import QColor, QImage, QImageReader
    from PySide6.QtMultimedia import QMediaPlayer
    from PySide6.QtNetwork import QSslSocket

    from .core.formats import is_audio_file
    from .core.tags import read_art, read_track, write_changes
    from .core.track import Field
    from .settings import Settings
    from .ui.artwork import encode_image
    from .ui.main_window import MainWindow

    checks: list[Check] = []
    work = Path(tempfile.mkdtemp(prefix="mte-selftest-files-"))

    def check(name: str, fn: Callable[[], str]) -> None:
        try:
            checks.append(Check(name, True, fn()))
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
            checks.append(Check(name, False, detail))

    source = Path(fixtures)
    # Same rule as the scanner: dot-files (such as macOS "._" AppleDouble files) are skipped.
    samples = sorted(
        p
        for p in source.iterdir()
        if p.is_file() and is_audio_file(p.name) and not p.name.startswith(".")
    )

    def copy_samples() -> str:
        if not samples:
            raise RuntimeError(f"no audio files in {source}")
        library = work / "Library"
        library.mkdir()
        for sample in samples:
            shutil.copyfile(sample, library / sample.name)
        return f"{len(samples)} files"

    check("sample files", copy_samples)
    window: MainWindow | None = None

    def open_window() -> str:
        nonlocal window
        window = MainWindow(Settings())
        window.show()
        if not _wait(window.isVisible, 10):
            raise RuntimeError("the window did not appear")
        return f"{window.width()}×{window.height()}"

    check("main window", open_window)

    def scan() -> str:
        assert window is not None
        window.library.open([str(work / "Library")])
        if not _wait(lambda: not window.library.is_scanning(), 60):
            raise RuntimeError("scanning did not finish")
        tracks = window.model.all_tracks()
        bad = [f"{t.filename}: {t.error}" for t in tracks if t.error]
        if len(tracks) != len(samples) or bad:
            raise RuntimeError(f"read {len(tracks)} of {len(samples)}; errors: {bad}")
        return f"{len(tracks)} tracks"

    if window is not None:
        check("library scan", scan)

    def tags_round_trip() -> str:
        image = QImage(64, 64, QImage.Format.Format_ARGB32)
        image.fill(QColor(30, 120, 200, 200))  # translucent, so it is stored as PNG
        png = encode_image(image)
        done = []
        for sample in samples:
            path = str(work / "Library" / sample.name)
            changes: dict[Field, str | None] = {
                Field.TITLE: "Self-test ✓ Ünïcödé",
                Field.ARTIST: "Music Tag Editor",
                Field.TRACK: "3",
                Field.TRACKTOTAL: "12",
                Field.DATE: "2024-05-17",
            }
            write_changes(path, changes, art=png)
            track = read_track(path)
            if track.error:
                raise RuntimeError(f"{sample.name}: {track.error}")
            for field, value in changes.items():
                if track.tag(field) != value:
                    raise RuntimeError(f"{sample.name}: {field} is {track.tag(field)!r}")
            if read_art(path) != png:
                raise RuntimeError(f"{sample.name}: artwork differs")
            done.append(sample.suffix.lstrip("."))
        return ", ".join(done)

    check("tags and artwork", tags_round_trip)

    def images() -> str:
        formats = {bytes(f.data()).decode() for f in QImageReader.supportedImageFormats()}
        missing = {"jpeg", "png"} - formats
        if missing:
            raise RuntimeError(f"missing image plugins: {sorted(missing)}")
        return ", ".join(sorted(formats))

    check("image formats", images)

    def tls() -> str:
        if not QSslSocket.supportsSsl():
            raise RuntimeError("no TLS backend (update checks would fail)")
        return f"{QSslSocket.activeBackend()} · {QSslSocket.sslLibraryVersionString()}"

    check("TLS", tls)

    def media() -> str:
        player = QMediaPlayer()
        loaded = []
        ok_states = (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia)

        def settled() -> bool:
            return player.mediaStatus() in ok_states or player.error() != QMediaPlayer.Error.NoError

        for sample in samples:
            if sample.suffix.lower() not in (".mp3", ".flac", ".m4a", ".ogg"):
                continue
            player.setSource(QUrl.fromLocalFile(str(sample)))
            if not _wait(settled, 15):
                raise RuntimeError(f"{sample.name}: still {player.mediaStatus().name}")
            if player.error() != QMediaPlayer.Error.NoError:
                raise RuntimeError(f"{sample.name}: {player.errorString()}")
            loaded.append(sample.suffix.lstrip("."))
        player.setSource(QUrl())
        if not loaded:
            raise RuntimeError("no playable samples")
        return "loaded " + ", ".join(loaded)

    check("audio playback backend", media)

    if window is not None:
        window.library.shutdown()
        window.hide()
        window.deleteLater()
    shutil.rmtree(work, ignore_errors=True)

    passed = all(c.ok for c in checks)
    lines = [
        f"{APP_NAME} {__version__} self-test: {'PASSED' if passed else 'FAILED'}",
        f"Python {platform.python_version()} · Qt {qVersion()} · "
        f"{platform.system()} {platform.release()} {platform.machine()}",
        f"frozen: {getattr(sys, 'frozen', False)} · executable: {sys.executable}",
        f"QT_QPA_PLATFORM={os.environ.get('QT_QPA_PLATFORM', '')}",
        "",
    ]
    for c in checks:
        lines.append(f"[{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    text = "\n".join(lines) + "\n"
    if report:
        Path(report).write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        print(text)
    return 0 if passed else 1
