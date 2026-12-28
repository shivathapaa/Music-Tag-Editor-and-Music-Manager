# PyInstaller spec for Music Tag Editor: a one-folder build (fast start-up, no unpacking to a
# temp folder, fewer antivirus false positives than one-file builds). Run it through
# scripts/build.py, which also packages the result for each platform.
# ruff: noqa: F821  (Analysis, PYZ, EXE, COLLECT, BUNDLE and SPECPATH come from PyInstaller)

import os
import posixpath
import shutil
import sys
import sysconfig
from importlib.metadata import distribution
from pathlib import Path

from PyInstaller.depend.bindepend import get_imports, get_python_library_path

ROOT = Path(SPECPATH).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from music_tag_editor import APP_ID, APP_NAME, __version__  # noqa: E402

ICONS = ROOT / "packaging" / "icons"
EXE_NAME = "MusicTagEditor"
WINDOWS = sys.platform == "win32"
MACOS = sys.platform == "darwin"

# The Python library the bootloader loads: libpython3.X or python3X.dll, but plain "Python"
# when PyInstaller runs on a macOS framework build (python.org, Homebrew).
_python_library = get_python_library_path()
PYTHON_LIBRARY = os.path.realpath(_python_library) if _python_library else None

# Plugins the app never uses, matched against paths inside the bundle. Libraries that only
# these plugins needed are left out too (see _prune below): the virtual-keyboard input plugin
# alone drags in QtQuick and QML (~15 MB) on macOS.
EXCLUDED_PLUGINS = (
    "qtvirtualkeyboardplugin",
    "imageformats/qpdf",
    "imageformats/libqpdf",
    "imageformats/libqmacjp2",
    "qtuiotouchplugin",
    "qminimal",
    # Linux: the GStreamer media backend (the app uses FFmpeg) and the platform plugins for
    # embedded devices and kiosks (framebuffer, EGLFS, VNC, evdev input).
    "libgstreamermediaplugin",
    "platforms/libqeglfs",
    "platforms/libqlinuxfb",
    "platforms/libqvnc",
    "platforms/libqvkkhrdisplay",
    "egldeviceintegrations/",
    "generic/libqevdev",
)

# Linux: libraries every desktop has and that must match the rest of the system (graphics
# drivers, GTK, fonts, sound, TLS certificates). Ubuntu's copies would break other
# distributions, so they are left out, along with whatever only they needed.
LINUX_SYSTEM_LIBRARIES = (
    "libstdc++.so",
    "libgcc_s.so",
    "libglib-2.0.so",
    "libgobject-2.0.so",
    "libgio-2.0.so",
    "libgmodule-2.0.so",
    "libgthread-2.0.so",
    "libfontconfig.so",
    "libfreetype.so",
    "libdbus-1.so",
    "libX11.so",
    "libX11-xcb.so",
    "libXau.so",
    "libXdmcp.so",
    "libXext.so",
    "libXrandr.so",
    "libXrender.so",
    "libXi.so",
    "libICE.so",
    "libSM.so",
    "libdrm.so",
    "libgbm.so",
    "libwayland-",
    "libpulse",
    "libasound.so",
    "libssl.so",
    "libcrypto.so",
    "libsystemd.so",
    "libgtk-3.so",
    "libgdk-3.so",
    "libgdk_pixbuf",
    "libpango",
    "libcairo",
    "libatk",
    "libepoxy.so",
)

# Licence texts of everything the bundle contains, gathered under unique names.
LICENSES = Path(workpath) / "licenses"
shutil.rmtree(LICENSES, ignore_errors=True)
LICENSES.mkdir(parents=True)


def _stage(source: Path, name: str) -> None:
    if source.is_file():
        shutil.copyfile(source, LICENSES / name)


_stage(ROOT / "LICENSE", "LICENSE.txt")  # GPL-3.0: this app's licence (LGPL-3.0 builds on it)
_stage(ROOT / "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md")
for text in sorted((ROOT / "packaging" / "licenses").glob("*.txt")):  # LGPL (Qt, FFmpeg)
    _stage(text, text.name)
for candidate in (Path(sysconfig.get_paths()["stdlib"]), Path(sys.base_prefix)):
    if (candidate / "LICENSE.txt").is_file():
        _stage(candidate / "LICENSE.txt", "Python-LICENSE.txt")
        break
for dist_name in ("mutagen", "mediafile", "Send2Trash"):
    dist = distribution(dist_name)
    for file in dist.files or ():
        name = Path(str(file)).name
        if name.upper().startswith(("LICENSE", "COPYING")):
            _stage(Path(str(dist.locate_file(file))), f"{dist.metadata['Name']}-{name}.txt")

a = Analysis(
    [str(Path(SPECPATH) / "launcher.py")],
    pathex=[str(SRC)],
    datas=[
        (str(SRC / "music_tag_editor" / "resources"), "music_tag_editor/resources"),
        (str(LICENSES / "*"), "licenses"),
    ],
    excludes=[
        "tkinter",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtPdf",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtDesigner",
    ],
    noarchive=False,
)


def _dest(entry: tuple[str, str, str]) -> str:
    return "/" + entry[0].replace("\\", "/")


def _name_key(name: str) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return base.lower() if WINDOWS else base


def _is_root(entry: tuple[str, str, str]) -> bool:
    """Binaries loaded by the bootloader, Python or Qt themselves (not as another library's
    dependency)."""
    dest = _dest(entry)
    name = dest.rsplit("/", 1)[-1].lower()
    return (
        "/plugins/" in dest
        or "/lib-dynload/" in dest
        or name.endswith(".pyd")
        or ".abi3." in name
        or ".cpython-" in name
        or name.startswith(("libpython", "python3"))
        or (entry[2] == "BINARY" and os.path.realpath(entry[1]) == PYTHON_LIBRARY)
    )


def _framework(dest: str) -> str | None:
    """The macOS .framework folder a bundle path lies in, if any."""
    head, marker, _ = dest.partition(".framework/")
    return head + marker if marker else None


def _prune(binaries: list, datas: list) -> tuple[list, list]:
    """Leave out unwanted plugins and system libraries, then every library nothing needs.

    The data files and symbolic links of the libraries left out go too: a macOS framework
    without its binary (only Info.plist and links) would make the bundle fail code signing.
    """
    linux = sys.platform.startswith("linux")
    kept = [
        b
        for b in binaries
        if not any(part in _dest(b) for part in EXCLUDED_PLUGINS)
        and not (linux and Path(b[0]).name.startswith(LINUX_SYSTEM_LIBRARIES))
    ]
    by_name = {_name_key(b[0]): b for b in kept}
    reachable = {id(b) for b in kept if _is_root(b) or b[2] not in ("BINARY", "EXTENSION")}
    queue = [b for b in kept if id(b) in reachable]
    while queue:
        entry = queue.pop()
        try:
            imports = get_imports(entry[1])
        except Exception:  # not a binary PyInstaller can read: keep it, follow nothing
            continue
        for name, _path in imports:
            dependency = by_name.get(_name_key(name))
            if dependency is not None and id(dependency) not in reachable:
                reachable.add(id(dependency))
                queue.append(dependency)
    binaries_kept = [b for b in binaries if id(b) in reachable]
    dropped = {_dest(b) for b in binaries if id(b) not in reachable}
    print(f"Left out {len(dropped)} unused or system libraries: ", end="")
    print(", ".join(sorted(_name_key(d) for d in dropped)))

    frameworks = {_framework(d) for d in dropped} - {_framework(_dest(b)) for b in binaries_kept}
    frameworks.discard(None)

    def orphaned(entry: tuple[str, str, str]) -> bool:
        dest = _dest(entry)
        if _framework(dest) in frameworks:
            return True
        if entry[2] != "SYMLINK":
            return False
        target = posixpath.join(posixpath.dirname(dest), entry[1].replace("\\", "/"))
        return posixpath.normpath(target) in dropped

    return binaries_kept, [d for d in datas if not orphaned(d)]


a.binaries, a.datas = _prune(list(a.binaries), list(a.datas))
# Qt's own translations are unused: the app is English-only and loads none.
a.datas = [d for d in a.datas if "/translations/" not in _dest(d)]

pyz = PYZ(a.pure)

version_file = None
if WINDOWS:
    # The version resource shown in Explorer ▸ Properties ▸ Details.
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numbers = (*(int(p) for p in __version__.split("-")[0].split(".")), 0)
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "040904B0",
                        [
                            StringStruct("CompanyName", "Shiva Thapa"),
                            StringStruct("FileDescription", APP_NAME),
                            StringStruct("FileVersion", __version__),
                            StringStruct("InternalName", EXE_NAME),
                            StringStruct("LegalCopyright", "© Shiva Thapa. GPL-3.0-or-later."),
                            StringStruct("OriginalFilename", f"{EXE_NAME}.exe"),
                            StringStruct("ProductName", APP_NAME),
                            StringStruct("ProductVersion", __version__),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )
    version_file = Path(workpath) / "version_info.txt"
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text(str(version_info), encoding="utf-8")

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=EXE_NAME,
    console=False,
    icon=str(ICONS / ("app.ico" if WINDOWS else "app.icns")),
    version=str(version_file) if version_file else None,
    # Ad-hoc signed unless a Developer ID identity is configured (see scripts/build.py).
    codesign_identity=os.environ.get("MACOS_CODESIGN_IDENTITY") or None,
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=EXE_NAME)

if MACOS:
    AUDIO_TYPES = [
        "public.mp3",
        "public.mpeg-4-audio",
        "org.xiph.flac",
        "public.aiff-audio",
        "com.microsoft.waveform-audio",
        "public.audio",
    ]
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=str(ICONS / "app.icns"),
        bundle_identifier=APP_ID,
        version=__version__,
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            # The macOS the bundled Qt is built for (tests/test_packaging.py checks it).
            "LSMinimumSystemVersion": "14.4",
            "LSApplicationCategoryType": "public.app-category.music",
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "© Shiva Thapa. Licensed under the GPL-3.0-or-later.",
            # "Open With" for audio files and folders (handled as QFileOpenEvent).
            "CFBundleDocumentTypes": [
                {
                    "CFBundleTypeName": "Audio File",
                    "CFBundleTypeRole": "Editor",
                    "LSHandlerRank": "Alternate",
                    "LSItemContentTypes": AUDIO_TYPES,
                },
                {
                    "CFBundleTypeName": "Folder",
                    "CFBundleTypeRole": "Viewer",
                    "LSHandlerRank": "Alternate",
                    "LSItemContentTypes": ["public.folder"],
                },
            ],
        },
    )
