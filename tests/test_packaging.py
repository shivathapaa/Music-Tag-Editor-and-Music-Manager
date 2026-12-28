"""Packaging settings that must agree with what the app is built from."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SPEC = Path(__file__).resolve().parents[1] / "packaging" / "pyinstaller" / "MusicTagEditor.spec"

#: The Qt libraries the app uses (and the macOS build bundles).
QT_MODULES = ("QtCore", "QtGui", "QtWidgets", "QtMultimedia", "QtNetwork", "QtSvg")


def version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


@pytest.mark.skipif(
    sys.platform != "darwin" or shutil.which("otool") is None, reason="reads macOS libraries"
)
def test_the_mac_app_asks_for_the_macos_its_qt_needs() -> None:
    """On a macOS older than the bundled Qt is built for, macOS should refuse to open the app
    and say why, rather than open an app that may not work.

    PySide6's own binding modules are marked for a newer macOS (26.0) still, but they run on
    macOS 15, where the release builds are tested, so only Qt's own minimum counts.
    """
    from PySide6 import QtCore

    declared = re.search(r'"LSMinimumSystemVersion": "([\d.]+)"', SPEC.read_text("utf-8"))
    assert declared is not None
    lib = Path(QtCore.__file__).parent / "Qt" / "lib"
    needed = []
    for module in QT_MODULES:
        binary = lib / f"{module}.framework" / "Versions" / "A" / module
        commands = subprocess.run(
            ["otool", "-l", str(binary)], capture_output=True, text=True, check=True
        ).stdout
        needed += [version(v) for v in re.findall(r"^\s*minos ([\d.]+)$", commands, re.M)]
    assert needed  # one per architecture, per library
    assert version(declared[1]) >= max(needed)
