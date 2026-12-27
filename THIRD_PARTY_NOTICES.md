# Third-party notices

Music Tag Editor is © Shiva Thapa. It is free software under the
[GNU General Public License, version 3 or later](LICENSE).

The downloadable builds also contain the open-source components listed below. Each is used
under its own licence, and the full licence texts come with every build in the `licenses`
folder (on macOS, inside the app at `Contents/Resources/licenses`).

| Component | Version | Licence | Source |
|---|---|---|---|
| [Qt](https://www.qt.io/) (Core, Gui, Widgets, Network, Multimedia, Svg, DBus and their plugins) | 6.12 | LGPL-3.0 | <https://download.qt.io/official_releases/qt/> |
| [Qt for Python](https://doc.qt.io/qtforpython-6/) (PySide6, Shiboken6) | 6.12 | LGPL-3.0 | <https://code.qt.io/cgit/pyside/pyside-setup.git/> |
| [FFmpeg](https://ffmpeg.org/) (libavcodec, libavformat, libavutil, libswresample, libswscale; shipped with Qt Multimedia) | 9.0 | LGPL-2.1-or-later | <https://ffmpeg.org/download.html> |
| [Python](https://www.python.org/) | 3.14 | PSF-2.0 | <https://www.python.org/downloads/source/> |
| [Mutagen](https://github.com/quodlibet/mutagen) | 1.48 | GPL-2.0-or-later | <https://github.com/quodlibet/mutagen> |
| [MediaFile](https://github.com/beetbox/mediafile) | 0.18 | MIT | <https://github.com/beetbox/mediafile> |
| [Send2Trash](https://github.com/arsenetar/send2trash) | 2.2 | BSD-3-Clause | <https://github.com/arsenetar/send2trash> |

Qt and FFmpeg contain further third-party code (for example FreeType, HarfBuzz, libjpeg-turbo,
libpng, libwebp, PCRE2 and zlib); see
[Licenses Used in Qt](https://doc.qt.io/qt-6/licenses-used-in-qt.html). The Linux builds also
include a few libraries from the Ubuntu system they are built on (such as the XCB helper
libraries), each under its own permissive licence.

The builds are made with [PyInstaller](https://pyinstaller.org/), whose bootloader is
GPL-2.0-or-later with an exception that allows it to be used with programs under any licence.

## Replacing the LGPL libraries

Qt, Qt for Python and FFmpeg are linked dynamically and stored as separate files in the app
folder, so you can replace them with your own builds of the same versions:

- **Windows and Linux:** in the `_internal` folder of the installed app (`_internal/PySide6`).
- **macOS:** in `Music Tag Editor.app/Contents/Frameworks/PySide6`. Replacing files breaks the
  app's code signature; re-sign it with `codesign --force --deep --sign - "Music Tag Editor.app"`.

The complete source code of Music Tag Editor, including the build scripts, is at
<https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager>.
