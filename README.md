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

### Custom Message-box (customMessageBox.py)

- Messagebox dialog is for the events like success, information, alerts, and errors.
- Every event is informed in the message-box dialog so that you can track each and every step.
- You can easily modify the responses here.

## Installation

### Executable Version

If you have the [executable version](https://github.com/shivathapaa/GUI-for-Music-Manager/releases) of this application (generated using [cx-Freeze](https://pypi.org/project/cx-Freeze/)), simply run the executable file on your computer. You don't need to install Python or any additional packages. You can start without any problem. <br>
For more information visit [here](https://github.com/shivathapaa/GUI-for-Music-Manager).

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

3. **Filter Duplicates**

   - Run `filterDuplicates.py`.
   - Specify the source and destination folders.
   - Select the comparison options (multiple-tags recommended).
   - Click "Filter Duplicates" to filter the duplicate files present in the source folder.

3. **Message box**

   - This is just an extension program for generating custom dialog for different events.
   - You can modify it as you please.

## Screenshots

- Theme is set based on your system default.
- Compact yet powerful! 😉

<p align="center">
  <img src="./images/musicManager.png" alt="Music Manager" width="38%">
  <img src="./images/filterFiles.png" alt="Filter Files" width="33%">
  <img src="./images/filterDuplicates.png" alt="Filter Duplicates" width="27%">
</p>

- A few examples of message-box dialog with different messages.

<p align="center">
  <img src="./images/info_example_1.png" alt="Info dialog" width="23%">
  <img src="./images/success_example_1.png" alt="Success dialog" width="23%">
  <img src="./images/alert_example_1.png" alt="Alert dialog" width="23%">
  <img src="./images/error_example_1.png" alt="Error dialog" width="23%">
</p>


## Usage Instructions/Notes

- This application has been tested with extreme cases to extend, for checking its reliability.
- It has been tested with thousands of similar and dissimilar music files. (Gives 100% accuracy. No doubt!)
  > In spite of the best performance, I still recommend you to ensure that you have a backup copy of your music files before using the application.<br>You should be responsible for your own files.
- If you notice any problem, please raise an [issue](https://github.com/shivathapaa/GUI-for-Music-Manager/issues).

## Acknowledgments

- Special thanks to [TinyTag](https://pypi.org/project/tinytag/), [CustomTkinter](https://customtkinter.tomschimansky.com/) and [cx-Freeze](https://pypi.org/project/cx-Freeze/) for their library.

## Support and Contributions

If you encounter any issues, have feature requests, or would like to contribute to the project, please create an issue or pull request on the [GitHub repository](https://github.com/shivathapaa/musicManagerGUI).

## License

This application is released under the [MIT License](LICENSE).


## Future Updates

- Will add a completely different window for sole tags editor purposes.
- You have something in mind to change or add? I am open to suggestions.

<br>

I hope it will be helpful! Enjoy your music!

---