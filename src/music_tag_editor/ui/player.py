"""Audio preview: previous / play-pause / next, seek and volume (Qt Multimedia, FFmpeg backend).

Before a save, rename or move touches the playing file, the player lets go of it
(:meth:`PlayerBar.release`) and picks up again afterwards (:meth:`PlayerBar.resume`) – on
Windows an open file cannot be rewritten or moved.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QtAudio
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QSlider, QToolButton, QWidget

from ..core.track import Field, Track
from ..settings import Settings
from . import formatting, icons

log = logging.getLogger(__name__)

Neighbour = Callable[[str | None, int], Track | None]


@dataclass(slots=True)
class Hold:
    """What was playing when the file was released."""

    path: str
    position: int
    playing: bool


class _ElidedLabel(QLabel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_full_text(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._elide()

    def _elide(self) -> None:
        metrics = self.fontMetrics()
        self.setText(metrics.elidedText(self._full, Qt.TextElideMode.ElideRight, self.width()))


class PlayerBar(QWidget):
    now_playing = Signal(object)  # Track | None
    error = Signal(str)

    def __init__(self, settings: Settings, neighbour: Neighbour, parent: QWidget | None = None):
        super().__init__(parent)
        self._settings = settings
        self._neighbour = neighbour
        self._track: Track | None = None
        self._pending_position: int | None = None
        self._player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._player.setAudioOutput(self._audio)
        self._player.positionChanged.connect(self._on_position)
        self._player.durationChanged.connect(self._on_duration)
        self._player.playbackStateChanged.connect(self._on_state)
        self._player.mediaStatusChanged.connect(self._on_status)
        self._player.errorOccurred.connect(self._on_error)

        self._prev = self._tool("previous", "Previous track (Ctrl+Left)", self.previous)
        self._play = self._tool("play", "Play / Pause (Space)", self.toggle)
        self._next = self._tool("next", "Next track (Ctrl+Right)", self.next)
        self._title = _ElidedLabel(self)
        self._title.setMinimumWidth(120)
        self._elapsed = QLabel("0:00", self)
        self._total = QLabel("0:00", self)
        for label in (self._elapsed, self._total):
            label.setMinimumWidth(label.fontMetrics().horizontalAdvance("00:00:00"))
        self._elapsed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._seek = QSlider(Qt.Orientation.Horizontal, self)
        self._seek.setRange(0, 0)
        self._seek.setToolTip("Seek")
        self._seek.sliderReleased.connect(self._on_seek_released)
        self._seek.sliderMoved.connect(
            lambda v: self._elapsed.setText(formatting.duration(v / 1000))
        )
        self._seek.actionTriggered.connect(self._on_seek_action)
        self._mute = self._tool("volume", "Mute", self._toggle_mute)
        self._mute.setCheckable(True)
        self._volume = QSlider(Qt.Orientation.Horizontal, self)
        self._volume.setRange(0, 100)
        self._volume.setFixedWidth(90)
        self._volume.setToolTip("Volume")
        self._volume.setValue(settings.volume)
        self._volume.valueChanged.connect(self._on_volume)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        for w in (self._prev, self._play, self._next):
            layout.addWidget(w)
        layout.addSpacing(6)
        layout.addWidget(self._title, 3)
        layout.addWidget(self._elapsed)
        layout.addWidget(self._seek, 5)
        layout.addWidget(self._total)
        layout.addSpacing(6)
        layout.addWidget(self._mute)
        layout.addWidget(self._volume)
        self._on_volume(self._volume.value())
        self._show_track(None)

    def _tool(self, icon: str, tip: str, slot: Callable[[], None]) -> QToolButton:
        button = QToolButton(self)
        button.setIcon(icons.icon(icon))
        button.setToolTip(tip)
        button.setAutoRaise(True)
        button.clicked.connect(slot)
        return button

    # ----------------------------------------------------------------- control
    @property
    def current_track(self) -> Track | None:
        return self._track

    @property
    def available(self) -> bool:
        """False when Qt found no media backend: playing would silently do nothing."""
        return self._player.isAvailable()

    def is_playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def play(self, track: Track) -> None:
        if not self.available:
            self.error.emit("Audio playback is not available on this system.")
            return
        if track.error:
            self.error.emit(f"Cannot play “{track.filename}”: the file could not be read.")
            return
        self._load(track)
        self._player.play()

    def _load(self, track: Track, position: int | None = None) -> None:
        self._track = track
        self._pending_position = position
        self._player.setSource(QUrl.fromLocalFile(track.path))
        self._show_track(track)
        self.now_playing.emit(track)

    def toggle(self) -> None:
        if self._track is None:
            first = self._neighbour(None, 0)
            if first is not None:
                self.play(first)
            return
        if self.is_playing():
            self._player.pause()
        else:
            self._player.play()

    def next(self) -> None:
        self._step(1)

    def previous(self) -> None:
        if self._player.position() > 3000:
            self._player.setPosition(0)  # like most players: restart the track first
            return
        self._step(-1)

    def _step(self, step: int) -> None:
        target = self._neighbour(self._track.path if self._track else None, step)
        if target is not None:
            self.play(target)

    def stop(self) -> None:
        self._player.stop()
        self._player.setSource(QUrl())
        self._track = None
        self._show_track(None)
        self.now_playing.emit(None)

    def update_track(self, track: Track) -> None:
        """New tags (or a new path) for the playing track."""
        if self._track is not None and self._track.path == track.path:
            self._track = track
            self._show_track(track)

    # ---------------------------------------------------- release around writes
    def release(self, paths: Iterable[str]) -> Hold | None:
        if self._track is None:
            return None
        if self._track.path not in set(paths):
            return None
        hold = Hold(self._track.path, self._player.position(), self.is_playing())
        self._player.stop()
        self._player.setSource(QUrl())
        return hold

    def resume(self, hold: Hold | None, renamed: Mapping[str, str] | None = None) -> None:
        if hold is None or self._track is None:
            return
        path = (renamed or {}).get(hold.path, hold.path)
        track = self._track if self._track.path == path else Track(path, tags=self._track.tags)
        self._load(track, hold.position)
        if hold.playing:
            self._player.play()

    # ------------------------------------------------------------------- events
    def _on_position(self, position: int) -> None:
        if not self._seek.isSliderDown():
            with QSignalBlocker(self._seek):
                self._seek.setValue(position)
            self._elapsed.setText(formatting.duration(position / 1000))

    def _on_duration(self, duration: int) -> None:
        self._seek.setRange(0, max(0, duration))
        self._total.setText(formatting.duration(duration / 1000))

    def _on_state(self, *_: object) -> None:
        self._play.setIcon(icons.icon("pause" if self.is_playing() else "play"))

    def _on_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ):
            if self._pending_position:
                self._player.setPosition(self._pending_position)
            self._pending_position = None
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.next()

    def _on_error(self, _error: object, message: str) -> None:
        if self._track is None:
            return
        log.warning("Playback error for %s: %s", self._track.path, message)
        self.error.emit(f"Cannot play “{self._track.filename}”: {message or 'unknown error'}")

    def _on_seek_released(self) -> None:
        self._player.setPosition(self._seek.value())

    def _on_seek_action(self, action: int) -> None:
        # Clicks on the groove (page steps) seek immediately.
        if not self._seek.isSliderDown():
            self._player.setPosition(self._seek.sliderPosition())

    def _on_volume(self, value: int) -> None:
        linear = QtAudio.convertVolume(
            value / 100,
            QtAudio.VolumeScale.LogarithmicVolumeScale,
            QtAudio.VolumeScale.LinearVolumeScale,
        )
        self._audio.setVolume(linear)
        self._settings.volume = value
        muted = value == 0 or self._mute.isChecked()
        self._mute.setIcon(icons.icon("muted" if muted else "volume"))

    def _toggle_mute(self) -> None:
        muted = self._mute.isChecked()
        self._audio.setMuted(muted)
        self._mute.setIcon(icons.icon("muted" if muted or not self._volume.value() else "volume"))
        self._mute.setToolTip("Unmute" if muted else "Mute")

    def _show_track(self, track: Track | None) -> None:
        enabled = track is not None
        self._seek.setEnabled(enabled)
        if track is None:
            self._title.set_full_text("Double-click a track to preview it")
            self._title.setEnabled(False)
            self._seek.setRange(0, 0)
            self._elapsed.setText("0:00")
            self._total.setText("0:00")
            return
        self._title.setEnabled(True)
        title = track.tag(Field.TITLE) or track.filename
        artist = track.tag(Field.ARTIST)
        self._title.set_full_text(f"{title} — {artist}" if artist else title)
