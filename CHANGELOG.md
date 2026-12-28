# Changelog

All notable changes to Music Tag Editor are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- **Help ▸ Get Nadira, a Music Player** opens the website of Nadira, a music player for the music
  you own, by the same developer. The About box mentions it too.

### Fixed

- On macOS 14.0 to 14.3, which the bundled Qt libraries don't support, macOS now says that the
  app needs macOS 14.4 or later instead of trying to open it.

## [2.0.1] - 2026-12-28

### Changed

- Every tool now has a button on the toolbar: Rename, Organize, Tags from Names, Tag Tools,
  Duplicates and Sort by Type. When the window is too narrow for all of them, the last ones move
  into the toolbar's » menu; the search box always stays.

### Fixed

- On macOS, the File section of the tag editor (format, bitrate, duration, size, date modified
  and location) was empty.

## [2.0.0] - 2026-12-28

A complete rewrite. Music Tag Editor now runs on Windows, macOS and Linux, opens large libraries
without freezing, and can undo everything it does. Installing it changes nothing in your music
files.

### Added

- Builds for **macOS** (Apple silicon and Intel) and **Linux** (AppImage, .deb and .tar.gz), next
  to a **Windows** installer that needs no administrator rights and a portable zip.
- **Batch editing**: select any number of tracks and edit them together. Fields that differ show
  ‹Multiple values›, and only the fields you change are written.
- **Undo** for tag edits, cover art, renames and moves. File operations can be undone even after
  restarting, from **Edit ▸ Operation History**.
- **Search filters** such as `artist:queen year:<1980 -live missing:art`. Search ignores case and
  accents.
- **Organize into Folders** with patterns like `{albumartist}/{year} - {album}/{track:02} {title}`,
  and **Rename Files**, both with a live preview.
- **Tags from File Names**, and **Tag Tools** to fix capitalization, find and replace, clean up
  spaces and number tracks.
- **Find Duplicates** that matches songs even when their tags differ slightly ("Song (2011
  Remaster)", "Song feat. Someone"), suggests the best copy to keep and moves the others to a
  folder or the Trash.
- **Sort Files by Type** for any files (lossless, lossy, images, playlists, documents…).
- Cover art for every format: add, replace, paste, drag in, export or remove.
- An **audio preview player** for every supported format, including ALAC, Opus and WMA. It opens
  files on your computer only, so a song file cannot make the app go online.
- Support for WAV, AIFF, WMA, Opus, WavPack, Monkey's Audio, Musepack and DSF files, besides MP3,
  M4A, FLAC and Ogg Vorbis.
- Editable composer, BPM, compilation, comment, lyrics, and track and disc totals.
- A library cache, so reopening a library only reads the files that changed.
- Light and dark mode, following the system.
- An optional, private **update check** (once a day; turn it off in Settings).

### Changed

- Rewritten in Python and Qt 6 (PySide6) with the Mutagen tag library, replacing Tkinter.
- "Music Manager", "Filter Files" and "Filter Duplicates" became **Organize into Folders**, **Sort
  Files by Type** and **Find Duplicates**. Every file tool shows a preview first, never overwrites
  a file and can be undone.
- Tags are always editable; there is no separate edit mode. Changes are saved together, once per
  file.
- MP3 tags are written as ID3v2.3 by default, for the widest compatibility (ID3v2.4 is a setting).
- Notifications appear in the window instead of pop-ups with sounds, and the startup tips are gone.
- Licensed under the GNU General Public License v3.0 or later.

### Fixed

- The window no longer freezes while a large folder loads: tracks appear as they are read
  ([#1](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/issues/1)).
- Search ignores upper and lower case
  ([#2](https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/issues/2)).
- Clearing a field and saving removes the tag.
- Cover art can be added to files that had none.
- Files with the same name in different folders are edited correctly.
- A damaged file no longer stops a folder from loading; it is marked and skipped.

## [1.0.1] - 2023-11-22

### Added

- Search in the library.

### Fixed

- Stability fixes.

## [1.0.0] - 2023-11-09

First release, for Windows: a tag editor with cover art, and the Music Manager, Filter Files and
Filter Duplicates tools.

[Unreleased]: https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/compare/v2.0.1...HEAD
[2.0.1]: https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/compare/v1.0.1...v2.0.0
[1.0.1]: https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/shivathapaa/Music-Tag-Editor-and-Music-Manager/releases/tag/v1.0.0
