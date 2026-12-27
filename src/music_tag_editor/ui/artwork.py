"""Cover art: show, add/replace (file, paste, drag & drop), export and remove."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from enum import Enum, auto

from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (
    QDragEnterEvent,
    QDropEvent,
    QGuiApplication,
    QImage,
    QImageReader,
    QPainter,
    QPaintEvent,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core.tags import UNCHANGED, ArtChange, TagError, image_mime, read_art
from ..core.track import Track
from . import formatting, icons
from .workers import TaskContext, TaskManager

#: Selections larger than this are not compared cover by cover.
COMPARE_LIMIT = 300
IMAGE_FILTER = "Images (*.jpg *.jpeg *.png *.webp *.bmp *.gif *.tif *.tiff *.heic *.heif)"


class ArtState(Enum):
    EMPTY = auto()  # nothing selected
    NONE = auto()  # no artwork in the selection
    LOADING = auto()
    SAME = auto()  # one picture shared by the whole selection
    DIFFERENT = auto()  # covers differ (or only some files have one)
    UNKNOWN = auto()  # too many files to compare


@dataclass(slots=True)
class _Loaded:
    token: int
    state: ArtState
    data: bytes | None


def encode_image(image: QImage) -> bytes:
    """JPEG for opaque pictures, PNG when transparency matters."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    # The type stubs declare the format as bytes, but the binding only accepts str.
    if image.hasAlphaChannel():
        ok = image.save(buffer, "PNG")  # type: ignore[call-overload]
    else:
        opaque = image.convertToFormat(QImage.Format.Format_RGB32)
        ok = opaque.save(buffer, "JPEG", 92)  # type: ignore[call-overload]
    if not ok:
        raise ValueError("The image could not be converted.")
    return bytes(buffer.data().data())


def image_bytes_from_file(path: str) -> bytes:
    """Read an image file, converting formats that tags cannot hold to JPEG/PNG."""
    with open(path, "rb") as fh:
        data = fh.read()
    if image_mime(data):
        return data
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError(reader.errorString() or "This file is not an image Qt can read.")
    return encode_image(image)


def describe_image(data: bytes) -> str:
    image = QImage.fromData(data)
    kind = "PNG" if image_mime(data) == "image/png" else "JPEG"
    if image.isNull():
        return f"{kind} · {formatting.size(len(data))}"
    return f"{image.width()} × {image.height()} · {kind} · {formatting.size(len(data))}"


class _Cover(QLabel):
    """Square picture with a centred caption when there is nothing to show."""

    def __init__(self, side: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._side = side
        self._pixmap: QPixmap | None = None
        self._caption = ""
        self._dimmed = False
        self.setFixedSize(side, side)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def show_image(self, data: bytes | None, caption: str = "", dimmed: bool = False) -> None:
        self._pixmap = None
        if data:
            pix = QPixmap()
            if pix.loadFromData(data):
                ratio = self.devicePixelRatioF()
                target = QSize(int(self._side * ratio), int(self._side * ratio))
                pix = pix.scaled(
                    target,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                pix.setDevicePixelRatio(ratio)
                self._pixmap = pix
        self._caption = caption
        self._dimmed = dimmed
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        rect = self.contentsRect()
        if self._pixmap is not None:
            if self._dimmed:
                painter.setOpacity(0.35)
            size = self._pixmap.deviceIndependentSize().toSize()
            x = rect.x() + (rect.width() - size.width()) // 2
            y = rect.y() + (rect.height() - size.height()) // 2
            painter.drawPixmap(x, y, self._pixmap)
            painter.setOpacity(1.0)
        if self._caption:
            painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
            painter.drawText(
                rect.adjusted(8, 8, -8, -8),
                int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                self._caption,
            )
        painter.end()


class ArtworkWidget(QWidget):
    """Shows the selection's cover and collects a pending change (see :attr:`pending`)."""

    changed = Signal()

    def __init__(self, tasks: TaskManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tasks = tasks
        self._tracks: list[Track] = []
        self._token = 0
        self._state = ArtState.EMPTY
        self._current: bytes | None = None  # what the files have now (when SAME)
        self._pending: ArtChange = UNCHANGED
        self.setAcceptDrops(True)

        self._cover = _Cover(132, self)
        self._cover.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._cover.customContextMenuRequested.connect(self._context_menu)
        self._details = QLabel(self)
        self._details.setWordWrap(True)
        self._details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self._add = self._button("Add…", "image", "Choose an image file for the cover", self.choose)
        self._paste = self._button("Paste", "paste", "Use the image on the clipboard", self.paste)
        self._export = self._button(
            "Export…", "export", "Save the cover as an image file", self.export
        )
        self._remove = self._button(
            "Remove", "delete", "Remove the cover from the files", self.remove
        )
        self._undo = self._button("Revert", "revert", "Keep the current artwork", self.revert)

        buttons = QVBoxLayout()
        buttons.setSpacing(2)
        all_buttons = (self._add, self._paste, self._export, self._remove, self._undo)
        # Text lines up only when every button has an icon (the theme may lack some).
        text_only = any(b.icon().isNull() for b in all_buttons)
        for b in all_buttons:
            if text_only:
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            buttons.addWidget(b)
        buttons.addStretch(1)

        right = QVBoxLayout()
        right.addLayout(buttons)
        right.addWidget(self._details)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._cover, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(right, 1)
        self.setEnabled(False)
        self._update_ui()

    def _button(self, text: str, icon: str, tip: str, slot: object) -> QToolButton:
        button = QToolButton(self)
        button.setText(text)
        button.setIcon(icons.icon(icon))
        button.setToolTip(tip)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setAutoRaise(True)
        button.clicked.connect(slot)
        return button

    # ------------------------------------------------------------------- state
    @property
    def pending(self) -> ArtChange:
        return self._pending

    def is_dirty(self) -> bool:
        return self._pending is not UNCHANGED

    def set_tracks(self, tracks: list[Track]) -> None:
        self._tracks = tracks
        self._pending = UNCHANGED
        self._current = None
        self._token += 1
        readable = [t for t in tracks if not t.error]
        if not readable:
            self._state = ArtState.EMPTY
        elif not any(t.has_art for t in readable):
            self._state = ArtState.NONE
        elif not all(t.has_art for t in readable):
            self._state = ArtState.DIFFERENT
        elif len(readable) > COMPARE_LIMIT:
            self._state = ArtState.UNKNOWN
        else:
            self._state = ArtState.LOADING
            token = self._token
            paths = [t.path for t in readable]
            self._tasks.run(
                lambda ctx: _load(paths, token, ctx),
                title="Loading artwork",
                silent=True,
                on_result=self._on_loaded,
            )
        # Only a new selection changes this: the editor disables the box while it saves, and a
        # cover that finishes loading during the save must not enable it again.
        self.setEnabled(self._state is not ArtState.EMPTY)
        self._update_ui()
        self.changed.emit()

    def _on_loaded(self, loaded: _Loaded) -> None:
        if loaded.token != self._token:
            return  # the selection moved on
        self._state = loaded.state
        self._current = loaded.data
        self._update_ui()

    def revert(self) -> None:
        self._pending = UNCHANGED
        self._update_ui()
        self.changed.emit()

    def set_pending(self, data: bytes | None) -> None:
        self._pending = data
        self._update_ui()
        self.changed.emit()

    # ----------------------------------------------------------------- actions
    def choose(self) -> None:
        start = os.path.dirname(self._tracks[0].path) if self._tracks else ""
        path, _ = QFileDialog.getOpenFileName(self, "Choose Cover Image", start, IMAGE_FILTER)
        if path:
            self._use_file(path)

    def _use_file(self, path: str) -> None:
        try:
            self.set_pending(image_bytes_from_file(path))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot Use Image", f"{os.path.basename(path)}: {exc}")

    def paste(self) -> None:
        if not self._use_mime(QGuiApplication.clipboard().mimeData()):
            QMessageBox.information(self, "Paste Artwork", "The clipboard does not hold an image.")

    def _use_mime(self, mime: QMimeData | None) -> bool:
        if mime is None:
            return False
        for url in mime.urls():
            if url.isLocalFile() and QImageReader.imageFormat(url.toLocalFile()):
                self._use_file(url.toLocalFile())
                return True
        if mime.hasImage():
            image = QImage(mime.imageData())
            if not image.isNull():
                self.set_pending(encode_image(image))
                return True
        return False

    def remove(self) -> None:
        self.set_pending(None)

    def export(self) -> None:
        data = self._shown_data()
        if not data:
            return
        ext = "png" if image_mime(data) == "image/png" else "jpg"
        folder = os.path.dirname(self._tracks[0].path) if self._tracks else ""
        target, _ = QFileDialog.getSaveFileName(
            self, "Export Cover", os.path.join(folder, f"cover.{ext}"), f"Image (*.{ext})"
        )
        if target:
            try:
                with open(target, "wb") as fh:
                    fh.write(data)
            except OSError as exc:
                QMessageBox.warning(self, "Export Failed", str(exc))

    def _shown_data(self) -> bytes | None:
        if isinstance(self._pending, bytes):
            return self._pending
        if self._pending is None:
            return None
        return self._current if self._state is ArtState.SAME else None

    def _context_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction(icons.icon("image"), "Choose Image…", self.choose)
        menu.addAction(icons.icon("paste"), "Paste Image", self.paste)
        export = menu.addAction(icons.icon("export"), "Export…", self.export)
        export.setEnabled(self._shown_data() is not None)
        remove = menu.addAction(icons.icon("delete"), "Remove Artwork", self.remove)
        remove.setEnabled(self._state not in (ArtState.EMPTY, ArtState.NONE))
        if self.is_dirty():
            menu.addSeparator()
            menu.addAction(icons.icon("revert"), "Revert Artwork", self.revert)
        menu.exec(self._cover.mapToGlobal(pos))

    # ---------------------------------------------------------------- drag & drop
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        mime = event.mimeData()
        if self._tracks and (mime.hasImage() or any(u.isLocalFile() for u in mime.urls())):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        if self._use_mime(event.mimeData()):
            event.acceptProposedAction()

    # ----------------------------------------------------------------------- UI
    def _update_ui(self) -> None:
        pending = self._pending
        details = ""
        if isinstance(pending, bytes):
            self._cover.show_image(pending)
            details = f"New cover (not saved)\n{describe_image(pending)}"
        elif pending is None:
            self._cover.show_image(self._current, "Artwork will be removed", dimmed=True)
            details = "Will be removed when you save"
        elif self._state is ArtState.SAME and self._current:
            self._cover.show_image(self._current)
            details = describe_image(self._current)
            if len(self._tracks) > 1:
                details = f"Same cover in all files\n{details}"
        else:
            caption = {
                ArtState.EMPTY: "",
                ArtState.NONE: "No artwork",
                ArtState.LOADING: "Loading…",
                ArtState.DIFFERENT: "Different artwork",
                ArtState.UNKNOWN: "Artwork not compared",
                ArtState.SAME: "",
            }[self._state]
            self._cover.show_image(None, caption)
            if self._state is ArtState.DIFFERENT:
                details = "The selected files have different (or missing) covers."
            elif self._state is ArtState.UNKNOWN:
                details = f"More than {COMPARE_LIMIT} files selected."
        self._details.setText(details)
        has_art = self._state in (ArtState.SAME, ArtState.DIFFERENT, ArtState.UNKNOWN)
        self._add.setText("Replace…" if has_art or isinstance(pending, bytes) else "Add…")
        self._export.setEnabled(self._shown_data() is not None)
        self._remove.setEnabled(has_art and pending is not None)
        self._undo.setVisible(self.is_dirty())


def _load(paths: list[str], token: int, ctx: TaskContext) -> _Loaded:
    """Read the covers and tell whether they are all the same picture."""
    first: bytes | None = None
    digest: bytes | None = None
    for path in paths:
        if ctx.cancelled:
            break
        try:
            data = read_art(path)
        except (TagError, OSError):
            data = None
        if data is None:
            return _Loaded(token, ArtState.DIFFERENT, None)
        h = hashlib.blake2b(data, digest_size=16).digest()
        if first is None:
            first, digest = data, h
        elif h != digest:
            return _Loaded(token, ArtState.DIFFERENT, None)
    if first is None:
        return _Loaded(token, ArtState.NONE, None)
    return _Loaded(token, ArtState.SAME, first)
