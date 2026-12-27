"""Talking to the desktop: reveal files in the file manager, open URLs and folders."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

log = logging.getLogger(__name__)


def _child_env() -> dict[str, str]:
    """Environment for launching system programs from a frozen Linux build.

    PyInstaller points ``LD_LIBRARY_PATH`` at the bundled libraries; system programs such as
    ``xdg-open`` must not inherit that.
    """
    env = dict(os.environ)
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
        for key in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "PYTHONHOME", "PYTHONPATH"):
            env.pop(key, None)
    return env


def _spawn(args: list[str]) -> bool:
    try:
        subprocess.Popen(
            args,
            env=_child_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=sys.platform != "win32",
        )
    except OSError as exc:
        log.warning("Could not run %s: %s", args[0], exc)
        return False
    return True


def open_url(url: str) -> None:
    """Open a web page in the user's browser."""
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        if shutil.which("xdg-open") and _spawn(["xdg-open", url]):
            return
    QDesktopServices.openUrl(QUrl(url))


def open_folder(path: str) -> None:
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        if shutil.which("xdg-open") and _spawn(["xdg-open", path]):
            return
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def reveal(path: str) -> None:
    """Show *path* selected in Finder / Explorer / the file manager."""
    if sys.platform == "darwin":
        if _spawn(["open", "-R", path]):
            return
    elif sys.platform == "win32":
        if _spawn(["explorer", f"/select,{os.path.normpath(path)}"]):
            return
    elif shutil.which("dbus-send"):
        # The freedesktop file-manager interface selects the file (Nautilus, Dolphin, ...).
        uri = QUrl.fromLocalFile(path).toString(QUrl.ComponentFormattingOption.FullyEncoded)
        command = [
            "dbus-send",
            "--session",
            "--print-reply",
            "--dest=org.freedesktop.FileManager1",
            "--type=method_call",
            "/org/freedesktop/FileManager1",
            "org.freedesktop.FileManager1.ShowItems",
            f"array:string:{uri}",
            "string:",
        ]
        try:
            done = subprocess.run(
                command, env=_child_env(), capture_output=True, timeout=3, check=False
            )
            if done.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError) as exc:
            log.info("File manager D-Bus call failed: %s", exc)
    open_folder(os.path.dirname(path))
