"""Release bookkeeping, used by the release workflow (standard library only).

    python scripts/release_check.py v2.0.0          # check, then print GitHub step outputs
    python scripts/release_check.py v2.0.0 --notes  # print the release notes (CHANGELOG section)

A tag ``vX.Y.Z`` must match ``__version__``; a release-candidate tag ``vX.Y.Z-rc.N`` builds the
same version as a pre-release for testing. ``CHANGELOG.md`` needs a ``## [X.Y.Z] - date`` section
and the AppStream metadata a ``<release version="X.Y.Z" date="...">`` entry. Until the final
release the date may stay "unreleased"; a final release needs the real date in both places.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "src" / "music_tag_editor" / "__init__.py"
CHANGELOG = ROOT / "CHANGELOG.md"
METAINFO = ROOT / "packaging" / "linux" / "io.github.shivathapaa.MusicTagEditor.metainfo.xml"
REPO = "shivathapaa/Music-Tag-Editor-and-Music-Manager"
_DOWNLOADS = [
    (
        "Windows 10 (1809) or later, 64-bit",
        "`MusicTagEditor-Windows-x64-Setup.exe` (installer) or "
        "`MusicTagEditor-Windows-x64-Portable.zip`",
    ),
    ("macOS 14 or later, Apple silicon (M1 and later)", "`MusicTagEditor-macOS-AppleSilicon.dmg`"),
    ("macOS 14 or later, Intel", "`MusicTagEditor-macOS-Intel.dmg`"),
    (
        "Linux x86-64 (Ubuntu 22.04, Debian 12, Fedora 36 or newer)",
        "`MusicTagEditor-Linux-x86_64.AppImage`, `.deb` or `.tar.gz`",
    ),
]
DOWNLOADS = "\n".join(
    [
        "",
        "## Which file do I need?",
        "",
        "| System | Download |",
        "|---|---|",
        *(f"| {system} | {files} |" for system, files in _DOWNLOADS),
        "",
        "The builds are not signed with paid certificates yet, so macOS and Windows ask once "
        f"before the first launch: see [First launch](https://github.com/{REPO}#first-launch). "
        "`SHA256SUMS.txt` lists the checksums, and "
        f"`gh attestation verify <file> --repo {REPO}` confirms that a file was built from this "
        "repository by GitHub Actions.",
    ]
)
TAG = re.compile(r"^v(?P<version>\d+\.\d+\.\d+)(?P<pre>-(?:alpha|beta|rc)\.\d+)?$")


def app_version() -> str:
    match = re.search(r'^__version__ = "([^"]+)"', INIT.read_text(encoding="utf-8"), re.M)
    if not match:
        raise SystemExit(f"No __version__ in {INIT}")
    return match.group(1)


def changelog_section(version: str) -> str:
    text = CHANGELOG.read_text(encoding="utf-8")
    heading = re.compile(rf"^## \[{re.escape(version)}\][^\n]*\n", re.M)
    start = heading.search(text)
    if start is None:
        raise SystemExit(f"CHANGELOG.md has no '## [{version}]' section")
    end = re.compile(r"^## \[", re.M).search(text, start.end())
    body = text[start.end() : end.start() if end else len(text)]
    body = re.sub(r"^\[[^\]]+\]: \S+\s*$", "", body, flags=re.M)  # link references
    return body.strip()


def changelog_date(version: str) -> str | None:
    """The date in the ``## [X.Y.Z] - YYYY-MM-DD`` heading, if it has one."""
    text = CHANGELOG.read_text(encoding="utf-8")
    match = re.search(rf"^## \[{re.escape(version)}\] - (\d{{4}}-\d{{2}}-\d{{2}})\s*$", text, re.M)
    return match.group(1) if match else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("tag", help="the git tag, e.g. v2.0.0 or v2.0.0-rc.1")
    parser.add_argument("--notes", action="store_true", help="print the release notes")
    args = parser.parse_args()

    match = TAG.match(args.tag)
    if match is None:
        raise SystemExit(f"Tag {args.tag!r} is not vX.Y.Z or vX.Y.Z-rc.N")
    version, pre = match.group("version"), match.group("pre")
    current = app_version()
    if version != current:
        raise SystemExit(f"Tag {args.tag} does not match __version__ = {current!r}")
    notes = changelog_section(version)

    if args.notes:
        if pre:
            print(
                f"**Release candidate for {version}, for testing.** It may change before the "
                "final release; the app does not offer pre-releases as updates.\n"
            )
        print(notes)
        print(DOWNLOADS)
        return 0

    release = re.search(
        rf'<release version="{re.escape(version)}"(?: date="(?P<date>[^"]*)")?',
        METAINFO.read_text(encoding="utf-8"),
    )
    if release is None:
        raise SystemExit(f'{METAINFO.name} has no <release version="{version}"> entry')
    if not pre:
        date = changelog_date(version)
        if date is None:
            raise SystemExit(
                f"Give the release date in CHANGELOG.md: '## [{version}] - YYYY-MM-DD'"
            )
        if release.group("date") != date:
            raise SystemExit(f'Set date="{date}" on the {version} release in {METAINFO.name}')
    print(f"version={version}")
    print(f"prerelease={'true' if pre else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
