"""Start-up settings, checked against the real Qt multimedia backend."""

from __future__ import annotations

import os
import select
import socket
from typing import TYPE_CHECKING

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QMediaPlayer

from music_tag_editor.app import configure_multimedia

from .conftest import FIXTURES

if TYPE_CHECKING:
    from pytestqt.qtbot import QtBot


def test_the_player_opens_local_files_only(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """A file that points FFmpeg at the network must not make the app connect anywhere.

    Guards against a Qt update that stops honouring QT_FFMPEG_PROTOCOL_WHITELIST.
    """
    for name in ("QT_MEDIA_BACKEND", "QT_FFMPEG_PROTOCOL_WHITELIST"):
        monkeypatch.setenv(name, "")  # so that monkeypatch restores the original afterwards
        monkeypatch.delenv(name)
    configure_multimedia()
    assert os.environ["QT_FFMPEG_PROTOCOL_WHITELIST"] == "file"

    player = QMediaPlayer()
    if not player.isAvailable():
        pytest.skip("Qt has no multimedia backend here")
    with socket.create_server(("127.0.0.1", 0)) as server:

        def connected() -> bool:
            return bool(select.select([server], [], [], 0)[0])

        player.setSource(QUrl(f"http://127.0.0.1:{server.getsockname()[1]}/song.mp3"))
        qtbot.waitUntil(
            lambda: connected() or player.error() != QMediaPlayer.Error.NoError, timeout=10_000
        )
        assert not connected(), "the player connected to the network"

    player.setSource(QUrl.fromLocalFile(str(FIXTURES / "silence.flac")))
    qtbot.waitUntil(
        lambda: player.mediaStatus() == QMediaPlayer.MediaStatus.LoadedMedia, timeout=10_000
    )
