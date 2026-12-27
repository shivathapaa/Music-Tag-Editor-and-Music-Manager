"""Shared fixtures. Audio fixtures are tiny silent files made by scripts/make_fixtures.sh.

Every test runs against a throw-away profile (``MUSIC_TAG_EDITOR_HOME``). Tests marked ``ui`` also
get a sandbox: a modal dialog fails the test instead of blocking it, nothing reaches the real
Trash, the network, the speakers or other programs, and no background task outlives the test.
"""

from __future__ import annotations

import os
import shutil
import struct
import sys
import zlib
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from music_tag_editor.core.tags import write_changes
from music_tag_editor.core.track import Field

if TYPE_CHECKING:
    from pytestqt.qtbot import QtBot

    from music_tag_editor.settings import Settings
    from music_tag_editor.ui.main_window import MainWindow

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

#: ``music_tag_editor.paths.HOME_ENV`` (not imported here: that module pulls in Qt).
HOME_ENV = "MUSIC_TAG_EDITOR_HOME"

FIXTURES = Path(__file__).parent / "fixtures"

#: Every fixture file, one per supported container/codec.
AUDIO_FIXTURES = sorted(p.name for p in FIXTURES.iterdir() if p.name.startswith("silence"))

#: A 4x4 red JPEG.
JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010101006400640000ffdb00430006040506050406060506070706080a100a0a0909"
    "0a140e0f0c1017141818171416161a1d251f1a1b231c1616202c20232627292a29191f2d302d283025282928ff"
    "db0043010707070a080a130a0a13281a161a2828282828282828282828282828282828282828282828282828"
    "282828282828282828282828282828282828282828ffc00011080004000403012200021101031101ffc4001f00"
    "00010501010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504"
    "040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a"
    "161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768696a7374"
    "75767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4"
    "c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffc4001f010003010101"
    "0101010101010000000000000102030405060708090a0bffc400b511000201020404030407050404000102770001"
    "02031104052131061241510761711322328108144291a1b1c109233352f0156272d10a162434e125f1171819"
    "1a262728292a35363738393a434445464748494a535455565758595a636465666768696a737475767778797a"
    "82838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9"
    "cad2d3d4d5d6d7d8d9dae2e3e4e5e6e7e8e9eaf2f3f4f5f6f7f8f9faffda000c03010002110311003f00e0a8a2"
    "8af10fd80fffd9"
)


def make_png(width: int = 2, height: int = 2, rgb: tuple[int, int, int] = (0, 128, 255)) -> bytes:
    """A valid, uncompressed-ish PNG without any image library."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def jpeg() -> bytes:
    return JPEG


@pytest.fixture
def png() -> bytes:
    return make_png()


@pytest.fixture
def copy_fixture(tmp_path: Path) -> Callable[..., str]:
    """Copy a fixture into the temp dir (optionally under another name/sub-folder)."""

    def _copy(name: str, dest: str | None = None) -> str:
        target = tmp_path / (dest or name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / name, target)
        return str(target)

    return _copy


# ------------------------------------------------------------------------ isolation
@pytest.fixture(autouse=True)
def app_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    """The profile folder (settings, library cache, journal) for this test only."""
    home = tmp_path_factory.mktemp("profile")
    monkeypatch.setenv(HOME_ENV, str(home))
    _forget_resolved_home()
    yield home
    _forget_resolved_home()


def _forget_resolved_home() -> None:
    # paths._override() is functools.cache'd: a folder resolved earlier would otherwise stick.
    module = sys.modules.get("music_tag_editor.paths")
    if module is not None:
        module._override.cache_clear()


class UnexpectedDialogError(AssertionError):
    """A modal dialog (or another blocking/outside action) the test did not ask for."""


def _refuse(what: str) -> Callable[..., Any]:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise UnexpectedDialogError(f"unexpected {what}: {args[1:3]!r}")

    return refuse


class FakeTrash:
    """Stands in for ``send2trash``: moves files into a temporary folder and records them."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.trashed: list[str] = []

    def __call__(self, path: str) -> None:
        self.trashed.append(path)
        shutil.move(path, self.folder / f"{len(self.trashed)}-{os.path.basename(path)}")


@pytest.fixture
def trash(tmp_path_factory: pytest.TempPathFactory) -> FakeTrash:
    return FakeTrash(tmp_path_factory.mktemp("trash"))


@pytest.fixture(autouse=True)
def _ui_sandbox(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """For tests marked ``ui``: a QApplication and guards against anything that would block,
    leave the machine (network, Trash, speakers, other programs) or outlive the test."""
    if request.node.get_closest_marker("ui") is None:
        yield
        return
    request.getfixturevalue("qapp")
    from PySide6.QtCore import QThreadPool
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtMultimedia import QMediaPlayer
    from PySide6.QtWidgets import QDialog, QFileDialog, QMenu, QMessageBox

    from music_tag_editor.ui import desktop, main_window
    from music_tag_editor.ui.update_check import UpdateChecker

    for cls in (QDialog, QMessageBox, QMenu):
        monkeypatch.setattr(cls, "exec", _refuse(f"{cls.__name__}.exec()"))
    for name in ("about", "critical", "information", "question", "warning"):
        monkeypatch.setattr(QMessageBox, name, _refuse(f"QMessageBox.{name}()"))
    for name in ("getExistingDirectory", "getOpenFileName", "getOpenFileNames", "getSaveFileName"):
        monkeypatch.setattr(QFileDialog, name, _refuse(f"QFileDialog.{name}()"))
    monkeypatch.setattr(main_window, "send2trash", request.getfixturevalue("trash"))
    monkeypatch.setattr(UpdateChecker, "check", _refuse("update check (network)"))
    monkeypatch.setattr(QMediaPlayer, "play", _refuse("audio playback"))
    monkeypatch.setattr(desktop, "_spawn", _refuse("launch of another program"))
    monkeypatch.setattr(QDesktopServices, "openUrl", _refuse("QDesktopServices.openUrl()"))
    yield
    assert QThreadPool.globalInstance().waitForDone(10_000), "background work outlived the test"


# --------------------------------------------------------------------- the main window
@pytest.fixture
def settings(app_home: Path) -> Settings:
    from music_tag_editor.settings import Settings

    result = Settings(app_home / "settings.ini")
    result.check_updates = False
    return result


@pytest.fixture
def window(qtbot: QtBot, settings: Settings, app_home: Path) -> Iterator[MainWindow]:
    from music_tag_editor.ui.main_window import MainWindow

    win = MainWindow(settings)
    assert win.journal.path is not None
    assert Path(win.journal.path).is_relative_to(app_home)
    win.show()
    yield win
    close_window(qtbot, win)


def wait_idle(qtbot: QtBot, win: MainWindow, timeout: int = 10_000) -> None:
    """Wait for scans, saves, file operations (and the work their results start) to finish."""
    qtbot.waitUntil(lambda: not win.tasks.running(), timeout=timeout)


def close_window(qtbot: QtBot, win: MainWindow) -> None:
    """Close like the user would once background work has settled; it must not hang."""
    wait_idle(qtbot, win)
    if win.editor.is_dirty():
        win.editor.revert()
    if win.isVisible():
        assert win.close(), "the window refused to close"
    assert not win.tasks.running()
    win.deleteLater()


def build_library(root: Path, files: Mapping[str, Mapping[Field, str]]) -> dict[str, str]:
    """Copy a silent fixture (picked by extension) to each relative path and tag it.

    Returns ``{relative path: absolute path}``.
    """
    created: dict[str, str] = {}
    for rel, tags in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / f"silence{target.suffix.lower()}", target)
        if tags:
            write_changes(str(target), dict(tags))
        created[rel] = str(target)
    return created


def open_library(qtbot: QtBot, win: MainWindow, *roots: Path | str) -> None:
    win.library.open([str(r) for r in roots])
    wait_idle(qtbot, win)
