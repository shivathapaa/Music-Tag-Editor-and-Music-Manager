"""Render every app icon from ``packaging/icons/app.svg``.

    uv run python scripts/generate_icons.py

Writes (all committed, so builds don't need this script):

* ``src/music_tag_editor/resources/icons/app-<size>.png`` – window icon, and the Linux
  hicolor icons;
* ``packaging/icons/app.ico`` – Windows (each size rendered from the SVG, not scaled down);
* ``packaging/icons/app.icns`` – macOS, drawn on Apple's icon grid (a smaller body with a
  soft shadow), so it sits well next to other apps in the Dock.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image as PILImage

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "packaging" / "icons" / "app.svg"
PNG_DIR = ROOT / "src" / "music_tag_editor" / "resources" / "icons"
ICO = ROOT / "packaging" / "icons" / "app.ico"
ICNS = ROOT / "packaging" / "icons" / "app.icns"

PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
#: Apple's grid: an 824 px body on a 1024 px canvas. The SVG's body is 896 px.
MAC_BODY, SVG_BODY, CANVAS = 824, 896, 1024


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PIL import Image, ImageFilter
    from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication(sys.argv[:1])  # noqa: F841 - painting needs an application
    renderer = QSvgRenderer(str(SVG))
    if not renderer.isValid():
        print(f"cannot read {SVG}", file=sys.stderr)
        return 1

    def render(size: int) -> Image.Image:
        image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        renderer.render(painter, QRectF(0, 0, size, size))
        painter.end()
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")  # type: ignore[call-overload]
        return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")

    PNG_DIR.mkdir(parents=True, exist_ok=True)
    for size in PNG_SIZES:
        render(size).save(PNG_DIR / f"app-{size}.png", optimize=True)
        print("wrote", PNG_DIR / f"app-{size}.png")

    ico_images = [render(size) for size in ICO_SIZES]
    ico_images[-1].save(
        ICO, format="ICO", sizes=[(s, s) for s in ICO_SIZES], append_images=ico_images
    )
    print("wrote", ICO)

    # macOS: the whole drawing scaled so its body is 824 px, centred, with a soft shadow.
    full = render(round(CANVAS * MAC_BODY / SVG_BODY))
    offset = (CANVAS - full.width) // 2
    mac = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    shadow_alpha = full.getchannel("A").point(lambda a: a * 0.32)
    shadow = Image.new("RGBA", full.size, (0, 0, 0, 255))
    shadow.putalpha(shadow_alpha)
    shadow_layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    shadow_layer.paste(shadow, (offset, offset + 12))
    mac = Image.alpha_composite(mac, shadow_layer.filter(ImageFilter.GaussianBlur(14)))
    body_layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    body_layer.paste(full, (offset, offset))
    mac = Image.alpha_composite(mac, body_layer)
    write_icns(mac)
    print("wrote", ICNS)
    return 0


def write_icns(image: PILImage.Image) -> None:
    """Use Apple's iconutil when available (the canonical tool), Pillow elsewhere."""
    from PIL import Image

    iconutil = shutil.which("iconutil")
    if iconutil is None:
        image.save(ICNS, format="ICNS")
        return
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "app.iconset"
        iconset.mkdir()
        for points in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                pixels = points * scale
                name = f"icon_{points}x{points}{'@2x' if scale == 2 else ''}.png"
                image.resize((pixels, pixels), Image.Resampling.LANCZOS).save(iconset / name)
        subprocess.run([iconutil, "-c", "icns", str(iconset), "-o", str(ICNS)], check=True)


if __name__ == "__main__":
    sys.exit(main())
