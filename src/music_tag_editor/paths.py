"""Where the app keeps its settings, library cache, file-operation journal and logs.

* Normal install: the platform's per-user locations (via ``QStandardPaths``).
* Portable mode: a ``portable.txt`` file next to the executable keeps everything in a
  ``UserData`` folder beside it (the Windows portable zip ships with one).
* ``MUSIC_TAG_EDITOR_HOME`` overrides both (used by tests, the self-test and screenshots).
"""

from __future__ import annotations

import os
import sys
from functools import cache
from pathlib import Path

from PySide6.QtCore import QStandardPaths

HOME_ENV = "MUSIC_TAG_EDITOR_HOME"
PORTABLE_MARKER = "portable.txt"


def app_dir() -> Path:
    """Folder of the executable (frozen) or of the package (from source)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


@cache
def _override() -> Path | None:
    if env := os.environ.get(HOME_ENV):
        return Path(env)
    if getattr(sys, "frozen", False) and (app_dir() / PORTABLE_MARKER).is_file():
        candidate = app_dir() / "UserData"
        try:
            candidate.mkdir(exist_ok=True)
            probe = candidate / ".write-test"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            return None  # read-only location (e.g. Program Files): fall back to the profile
        return candidate
    return None


def is_portable() -> bool:
    return _override() is not None and HOME_ENV not in os.environ


def _standard(location: QStandardPaths.StandardLocation) -> Path:
    path = QStandardPaths.writableLocation(location)
    if not path:  # should not happen on desktop platforms
        path = os.path.join(os.path.expanduser("~"), ".music-tag-editor")
    return Path(path)


def data_dir() -> Path:
    base = _override() or _standard(QStandardPaths.StandardLocation.AppLocalDataLocation)
    base.mkdir(parents=True, exist_ok=True)
    return base


def config_dir() -> Path:
    base = _override() or _standard(QStandardPaths.StandardLocation.AppConfigLocation)
    base.mkdir(parents=True, exist_ok=True)
    return base


def settings_file() -> Path:
    return config_dir() / "settings.ini"


def cache_file() -> Path:
    return data_dir() / "library-cache.sqlite"


def journal_file() -> Path:
    return data_dir() / "file-operations.jsonl"


def log_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_file() -> Path:
    return log_dir() / "music-tag-editor.log"


def resource(name: str) -> Path:
    """A file shipped inside the package (``resources/``)."""
    return Path(__file__).resolve().parent / "resources" / name
