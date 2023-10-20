import os
import tkinter as tk
from tkinter import ttk
from tkinter import filedialog
import mutagen
from mutagen.easyid3 import EasyID3

class MusicMetadataEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Music Metadata Editor")
        self.folder_path = None  # Store the selected folder path

        # Define a mapping of common metadata keys to format-specific keys
        self.metadata_key_mapping = {
            "Title": "title",
            "Album": "album",
            "Album Artist": "albumartist",
            "Artist": "artist",
            "Genre": "genre",
            "Composer": "composer",
            "Comment": "comment",
            "Track Number": "tracknumber",
            "Total Tracks": "tracktotal",
            "Disc": "discnumber",
            "Total Discs": "disctotal",
            "Year": "date",
            "Duration": "duration",
            "Bitrate": "bitrate",
            "Bit-Depth": "bits_per_sample",
            "Sample Rate": "sample_rate",
            "Filesize": "filesize",
        }

        self.initialize_ui()

    def initialize_ui(self):
        # Set window size to 90% of screen height and width
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        window_width = int(0.9 * screen_width)
        window_height = int(0.9 * screen_height)
        self.root.geometry(f"{window_width}x{window_height}")

        # Create a Frame to hold the buttons and folder path display
        button_frame = ttk.Frame(self.root)
        button_frame.grid(row=0, column=0, sticky='w')

        # Create the "Select Folder" button
        select_folder_button = ttk.Button(button_frame, text="Select Folder", command=self.select_folder)
        select_folder_button.grid(row=0, column=0, padx=10, pady=10, sticky='w')

        # Create a read-only text box to display the selected folder path
        self.folder_path_display = ttk.Entry(button_frame, state='readonly', width=60)
        self.folder_path_display.grid(row=0, column=1, padx=10, pady=10, sticky='w')

        # Create a Treeview widget to display music file information
        self.tree = ttk.Treeview(self.root, columns=("Title", "Artist", "Album", "Track Number", "Album Artist", "Type"))
        self.tree.grid(row=1, column=0, columnspan=2, sticky='nsew')

        # Set column headings for the Treeview
        headings = ["File Name", "Title", "#", "Artist", "Album", "Album Artist", "Type"]
        column_widths = [180, 150, 7, 150, 150, 150, 20]  # Adjust the column widths as needed
        column_anchors = ['w', 'w', 'center', 'w', 'w', 'w', 'center']  # Adjust column anchors for alignment
        for i, heading in enumerate(headings):
            self.tree.heading(f"#{i}", text=heading)
            self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i])

        # Create a frame for tag editing
        tag_frame = ttk.Frame(self.root)
        tag_frame.grid(row=1, column=2, sticky='nsew')

        # Create label and entry widgets for editable information
        editable_labels = ["Title", "Album", "Album Artist", "Artist", "Genre", "Composer", "Comment"]
        additional_editable_labels = ["Track Number", "Total Tracks", "Disc", "Total Discs", "Year"]
        non_editable_labels = ["Duration", "Bitrate", "Bit-Depth", "Sample Rate", "Filesize"]

        self.editable_entries = {}
        row = 0
        for label in editable_labels:
            label_widget = ttk.Label(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w')
            entry_widget = ttk.Entry(tag_frame, width=40)
            entry_widget.grid(row=row, column=1, columnspan=3, sticky='we')
            self.editable_entries[label] = entry_widget
            row += 1

        # Create additional editable entry widgets
        for label in additional_editable_labels:
            label_widget = ttk.Label(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w')
            entry_widget = ttk.Entry(tag_frame, width=10)
            entry_widget.grid(row=row, column=1, columnspan=3, sticky='we')
            self.editable_entries[label] = entry_widget
            row += 1

        # Create non-editable label widgets
        for label in non_editable_labels:
            label_widget = ttk.Label(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w')
            entry_widget = ttk.Label(tag_frame, text="")
            entry_widget.grid(row=row, column=1, columnspan=3, sticky='we')
            self.editable_entries[label] = entry_widget
            row += 1

        # Create a section for "Track Number" and "Total Tracks"
        track_number_label = ttk.Label(tag_frame, text="Track Number")
        track_number_label.grid(row=row, column=0, sticky='w')
        track_number_entry = ttk.Entry(tag_frame, width=10)
        track_number_entry.grid(row=row, column=1, sticky='we')
        total_tracks_label = ttk.Label(tag_frame, text="Total Tracks")
        total_tracks_label.grid(row=row, column=2, sticky='w')
        total_tracks_entry = ttk.Entry(tag_frame, width=10)
        total_tracks_entry.grid(row=row, column=3, sticky='we')
        row += 1

        # Create a section for "Disc" and "Total Discs"
        disc_label = ttk.Label(tag_frame, text="Disc")
        disc_label.grid(row=row, column=0, sticky='w')
        disc_entry = ttk.Entry(tag_frame, width=10)
        disc_entry.grid(row=row, column=1, sticky='we')
        total_discs_label = ttk.Label(tag_frame, text="Total Discs")
        total_discs_label.grid(row=row, column=2, sticky='w')
        total_discs_entry = ttk.Entry(tag_frame, width=10)
        total_discs_entry.grid(row=row, column=3, sticky='we')
        row += 1

        # Create a section for "Year" and "Duration"
        year_label = ttk.Label(tag_frame, text="Year")
        year_label.grid(row=row, column=0, sticky='w')
        year_entry = ttk.Entry(tag_frame, width=10)
        year_entry.grid(row=row, column=1, sticky='we')
        duration_label = ttk.Label(tag_frame, text="Duration")
        duration_label.grid(row=row, column=2, sticky='w')
        duration_entry = ttk.Label(tag_frame, text="")
        duration_entry.grid(row=row, column=3, sticky='we')
        row += 1

        # Create a section for "Bitrate" and "Bit-Depth"
        bitrate_label = ttk.Label(tag_frame, text="Bitrate")
        bitrate_label.grid(row=row, column=0, sticky='w')
        bitrate_entry = ttk.Label(tag_frame, text="")
        bitrate_entry.grid(row=row, column=1, sticky='we')
        bitdepth_label = ttk.Label(tag_frame, text="Bit-Depth")
        bitdepth_label.grid(row=row, column=2, sticky='w')
        bitdepth_entry = ttk.Label(tag_frame, text="")
        bitdepth_entry.grid(row=row, column=3, sticky='we')
        row += 1

        # Create a section for "Sample Rate" and "Filesize"
        samplerate_label = ttk.Label(tag_frame, text="Sample Rate")
        samplerate_label.grid(row=row, column=0, sticky='w')
        samplerate_entry = ttk.Label(tag_frame, text="")
        samplerate_entry.grid(row=row, column=1, sticky='we')
        filesize_label = ttk.Label(tag_frame, text="Filesize")
        filesize_label.grid(row=row, column=2, sticky='w')
        filesize_entry = ttk.Label(tag_frame, text="")
        filesize_entry.grid(row=row, column=3, sticky='we')
        row += 1

        # Create Edit and Save buttons
        edit_button = ttk.Button(tag_frame, text="Edit", command=self.enable_editing)
        edit_button.grid(row=row, column=0, sticky='w')
        save_button = ttk.Button(tag_frame, text="Save", command=self.save_metadata)
        save_button.grid(row=row, column=1, sticky='w')

        # Configure grid column and row weights for resizing
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        self.tree.bind("<<TreeviewSelect>>", self.on_treeview_select)


    def on_treeview_select(self, event):
        # Get the selected item from the Treeview
        selected_item = self.tree.selection()
        if selected_item:
            file_name = self.tree.item(selected_item, 'text')
            file_path = os.path.join(self.folder_path, file_name)
            audio = mutagen.File(file_path, easy=True)
            if audio is not None:
                # Update metadata editor entries with the selected music file's information
                for key, entry_widget in self.editable_entries.items():
                    if key in self.metadata_key_mapping and self.metadata_key_mapping[key] in audio:
                        entry_widget.delete(0, 'end')
                        entry_widget.insert(0, audio[self.metadata_key_mapping[key]][0])
                    elif key == "Duration":
                        entry_widget.config(text=f"{audio.info.length / 60:.2f} seconds")
                    elif key == "Bitrate":
                        entry_widget.config(text=f"{audio.info.bitrate / 1000:.1f} kbps")
                    elif key == "Bit-Depth":
                        entry_widget.config(text=audio.info.bits_per_sample)
                    elif key == "Sample Rate":
                        entry_widget.config(text=f"{audio.info.sample_rate / 1000:.1f} kHz")
                    elif key == "Filesize":
                        entry_widget.config(text=f"{os.path.getsize(file_path) / (1024 * 1024):.2f} MB")
                    elif key in audio:
                        if isinstance(entry_widget, ttk.Entry):
                            entry_widget.delete(0, 'end')
                            entry_widget.insert(0, audio[key][0])
                    else:
                        if isinstance(entry_widget, ttk.Entry):
                            entry_widget.delete(0, 'end')
            else:
                # Reset metadata editor entries if no valid audio file is selected
                for entry_widget in self.editable_entries.values():
                    if isinstance(entry_widget, ttk.Entry):
                        entry_widget.delete(0, 'end')


    def select_folder(self):
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.folder_path = folder_path
            self.folder_path_display.config(state='normal')
            self.folder_path_display.delete(0, 'end')
            self.folder_path_display.insert(0, folder_path)
            self.folder_path_display.config(state='readonly')
            # Clear the Treeview
            for item in self.tree.get_children():
                self.tree.delete(item)
            # Populate the Treeview with music file information
            for root, dirs, files in os.walk(folder_path):
                for file in files:
                    if file.endswith(('.mp3', '.flac', '.wav', '.aif', 'm4a')):  # Adjust for supported file formats
                        file_path = os.path.join(root, file)
                        file_info = self.get_music_file_info(file_path)
                        self.tree.insert("", "end", text=file_info[0], values=file_info[1:])

    def get_music_file_info(self, file_path):
        audio = mutagen.File(file_path, easy=True)
        if audio is not None:
            type_value = audio.mime[0]
            if "/" in type_value:
                type_value = type_value.split("/")[-1]  # Extract file extension
            return (os.path.basename(file_path),
                    audio.get('title', [""])[0],
                    audio.get('tracknumber', [""])[0],
                    audio.get('artist', [""])[0],
                    audio.get('album', [""])[0],
                    audio.get('albumartist', [""])[0],
                    type_value)
        else:
            return (os.path.basename(file_path), "", "", "", "", "", "Unknown")

    def enable_editing(self):
        # Enable the editable entry widgets for tag editing
        for entry_widget in self.editable_entries.values():
            entry_widget.config(state='normal')

    def save_metadata(self):
        # Save the edited metadata
        selected_item = self.tree.selection()
        if selected_item:
            file_name = self.tree.item(selected_item, 'values')[0]
            file_path = os.path.join(self.folder_path, file_name)
            audio = EasyID3(file_path)
            for key, entry_widget in self.editable_entries.items():
                new_value = entry_widget.get()
                if new_value:
                    audio[key] = new_value
            audio.save()
            # Disable the editable entry widgets
            for entry_widget in self.editable_entries.values():
                entry_widget.delete(0, 'end')
                entry_widget.config(state='readonly')

if __name__ == "__main__":
    root = tk.Tk()
    app = MusicMetadataEditor(root)
    root.mainloop()
