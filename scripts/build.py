"""Build, package and self-test Music Tag Editor for the platform this runs on.

    uv run python scripts/build.py             # build + package + self-test
    uv run python scripts/build.py --no-test   # skip the self-test of the frozen app
    uv run python scripts/build.py --test-installer  # Windows, CI: also install, test, uninstall

The same script runs locally and in the release workflow. Packages land in ``dist/release/``
with names that carry no version number, so links such as
``releases/latest/download/MusicTagEditor-macOS-AppleSilicon.dmg`` always fetch the newest one.

=========  ===========================================================================
Windows    ``MusicTagEditor-Windows-x64-Setup.exe`` (Inno Setup, per-user by default) and
           ``MusicTagEditor-Windows-x64-Portable.zip`` (keeps its settings next to the app)
macOS      ``MusicTagEditor-macOS-AppleSilicon.dmg`` or ``-Intel.dmg`` (the build machine's
           architecture)
Linux      ``MusicTagEditor-Linux-x86_64.AppImage``, ``.deb`` and ``.tar.gz``
=========  ===========================================================================

Optional settings (environment variables):

* ``ISCC`` – path to Inno Setup's ``ISCC.exe`` (otherwise looked up on PATH and in the usual
  install folders; without it the Windows installer is skipped).
* ``MACOS_CODESIGN_IDENTITY`` – a "Developer ID Application" identity in the keychain. Without
  it the app is ad-hoc signed. With it, plus ``APPLE_ID``, ``APPLE_TEAM_ID`` and
  ``APPLE_APP_PASSWORD`` (an app-specific password), the DMG is also notarized and stapled.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from music_tag_editor import APP_ID, APP_NAME, __version__  # noqa: E402

SPEC = ROOT / "packaging" / "pyinstaller" / "MusicTagEditor.spec"
INSTALLER_SCRIPT = ROOT / "packaging" / "windows" / "MusicTagEditor.iss"
DIST = ROOT / "dist"
RELEASE = DIST / "release"
REPORTS = DIST / "self-test"
WORK = ROOT / "build"
TOOLS = WORK / "tools"
FIXTURES = ROOT / "tests" / "fixtures"
EXE_NAME = "MusicTagEditor"
PACKAGE = "music-tag-editor"  # Linux package / command name

#: Pinned AppImage tooling (checked against these SHA-256 digests before use).
APPIMAGETOOL = {
    "x86_64": (
        "https://github.com/AppImage/appimagetool/releases/download/1.9.1/"
        "appimagetool-x86_64.AppImage",
        "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0",
    ),
    "arm64": (
        "https://github.com/AppImage/appimagetool/releases/download/1.9.1/"
        "appimagetool-aarch64.AppImage",
        "f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158",
    ),
}
APPIMAGE_RUNTIME = {
    "x86_64": (
        "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64",
        "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d",
    ),
    "arm64": (
        "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-aarch64",
        "00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444",
    ),
}

PORTABLE_NOTE = """\
This file makes Music Tag Editor portable: settings, the library cache and the undo history
are kept in the "UserData" folder next to the app instead of in your user profile.
Delete this file to use your user profile instead.
"""


# --------------------------------------------------------------------------- helpers
def run(*cmd: str | Path, secret: bool = False, **kwargs: object) -> None:
    """Run a command, echoing it (unless it carries secrets), and fail loudly."""
    args = [str(c) for c in cmd]
    print("+", args[0] if secret else " ".join(args), flush=True)
    subprocess.run(args, check=True, **kwargs)  # type: ignore[call-overload]


def machine() -> str:
    arch = platform.machine().lower()
    return {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(arch, arch)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, expected_sha256: str, target: Path) -> Path:
    """Download a pinned tool once and verify it before it is used."""
    if not (target.is_file() and sha256(target) == expected_sha256):
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {url}", flush=True)
        with urllib.request.urlopen(url, timeout=120) as response, target.open("wb") as out:
            shutil.copyfileobj(response, out)
        actual = sha256(target)
        if actual != expected_sha256:
            target.unlink()
            raise SystemExit(f"Checksum mismatch for {url}: {actual}")
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def copy_tree(source: Path, target: Path) -> None:
    shutil.copytree(source, target, symlinks=True)


def add_docs(folder: Path) -> None:
    """Ship the licence texts next to the program (GPL, and LGPL for Qt/FFmpeg)."""
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, folder / name)


# ----------------------------------------------------------------------------- build
def build() -> Path:
    """Run PyInstaller; return the app folder (or the .app bundle on macOS)."""
    for path in (DIST, WORK / "pyinstaller"):
        shutil.rmtree(path, ignore_errors=True)
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        DIST,
        "--workpath",
        WORK / "pyinstaller",
        SPEC,
    )
    if sys.platform == "darwin":
        return DIST / f"{APP_NAME}.app"
    return DIST / EXE_NAME


def frozen_executable(output: Path) -> Path:
    if sys.platform == "darwin":
        return output / "Contents" / "MacOS" / EXE_NAME
    return output / (f"{EXE_NAME}.exe" if sys.platform == "win32" else EXE_NAME)


def self_test(executable: Path, label: str, env: dict[str, str] | None = None) -> None:
    """Run the frozen app's ``--self-test`` and show its report."""
    REPORTS.mkdir(parents=True, exist_ok=True)
    report = REPORTS / f"{label}.txt"
    report.unlink(missing_ok=True)
    print(f"Self-test: {label}", flush=True)
    env = {**os.environ, **(env or {})}
    headless = not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))
    if sys.platform.startswith("linux") and headless and "QT_QPA_PLATFORM" not in env:
        print("No display (run under xvfb-run to test the real one): using offscreen.")
        env["QT_QPA_PLATFORM"] = "offscreen"
    result = subprocess.run(
        [str(executable), "--self-test", str(FIXTURES), "--report", str(report)],
        env=env,
        stdout=subprocess.DEVNULL,  # the report is printed below (windowed builds have no stdout)
        timeout=600,
        check=False,
    )
    print(report.read_text(encoding="utf-8") if report.is_file() else "(no report was written)")
    if result.returncode != 0:
        raise SystemExit(f"Self-test of {label} failed (exit code {result.returncode})")


# --------------------------------------------------------------------------- Windows
def find_iscc() -> Path | None:
    candidates = [os.environ.get("ISCC"), shutil.which("iscc"), shutil.which("ISCC")]
    for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES")):
        if base:
            candidates.append(str(Path(base) / "Inno Setup 6" / "ISCC.exe"))
    return next((Path(c) for c in candidates if c and Path(c).is_file()), None)


def package_windows(folder: Path) -> list[Path]:
    arch = {"x86_64": "x64", "arm64": "arm64"}.get(machine(), machine())
    add_docs(folder)
    outputs = []

    portable = RELEASE / f"MusicTagEditor-Windows-{arch}-Portable.zip"
    with zipfile.ZipFile(portable, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                zf.write(path, Path(APP_NAME) / path.relative_to(folder))
        zf.writestr(f"{APP_NAME}/portable.txt", PORTABLE_NOTE)
    outputs.append(portable)

    iscc = find_iscc()
    if iscc is None:
        print("Inno Setup (ISCC.exe) not found: skipping the installer.", flush=True)
        return outputs
    numeric = ".".join([*__version__.split("-")[0].split(".")[:3], "0"])
    name = f"MusicTagEditor-Windows-{arch}-Setup"
    run(
        iscc,
        "/Q",
        f"/DAppVersion={__version__}",
        f"/DAppVersionNumeric={numeric}",
        f"/DAppUserModelId={APP_ID}",
        f"/DAppSourceDir={folder}",
        f"/DOutputDir={RELEASE}",
        f"/DOutputBaseFilename={name}",
        f"/DArch={arch}",
        INSTALLER_SCRIPT,
    )
    outputs.append(RELEASE / f"{name}.exe")
    return outputs


def test_windows_installer(setup: Path) -> None:
    """Install *setup* silently for the current user, check what it installed, self-test the
    installed app, then uninstall it and check that nothing is left.

    Meant for CI machines: it replaces, then removes, a copy installed for this user.
    """
    import winreg

    app_id = re.search(r"^AppId=\{(\{[0-9A-F-]+\})", INSTALLER_SCRIPT.read_text("utf-8"), re.M)
    if app_id is None:
        raise SystemExit(f"No AppId in {INSTALLER_SCRIPT.name}")
    entry = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{app_id[1]}_is1"
    # A per-user install, which needs no administrator rights.
    folder = Path(os.environ["LOCALAPPDATA"]) / "Programs" / APP_NAME
    exe = folder / f"{EXE_NAME}.exe"
    uninstaller = folder / "unins000.exe"
    start_menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    shortcut = start_menu / f"{APP_NAME}.lnk"

    def listed_version() -> str | None:
        """The version "Apps & features" lists for the app, if it lists it."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, entry) as key:
                return str(winreg.QueryValueEx(key, "DisplayVersion")[0])
        except FileNotFoundError:
            return None

    REPORTS.mkdir(parents=True, exist_ok=True)
    print(f"Installer test: {setup.name}", flush=True)
    quiet = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
    run(setup, *quiet, f"/LOG={REPORTS / 'installer-install.log'}")
    problems = [f"missing {path}" for path in (exe, uninstaller, shortcut) if not path.is_file()]
    if (listed := listed_version()) != __version__:
        problems.append(f"Apps & features lists version {listed}, not {__version__}")
    if problems:
        raise SystemExit("Installer test failed: " + "; ".join(problems))
    self_test(exe, f"windows-installed-{machine()}")

    run(uninstaller, *quiet, f"/LOG={REPORTS / 'installer-uninstall.log'}")
    # The uninstaller hands over to a copy of itself and may return before it is done.
    deadline = time.monotonic() + 120
    while (folder.exists() or shortcut.exists() or listed_version()) and (
        time.monotonic() < deadline
    ):
        time.sleep(1)
    leftovers = [str(path) for path in (folder, shortcut) if path.exists()]
    if listed_version() is not None:
        leftovers.append(rf"HKCU\{entry}")
    if leftovers:
        raise SystemExit("Uninstalling left behind: " + ", ".join(leftovers))
    print("Installer test: installed, self-tested and uninstalled cleanly.", flush=True)


# ----------------------------------------------------------------------------- macOS
def package_macos(app: Path) -> list[Path]:
    flavour = {"arm64": "AppleSilicon", "x86_64": "Intel"}[machine()]
    # PyInstaller signed the bundle: ad-hoc, or with MACOS_CODESIGN_IDENTITY (see the spec).
    identity = os.environ.get("MACOS_CODESIGN_IDENTITY")
    run("codesign", "--verify", "--deep", "--strict", app)

    staging = WORK / "dmg"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    run("ditto", app, staging / app.name)
    (staging / "Applications").symlink_to("/Applications")
    dmg = RELEASE / f"MusicTagEditor-macOS-{flavour}.dmg"
    for attempt in range(1, 6):  # hdiutil sometimes fails with "Resource busy" on CI
        try:
            run(
                "hdiutil", "create", "-volname", APP_NAME, "-srcfolder", staging,
                "-fs", "HFS+", "-format", "ULMO", "-ov", dmg,
            )  # fmt: skip
            break
        except subprocess.CalledProcessError:
            if attempt == 5:
                raise
            time.sleep(10)

    if identity:
        run("codesign", "--force", "--timestamp", "--sign", identity, dmg)
        apple_id, team, password = (
            os.environ.get(k) for k in ("APPLE_ID", "APPLE_TEAM_ID", "APPLE_APP_PASSWORD")
        )
        if apple_id and team and password:
            run(
                "xcrun", "notarytool", "submit", dmg, "--apple-id", apple_id,
                "--team-id", team, "--password", password, "--wait",
                secret=True,
            )  # fmt: skip
            run("xcrun", "stapler", "staple", dmg)
    return [dmg]


# ----------------------------------------------------------------------------- Linux
LINUX = ROOT / "packaging" / "linux"
ICON_DIR = ROOT / "src" / "music_tag_editor" / "resources" / "icons"
SVG_ICON = ROOT / "packaging" / "icons" / "app.svg"


def install_desktop_files(usr: Path) -> None:
    """Desktop entry, AppStream metadata and hicolor icons under a ``usr`` prefix."""
    share = usr / "share"
    (share / "applications").mkdir(parents=True, exist_ok=True)
    shutil.copy2(LINUX / f"{APP_ID}.desktop", share / "applications" / f"{APP_ID}.desktop")
    (share / "metainfo").mkdir(parents=True, exist_ok=True)
    shutil.copy2(LINUX / f"{APP_ID}.metainfo.xml", share / "metainfo" / f"{APP_ID}.metainfo.xml")
    for png in sorted(ICON_DIR.glob("app-*.png")):
        size = png.stem.split("-")[1]
        target = share / "icons" / "hicolor" / f"{size}x{size}" / "apps" / f"{APP_ID}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(png, target)
    scalable = share / "icons" / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"
    scalable.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SVG_ICON, scalable)


def package_linux(folder: Path, with_appimage: bool) -> list[Path]:
    arch = machine()
    add_docs(folder)
    outputs = [linux_tarball(folder, arch), linux_deb(folder, arch)]
    if with_appimage:
        outputs.append(linux_appimage(folder, arch))
    return outputs


def linux_tarball(folder: Path, arch: str) -> Path:
    staging = WORK / "tar" / PACKAGE
    shutil.rmtree(staging.parent, ignore_errors=True)
    copy_tree(folder, staging)
    shutil.copy2(LINUX / f"{APP_ID}.desktop", staging / f"{APP_ID}.desktop")
    shutil.copy2(ICON_DIR / "app-256.png", staging / f"{APP_ID}.png")
    tarball = RELEASE / f"MusicTagEditor-Linux-{arch}.tar.gz"
    with tarfile.open(tarball, "w:gz", compresslevel=9) as tar:
        tar.add(staging, arcname=PACKAGE)
    return tarball


def linux_deb(folder: Path, arch: str) -> Path:
    deb_arch = {"x86_64": "amd64", "arm64": "arm64"}[arch]
    root = WORK / "deb" / "root"
    shutil.rmtree(root.parent, ignore_errors=True)
    copy_tree(folder, root / "opt" / PACKAGE)
    (root / "usr" / "bin").mkdir(parents=True)
    (root / "usr" / "bin" / PACKAGE).symlink_to(f"/opt/{PACKAGE}/{EXE_NAME}")
    install_desktop_files(root / "usr")
    doc = root / "usr" / "share" / "doc" / PACKAGE
    doc.mkdir(parents=True)
    shutil.copy2(LINUX / "copyright", doc / "copyright")

    size_kb = sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) // 1024
    control = (LINUX / "control.in").read_text(encoding="utf-8")
    control = control.format(
        package=PACKAGE, version=__version__.replace("-", "~"), arch=deb_arch, size=size_kb
    )
    (root / "DEBIAN").mkdir()
    (root / "DEBIAN" / "control").write_text(control, encoding="utf-8")
    for path in [root, *root.rglob("*")]:  # dpkg wants 0755 directories
        if path.is_dir() and not path.is_symlink():
            path.chmod(0o755)
    deb = RELEASE / f"MusicTagEditor-Linux-{arch}.deb"
    run("dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, deb)
    return deb


def linux_appimage(folder: Path, arch: str) -> Path:
    if arch not in APPIMAGETOOL:
        raise SystemExit(f"No pinned appimagetool for {arch}")
    tool = download(*APPIMAGETOOL[arch], TOOLS / f"appimagetool-{arch}.AppImage")
    runtime = download(*APPIMAGE_RUNTIME[arch], TOOLS / f"runtime-{arch}")

    appdir = WORK / "AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    copy_tree(folder, appdir / "usr" / "lib" / PACKAGE)
    (appdir / "usr" / "bin").mkdir(parents=True)
    (appdir / "usr" / "bin" / PACKAGE).symlink_to(f"../lib/{PACKAGE}/{EXE_NAME}")
    install_desktop_files(appdir / "usr")
    shutil.copy2(LINUX / f"{APP_ID}.desktop", appdir / f"{APP_ID}.desktop")
    shutil.copy2(ICON_DIR / "app-256.png", appdir / f"{APP_ID}.png")
    (appdir / ".DirIcon").symlink_to(f"{APP_ID}.png")
    apprun = appdir / "AppRun"
    apprun.write_text(
        '#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\n'
        f'exec "$HERE/usr/lib/{PACKAGE}/{EXE_NAME}" "$@"\n',
        encoding="utf-8",
    )
    apprun.chmod(0o755)

    image = RELEASE / f"MusicTagEditor-Linux-{arch}.AppImage"
    env = {**os.environ, "ARCH": {"x86_64": "x86_64", "arm64": "aarch64"}[arch]}
    env["APPIMAGE_EXTRACT_AND_RUN"] = "1"  # no FUSE needed to run appimagetool itself
    run(tool, "--no-appstream", "--runtime-file", runtime, appdir, image, env=env)
    return image


# ------------------------------------------------------------------------------ main
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--no-test", action="store_true", help="skip the frozen self-test")
    parser.add_argument("--no-appimage", action="store_true", help="Linux: skip the AppImage")
    parser.add_argument(
        "--test-installer",
        action="store_true",
        help="Windows: install the installer, self-test the installed app and uninstall it "
        "(for CI machines: it replaces a copy installed for this user)",
    )
    args = parser.parse_args()

    started = time.monotonic()
    output = build()
    RELEASE.mkdir(parents=True, exist_ok=True)
    if not args.no_test:
        self_test(frozen_executable(output), f"{sys.platform}-{machine()}")

    if sys.platform == "win32":
        packages = package_windows(output)
        if args.test_installer:
            setup = next((p for p in packages if p.name.endswith("-Setup.exe")), None)
            if setup is None:
                raise SystemExit("No installer to test: Inno Setup (ISCC.exe) was not found")
            test_windows_installer(setup)
    elif sys.platform == "darwin":
        packages = package_macos(output)
    else:
        packages = package_linux(output, with_appimage=not args.no_appimage)
        appimage = next((p for p in packages if p.suffix == ".AppImage"), None)
        if appimage is not None and not args.no_test:
            self_test(appimage, f"appimage-{machine()}", {"APPIMAGE_EXTRACT_AND_RUN": "1"})

    print(f"\nBuilt {APP_NAME} {__version__} in {time.monotonic() - started:.0f} s:")
    for package in packages:
        print(f"  {package.relative_to(ROOT)}  ({package.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
