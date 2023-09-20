# Music Collection Manager

## Overview

The Music Collection Manager is a Python-based desktop application that allows you to manage and organize your music collection. It provides a user-friendly interface for renaming music files, filtering files based on extensions, finding duplicates, and moving them to a different folder.

This application consists of three main components:

- **musicManager.py:** This is the main application that allows you to rename music files based on various formats and manage your music collection. It is the main GUI, you can access the other two from this.
- **filterMusic.py:** This is a utility that helps you filter and move files from one folder to another based on custom file extensions.
- **filterDuplicates.py:** This is a utility that helps you filter and move duplicate files from one folder to another based on comparisons done using metadata (more reliable).

## Features

### Music Collection Manager (musicManager.py)

- Rename music files using customizable naming formats.
     - Title
     - Title - Artist
     - Artist - Title
     - Title - Album
     - Title - Album Artist
- Organize music files into folders based on,
     - Artist
     - Album
     - Album Artist
- You can choose to keep the *Track Number* when renaming the file.
- Handle various music file types, including .mp3, .flac, .wav, .aif, .m4a, and more.
- Detailed feedback and error messages.
- User-friendly GUI with options to select source and destination folders.

### File Filter (filterMusic.py)

- Filter files from a source folder based on custom file extensions.
- Move filtered music files to a specified destination folder.
- Provides feedback on file operations, including skipped files.
- User-friendly GUI with an option to add your own custom extension.

### Filter Duplicates (filterDuplicates.py)

- Filters music files by selecting different comparison options. It mainly uses the metadata of the file rather than the filename. You get to choose from the following options:
  - Title
  - Artist
  - Album
  - Album Artist
  - Title and Artist
  - Title and Album
  - Title and Album Artist
- This script can handle a wide range of music file types, ensuring compatibility with popular formats like .mp3, .flac, .wav, .aif, .m4a, and more.
- The script provides detailed feedback and error messages, keeping you informed about the progress of the filtering process.
- User-friendly GUI making it accessible to users of all experience levels.

> **Note:** *Think Twice before choosing a single tag option for this filter operation.*

This filterDuplicates.py does not check for the extensions while comparing, so I recommend first to filter files using the program [File Filter](###filefilter\(filterMusic.py\)) if necessary.

## Installation

### Executable Version

If you have the executable version of this application (generated using cx_Freeze), simply run the executable file on your computer. You don't need to install Python or any additional packages.

### Source Code Version

If you have the source code version, follow these steps:

1. **Install Python:** Make sure you have Python 3.x installed on your computer.

2. **Install Required Packages:** Open a terminal/command prompt, navigate to the project folder, and run the following command to install the required packages:

   ```bash
   pip install -r requirements.txt
   ```
3. **Run the Application:** Run musicManager.py to open the Music Collection Manager application. You can access all three files from the single musicManager.py's GUI.

## How to Use

1. **Music Collection Manager**

   - Run `musicManager.py`.
   - Select the source and destination folders for your music collection.
   - Choose file naming formats, separators, and folder naming options.([refer above](###music-collection-manager-\(musicmanager.py\)))
   - Click "Click to rename and manage!" to organize your music collection.
   > This is the main GUI, so you can run the other two from this when the other two files are present in the same directory.

2. **Music File Filter**

   - Run `filterMusic.py`.
   - Specify the source and destination folders.
   - Add custom file extensions to filter (e.g., mp3, flac, txt, docs, etc.).
   - Click "Click to Filter Files" to move the selected files.

2. **Filter Duplicates**

   - Run `filterDuplicates.py`.
   - Specify the source and destination folders.
   - Select the comparison options (multiple-tags recommended).
   - Click "Filter Duplicates" to filter the duplicate files present in the source folder.

## Note

- Ensure that you have backup copies of your music files before using the application, especially when renaming and moving files.

## Screenshots

- Don't judge by the looks!😉
<p align="center">
  <img src="./images/musicManager.png" alt="Music Manager" width="37%">
  <img src="./images/filterFiles.png" alt="Filter Files" width="29%">
  <img src="./images/filterFiles.png" alt="Filter Duplicates" width="29%">
</p>


## Acknowledgments

- Special thanks to [TinyTag](https://pypi.org/project/tinytag/) for their library.

## Support and Contributions

If you encounter any issues, have feature requests, or would like to contribute to the project, please create an issue or pull request on the [GitHub repository](https://github.com/shivathapaa/musicManagerGUI).

## License

This application is released under the [MIT License](LICENSE).


## Future Updates

- I am open to suggestions.

<br>

I hope it will be helpful! Enjoy your music!

---