<p align="center">
  <img src="src/music_tag_editor/resources/icons/app-128.png" width="96" alt="">
</p>

<h1 align="center">Music Tag Editor</h1>

<p align="center">
  Edit the tags, cover art and file names of your whole music library – fast, and with undo.
  <br>
  Free and open source, for Windows, macOS and Linux.
  <br>
  <a href="https://shivathapaa.github.io/Music-Tag-Editor-and-Music-Manager/">Website</a>
</p>

<p align="center">
  <a href="https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/shivathapaa/Music-Tag-Editor-and-Music-Manager?sort=semver"></a>
  <a href="https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/shivathapaa/Music-Tag-Editor-and-Music-Manager/total"></a>
  <a href="https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/images/main-window-dark.png">
    <img src=".github/readme/images/main-window.png" alt="Music Tag Editor showing a music library next to the tag editor" width="900">
  </picture>
</p>

<p align="center">
  From the same developer: <a href="#play-your-library-with-nadira"><b>Nadira</b></a>, a music
  player for the music you own – on Windows, Linux and the web.
</p>

## Download

| System | Download | Notes |
|---|---|---|
| **Windows** 10 (1809) or later, 64-bit | [Installer](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest/download/MusicTagEditor-Windows-x64-Setup.exe) · [Portable zip](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest/download/MusicTagEditor-Windows-x64-Portable.zip) | The installer needs no administrator rights. The portable version keeps its settings next to the app. |
| **macOS** 15 Sequoia or later | [Apple silicon (M1 and later)](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest/download/MusicTagEditor-macOS-AppleSilicon.dmg) · [Intel](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest/download/MusicTagEditor-macOS-Intel.dmg) | Open the disk image and drag the app to Applications. macOS 14 Sonoma (14.4 or later) may work too, but isn't tested. |
| **Linux** x86-64 (Ubuntu 22.04, Debian 12, Fedora 36 or newer) | [AppImage](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest/download/MusicTagEditor-Linux-x86_64.AppImage) · [.deb](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest/download/MusicTagEditor-Linux-x86_64.deb) · [.tar.gz](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/latest/download/MusicTagEditor-Linux-x86_64.tar.gz) | AppImage: make it executable, then run it. |

Every release lists SHA-256 checksums in `SHA256SUMS.txt` and carries a
[build provenance attestation](https://docs.github.com/actions/security-for-github-actions/using-artifact-attestations),
so you can check that a download was built from this repository by GitHub Actions:
`gh attestation verify <file> --repo shivathapaa/Music-Tag-Editor-and-Music-Manager`.

### First launch

The app is not signed with a paid developer certificate yet, so the system asks once:

- **macOS** says the app "cannot be opened" or "could not be verified": open
  **System Settings ▸ Privacy & Security**, scroll down and click **Open Anyway** next to
  Music Tag Editor. (Or, in Terminal: `xattr -dr com.apple.quarantine "/Applications/Music Tag Editor.app"`.)
- **Windows** SmartScreen says "Windows protected your PC": click **More info ▸ Run anyway**.
- **Linux AppImage**: `chmod +x MusicTagEditor-Linux-x86_64.AppImage`, then double-click it or
  run it from a terminal. The `.deb` installs with `sudo apt install ./MusicTagEditor-Linux-x86_64.deb`.

## What it does

- **Opens big libraries quickly.** Tracks appear while the folder is still being read, and the
  window never freezes. A cache makes reopening a library almost instant.
- **Edits one track or hundreds at once.** Select any tracks and edit: fields that differ show
  *‹Multiple values›*, and only the fields you change are written. Changed fields are marked
  until you save.
- **Cover art for every format.** Add, replace, paste, drag in, export or remove artwork.
- **Finds anything instantly.** Search ignores case and accents (`beyonce` finds *Beyoncé*) and
  understands filters such as `artist:queen year:<1980 -live` ([search syntax](#search)).
- **Renames and organizes files from their tags**, with a live preview before anything moves:
  `{albumartist}/{year} - {album}/{track:02} {title}`.
- **Fills in tags from file names**, fixes capitalization, finds and replaces, cleans up spaces
  and numbers tracks.
- **Finds duplicate songs** even when their tags differ slightly ("Song (2021 Remaster)",
  "song feat. Someone"), suggests the best copy to keep, and moves the others to a folder or the
  Trash.
- **Sorts any files by type** into folders (lossless, lossy, images, playlists…).
- **Plays tracks** so you can check what you are tagging.
- **Undoes everything.** Tag edits, renames and moves can be undone – file operations even after
  you restart the app (**Edit ▸ Operation History**).
- **Fits your system:** light and dark mode, native file dialogs, Show in Finder/Explorer.

<p align="center">
  <img src=".github/readme/images/batch-edit.png" alt="Editing four tracks of a compilation at once" width="49%">
  <img src=".github/readme/images/duplicates.png" alt="The Find Duplicates tool" width="49%">
</p>

### Supported formats

MP3 · M4A/M4B (AAC and ALAC) · FLAC · Ogg Vorbis · Opus · WAV · AIFF · WMA · WavPack (WV) ·
Monkey's Audio (APE) · Musepack (MPC) · DSF

Editable fields: title, artist, album, album artist, genre, year/date, track and total tracks,
disc and total discs, composer, BPM, compilation, comment, lyrics and cover art. MP3 files are
written as ID3v2.3 by default for the widest compatibility (ID3v2.4 can be chosen in Settings).

<a id="search"></a>

### Search

| Type | To find |
|---|---|
| `daft punk` | tracks where every word appears (tags, file name or format) |
| `"get lucky"` | an exact phrase |
| `artist:daft` | text in one field: `title` `artist` `album` `albumartist` `genre` `year` `composer` `comment` `lyrics` `file` `folder` `path` `format` |
| `year:>=2000` `bpm:<100` `duration:>5:00` `bitrate:>=320` | numbers, with `<` `<=` `>` `>=` `=` (`year`, `track`, `disc`, `bpm`, `bitrate` in kbps, `duration`, `samplerate`) |
| `-live` `-genre:pop` | everything except matches |
| `missing:art` `missing:year` `has:lyrics` | empty or filled-in fields; `art` means cover art |

### Name patterns

Rename Files and Organize into Folders build names from patterns. A field in `{braces}` is
replaced by the tag; text in `[brackets]` is left out when a field inside it is empty;
`{track:02}` pads numbers with zeros; `{albumartist|artist}` falls back to the artist when the
album artist is empty. Fields: `title` `artist` `first_artist` `album` `albumartist`
`first_albumartist` `track` `tracktotal` `disc` `disctotal` `year` `date` `genre` `composer`
`bpm` `format` `filename`. Characters that are not allowed in file names are replaced
automatically, on every system.

### Keyboard shortcuts

| Action | Windows and Linux | macOS |
|---|---|---|
| Open folder | Ctrl+O | ⌘O |
| Add folder | Ctrl+Shift+O | ⇧⌘O |
| Save | Ctrl+S | ⌘S |
| Undo | Ctrl+Z | ⌘Z |
| Find | Ctrl+F | ⌘F |
| Reload | F5 or Ctrl+R | F5 or ⌘R |
| Play / pause | Space | Space |
| Next / previous track | Ctrl+→ / Ctrl+← | ⌘→ / ⌘← |
| Rename files | Ctrl+Shift+N | ⇧⌘N |
| Tag tools | Ctrl+T | ⌘T |
| Show or hide the tag editor | Ctrl+E | ⌘E |
| Activity log | Ctrl+L | ⌘L |
| Show in Explorer / Finder / file manager | Ctrl+Shift+R | ⇧⌘R |
| Move to Recycle Bin / Trash | Delete | ⌘⌫ |

### Privacy

Music Tag Editor works offline. The only network request it makes is an optional check for a
new version, at most once a day: it asks GitHub for the latest release of this repository and
sends nothing about you or your music. Turn it off in **Settings**. The audio player opens
files on your computer only, so a song file cannot make the app go online.

## Play your library with Nadira

<p align="center">
  <a href="https://nadira-music.web.app/"><img src="https://nadira-music.web.app/assets/og/nadira.jpg" alt="Nadira on a computer, a browser, an iPad, an iPhone, two watches, an Android phone and a car's screen, under the words: Play the music you own." width="720"></a>
</p>

[Nadira](https://nadira-music.web.app/) is a music player for the music you own, from the
developer of Music Tag Editor. It builds its library from your files and their tags, so the tags
you fix here are what you browse there: songs, albums, artists, genres, years and folders. No
internet needed, no streaming catalog and no account.

- Gapless playback, crossfade, ReplayGain and a 10-band equalizer
- Synced lyrics from your files or LRCLIB, and an editor to time your own
- Smart playlists, listening insights and Now Playing styles
- Your library, playlists and listening history stay on your device

| System | Get Nadira |
|---|---|
| **Windows** 10 (1809) or later, 64-bit | [Microsoft Store](https://apps.microsoft.com/detail/9P7TQXPVGRX7) |
| **Linux** x86-64 (Debian 12, Ubuntu 22.04, Fedora 36 or newer) | [.deb, .rpm or AppImage](https://nadira-music.web.app/download/#linux) |
| **The web**: Chrome, Edge, Firefox or Safari on a computer | [Open Nadira on the web](https://nadira-app.web.app/) |
| **iPhone, iPad and Mac** | Coming soon to the App Store |
| **Android** | Coming soon to Google Play |

Nadira is free to download, with an optional [Nadira Premium](https://nadira-music.web.app/premium/).
Every platform and download is on [nadira-music.web.app/download](https://nadira-music.web.app/download/).

## Build from source

You need [uv](https://docs.astral.sh/uv/); it installs the right Python and everything else.

```sh
git clone https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager.git
cd Music-Tag-Editor-and-Music-Manager
uv run music-tag-editor            # run the app
uv run pytest                      # run the tests
uv run python scripts/build.py     # build the packages for this system into dist/release
```

Before sending a change, make sure `uv run ruff check .`, `uv run ruff format --check .`,
`uv run mypy` and `uv run pytest` pass. Commit messages follow
[Conventional Commits](https://www.conventionalcommits.org/) in the form `type(scope): Subject`.

## Coming from version 1 or Music Manager

Version 2 is a complete rewrite in Python and Qt that runs on Windows, macOS and Linux. It keeps
everything version 1 did and fixes its long-standing problems: the window no longer freezes on
large folders (#1), search ignores case (#2), clearing a field really removes the tag, cover art
can be added to files that had none, and file tools show a preview and can be undone.

The "Music Manager", "Filter Files" and "Filter Duplicates" windows, which started out as the
separate Music Manager app, became **Organize into Folders**, **Sort Files by Type** and **Find
Duplicates**, each with a button on the toolbar. The source code of version 1 and of Music
Manager remains in the git history.

## Roadmap

- Look up tags and cover art on MusicBrainz
- Packages for winget, Homebrew and Flathub
- Signed and notarized builds
- Native builds for Windows on Arm and Linux on Arm

Ideas and bug reports are welcome in [Issues](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/issues).

## License

Music Tag Editor is free software, released under the
[GNU General Public License v3.0 or later](LICENSE). The builds include Qt, FFmpeg, Python and
other open-source components under their own licences; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
