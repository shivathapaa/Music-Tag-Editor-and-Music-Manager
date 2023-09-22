import sys
from cx_Freeze import setup, Executable

icon_folder = "images/icons"

build_options = {
    "packages": ["os", "shutil", "re", "Pillow", "tinytag", "customtkinter"],
    "excludes": [],
    "include_files": [(icon_folder, "icons")],
}

exe = Executable(
    script="musicManager.py",
    base="Win32GUI",  # to hide the console window
)

setup(
    name="Music Manager",
    # version="1.1.0",
    description="Helps you manage music more effectively in seconds!",
    options={"build_exe": build_options},
    executables=[exe],
)

# Run by python setup.py build