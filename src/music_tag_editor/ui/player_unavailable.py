"""Stand-in for the player bar when Qt Multimedia cannot be loaded.

On Linux, Qt Multimedia needs the system's PulseAudio client library (``libpulse0``, which
PipeWire systems provide too). Without it the app still works, just without the audio preview.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from ..core.track import Track
from ..settings import Settings


class PlayerBar(QWidget):
    """Same interface as :class:`music_tag_editor.ui.player.PlayerBar`; stays hidden."""

    now_playing = Signal(object)  # Track | None
    error = Signal(str)

    def __init__(
        self,
        settings: Settings,
        neighbour: Callable[[str | None, int], Track | None],
        parent: QWidget | None = None,
        *,
        reason: str = "",
    ) -> None:
        super().__init__(parent)
        self.reason = reason
        self.hide()

    @property
    def available(self) -> bool:
        return False

    @property
    def current_track(self) -> Track | None:
        return None

    def is_playing(self) -> bool:
        return False

    def play(self, track: Track) -> None:
        self.toggle()

    def toggle(self) -> None:
        self.error.emit("Audio playback is not available on this system.")

    def next(self) -> None:
        pass

    def previous(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def update_track(self, track: Track) -> None:
        pass

    def release(self, paths: Iterable[str]) -> None:
        return None

    def resume(self, hold: object, renamed: Mapping[str, str] | None = None) -> None:
        pass
