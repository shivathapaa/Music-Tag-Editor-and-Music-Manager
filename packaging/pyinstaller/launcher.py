"""Entry script for the frozen app (PyInstaller needs a script, not a module)."""

import sys

from music_tag_editor.app import main

if __name__ == "__main__":
    sys.exit(main())
