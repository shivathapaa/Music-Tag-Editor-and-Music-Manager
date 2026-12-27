"""Render README screenshots from a made-up demo library (no real music or artwork).

    uv run python scripts/screenshots.py [--out build/screenshots] [--theme light|dark] [--native]

The README shows main-window, main-window-dark, batch-edit and duplicates: copy them from the
output folder into .github/readme/images.

``--native`` renders with the real platform style and icons (the windows are drawn without
appearing on screen); the default uses the offscreen platform, which is handy on CI and for
quick visual checks.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"

ALBUMS = [
    # (album artist, album, year, genre, palette, tracks)
    (
        "The Paper Lanterns",
        "Northern Lights",
        2019,
        "Indie Pop",
        ((255, 140, 90), (120, 60, 170)),
        [
            "Glass Harbour",
            "Paper Boats",
            "Northern Lights",
            "Fold the Map",
            "Second Summer",
            "Hollow Moon",
            "Last Ferry Home",
        ],
    ),
    (
        "Mara Quinn",
        "Small Hours",
        2021,
        "Jazz",
        ((30, 40, 80), (220, 170, 90)),
        ["Blue Kettle", "Small Hours", "Rain on Lark Street", "Velvet Room", "Ten Past Two"],
    ),
    (
        "Orbital Tides",
        "Signal / Noise",
        2023,
        "Electronic",
        ((20, 200, 190), (40, 20, 90)),
        ["Carrier Wave", "Signal", "Noise", "Afterglow (Extended Mix)", "Low Orbit"],
    ),
    (
        "Juniper & Ash",
        "Wildflower Road",
        2017,
        "Folk",
        ((120, 170, 90), (240, 220, 160)),
        ["Wildflower Road", "Cedar Smoke", "Ashes to Juniper", "River Hymn", "Old Stone Wall"],
    ),
    (
        "Various Artists",
        "Summer Mixtape Vol. 2",
        2022,
        "Pop",
        ((255, 90, 120), (255, 210, 80)),
        ["Sunburn", "Neon Pool", "Late Bloom", "Golden Hour"],
    ),
]
COMPILATION_ARTISTS = ["Coral Dreams", "Lumen", "The Saturdays Club", "Ivy Vale"]
FORMATS = ["flac", "mp3", "m4a", "ogg"]

# Copies that are found as duplicates show their bitrate and size, so they get real audio (quiet
# noise) at a realistic bitrate; every other file is silence, which encodes to almost nothing.
DUPLICATE_BITRATES = {
    "Northern Lights/02 Paper Boats.flac": "",
    "Inbox/Paper Boats.mp3": "320k",
    "Small Hours/04 Velvet Room.mp3": "320k",
    "Inbox/velvet room.m4a": "96k",
    "Signal / Noise/01 Carrier Wave.m4a": "256k",
    "Inbox/Carrier Wave.mp3": "128k",
}
FFMPEG = shutil.which("ffmpeg")


def make_audio(path: Path, seconds: int, bitrate: str | None) -> None:
    """Encode *seconds* of audio to *path*: noise at *bitrate* ("" = lossless), else silence.

    Without ffmpeg, the one-second test fixture is copied instead.
    """
    import subprocess

    ext = path.suffix.lstrip(".")
    if FFMPEG is None:
        shutil.copyfile(FIXTURES / f"silence.{ext}", path)
        return
    source = (
        f"anoisesrc=color=pink:amplitude=0.05:seed={seconds}"
        if bitrate is not None
        else "anullsrc=r=44100:cl=stereo"
    )
    codec = {
        "mp3": ["-c:a", "libmp3lame", *(["-b:a", bitrate] if bitrate else ["-q:a", "4"])],
        "m4a": ["-c:a", "aac", "-b:a", bitrate or "128k"],
        "ogg": ["-c:a", "libvorbis", "-q:a", "5"],
        "flac": ["-c:a", "flac"],
    }[ext]
    command = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", source]
    command += ["-t", str(seconds), "-ac", "2", "-ar", "44100", *codec, str(path)]
    subprocess.run(command, check=True)


def song_length(name: str) -> int:
    """A believable, repeatable length in seconds."""
    if "Extended" in name:
        return 412
    return random.Random(name).randint(152, 318)


def draw_cover(colors: tuple[tuple[int, int, int], tuple[int, int, int]], seed: int) -> bytes:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QRadialGradient

    from music_tag_editor.ui.artwork import encode_image

    size = 600
    image = QImage(size, size, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0, QColor(*colors[0]))
    gradient.setColorAt(1, QColor(*colors[1]))
    painter.fillRect(image.rect(), gradient)
    rng = random.Random(seed)
    for _ in range(9):
        x, y = rng.uniform(0, size), rng.uniform(0, size)
        r = rng.uniform(40, 220)
        glow = QRadialGradient(QPointF(x, y), r)
        c = QColor(255, 255, 255, rng.randint(25, 70))
        glow.setColorAt(0, c)
        glow.setColorAt(1, QColor(255, 255, 255, 0))
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(x, y), r, r)
    painter.setPen(QColor(255, 255, 255, 150))
    for i in range(12):
        angle = i * math.pi / 6 + seed
        painter.drawLine(
            QPointF(size / 2, size / 2),
            QPointF(size / 2 + math.cos(angle) * size, size / 2 + math.sin(angle) * size),
        )
    painter.end()
    return encode_image(image)


def build_library(target: Path) -> Path:
    from music_tag_editor.core.tags import write_changes
    from music_tag_editor.core.track import Field

    library = target / "Music"
    n = 0
    for index, (artist, album, year, genre, colors, titles) in enumerate(ALBUMS):
        cover = draw_cover(colors, index)
        folder = library / artist / album
        folder.mkdir(parents=True, exist_ok=True)
        for number, title in enumerate(titles, start=1):
            ext = FORMATS[(index + number) % len(FORMATS)] if index == 4 else FORMATS[index % 4]
            path = folder / f"{number:02} {title}.{ext}"
            key = f"{album}/{path.name}"
            make_audio(path, song_length(title), DUPLICATE_BITRATES.get(key))
            track_artist = (
                COMPILATION_ARTISTS[number - 1] if artist == "Various Artists" else artist
            )
            changes: dict[Field, str | None] = {
                Field.TITLE: title,
                Field.ARTIST: track_artist,
                Field.ALBUM: album,
                Field.ALBUMARTIST: artist,
                Field.DATE: str(year),
                Field.GENRE: genre,
                Field.TRACK: str(number),
                Field.TRACKTOTAL: str(len(titles)),
                Field.COMPILATION: "1" if artist == "Various Artists" else "",
            }
            write_changes(str(path), changes, art=cover)
            n += 1
    # A few messy files, as found in real libraries – including duplicates.
    inbox = library / "Inbox"
    inbox.mkdir()
    messy: dict[str, dict[Field, str | None]] = {
        "track03.mp3": {},
        "New Recording 7.m4a": {},
        "Paper Boats.mp3": {
            Field.TITLE: "Paper Boats (2021 Remaster)",
            Field.ARTIST: "The Paper Lanterns",
        },
        "velvet room.m4a": {Field.TITLE: "velvet room", Field.ARTIST: "Mara Quinn feat. Ellis"},
        "Carrier Wave.mp3": {Field.TITLE: "Carrier Wave", Field.ARTIST: "Orbital Tides"},
    }
    for name, tags in messy.items():
        # Duplicates last about as long as the album copy (Find Duplicates allows 3 s).
        title = tags.get(Field.TITLE) or Path(name).stem
        seconds = song_length(title.split(" (")[0].title()) + 1
        make_audio(inbox / name, seconds, DUPLICATE_BITRATES.get(f"Inbox/{name}"))
        if tags:
            write_changes(str(inbox / name), tags)
    return library


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="build/screenshots")
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--keep", action="store_true", help="keep the demo library")
    args = parser.parse_args()

    if not args.native:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    home = Path(tempfile.mkdtemp(prefix="mte-shots-"))
    os.environ["MUSIC_TAG_EDITOR_HOME"] = str(home / "profile")
    sys.path.insert(0, str(ROOT / "src"))

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QImage, QPainter, QPalette
    from PySide6.QtWidgets import QApplication

    from music_tag_editor import APP_ID, APP_NAME
    from music_tag_editor.settings import Settings, Theme
    from music_tag_editor.ui import icons
    from music_tag_editor.ui.library_model import COLUMN_INDEX
    from music_tag_editor.ui.main_window import MainWindow
    from music_tag_editor.ui.theme import apply_theme
    from music_tag_editor.ui.tools.duplicates import DuplicatesDialog
    from music_tag_editor.ui.tools.rename import RenameDialog

    QApplication.setApplicationName("MusicTagEditor")
    QApplication.setApplicationDisplayName(APP_NAME)
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv[:1])
    settings = Settings()
    settings.check_updates = False
    settings.theme = Theme(args.theme)
    apply_theme(settings.theme)
    app.setWindowIcon(icons.app_icon())

    library = build_library(home)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    suffix = "" if args.theme == "light" else "-dark"

    def offscreen(widget: object) -> None:
        """Lay out and paint, but never appear on screen (for --native)."""
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)  # type: ignore[attr-defined]

    window = MainWindow(settings)
    # macOS paints a unified toolbar itself, so a grab would leave it blank: let Qt paint it.
    window.setUnifiedTitleAndToolBarOnMac(False)
    window.resize(1440, 860)
    offscreen(window)
    window.show()
    window.library.open([str(library)])

    def wait(condition: object, timeout: float = 20.0) -> None:
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            app.processEvents()
            if callable(condition) and condition():
                break
            time.sleep(0.02)
        for _ in range(20):
            app.processEvents()
            time.sleep(0.01)

    def shot(widget: object, name: str) -> None:
        wait(lambda: False, 0.4)
        grabbed = widget.grab()  # type: ignore[attr-defined]
        # Areas the platform paints itself come out transparent: put the window colour behind.
        image = QImage(grabbed.size(), QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(grabbed.devicePixelRatio())
        image.fill(widget.palette().color(QPalette.ColorRole.Window))  # type: ignore[attr-defined]
        painter = QPainter(image)
        painter.drawPixmap(0, 0, grabbed)
        painter.end()
        path = out / f"{name}{suffix}.png"
        image.save(str(path))
        print("wrote", path)

    wait(lambda: not window.library.is_scanning())
    # 1. One track selected.
    window.view.sortByColumn(COLUMN_INDEX["year"], Qt.SortOrder.DescendingOrder)
    window.view.select_paths(
        [str(library / "The Paper Lanterns" / "Northern Lights" / "03 Northern Lights.flac")]
    )
    wait(lambda: window.editor.artwork._state.name == "SAME", 10)
    # The player holds the selected track, paused part-way through (nothing is played).
    current = window.view.current_track()
    if current is not None:
        window.player._load(current, 72_000)
        wait(lambda: window.player._seek.value() > 0, 10)
    shot(window, "main-window")

    # 2. A whole album selected: batch editing.
    album = library / "Various Artists" / "Summer Mixtape Vol. 2"
    window.view.select_paths([str(p) for p in sorted(album.iterdir())])
    wait(lambda: window.editor.artwork._state.name == "SAME", 10)
    shot(window, "batch-edit")

    # 3. Search.
    window.search.setText("genre:jazz -kettle")
    wait(lambda: window.model.rowCount() == 4, 5)
    shot(window, "search")
    window.search.setText("")
    wait(lambda: window.model.rowCount() > 10, 5)

    # 4. Rename tool.
    window.view.select_paths(
        [str(p) for p in sorted((library / "Mara Quinn" / "Small Hours").iterdir())]
    )
    dialog = RenameDialog(window, window)
    dialog.pattern.set_text("{track:02} - {first_artist} - {title}")
    offscreen(dialog)
    dialog.show()
    wait(dialog.apply_button.isEnabled, 10)
    shot(dialog, "rename")
    dialog.close()

    # 5. Duplicates.
    duplicates = DuplicatesDialog(window, window)
    offscreen(duplicates)
    duplicates.show()
    duplicates.search()
    wait(lambda: duplicates.tree.topLevelItemCount() > 0, 10)
    shot(duplicates, "duplicates")
    duplicates.close()

    QTimer.singleShot(0, window.close)
    wait(lambda: not window.isVisible(), 5)
    if args.keep:
        print("demo library kept in", library)
    else:
        shutil.rmtree(home, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
