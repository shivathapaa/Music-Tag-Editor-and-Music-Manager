import os
import io
import re
import shutil

# tkinter and customtkinter for ui
import customtkinter
import tkinter as tk
from tkinter import ttk
from tkinter import filedialog
from customtkinter import filedialog
from customMessageBox import CustomMessageBox
# for image view
from PIL import Image, ImageTk
# library for music
import taglib # for all tags all types
import eyed3  # for cover art MP3 files
import mutagen # for cover art of flac, wav, aif
from tinytag import TinyTag
from mutagen import File
from mutagen.flac import FLAC
from mutagen.id3 import APIC


class MusicMetadataEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Music Metadata Editor")
        self.folder_path = None  # Store the selected folder path
        self.tag_frame_visible = True
        self.renamed_music_folder = None
        self.path_of_music_manager = None
        self.flag_music_manager_frame = False

        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")
        self.album_art_data = None
        self.editable_flag = False  # Add an editable flag
        self.supported_formats = ["mp3", "flac", "wav", "aif", "m4a"]
        self.counter = 0

        # Define a mapping of metadata keys to format-specific keys
        self.metadata_key_mapping = {
            "Title": "title",
            "Album": "album",
            "Album Artist": "albumartist",
            "Artist": "artist",
            "Genre": "genre",
            "Composer": "composer",
            "Comment": "comment",
            "Track": "tracknumber",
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
        folder_selection = customtkinter.CTkFrame(self.root)
        folder_selection.grid(row=0, column=0, sticky='w')

        # Create the "Select Folder" button
        select_folder_button = customtkinter.CTkButton(folder_selection, text="Select Folder", command=self.select_folder)
        select_folder_button.grid(row=0, column=0, padx=10, pady=10)

        # Create a read-only text box to display the selected folder path
        self.folder_path_display = customtkinter.CTkEntry(folder_selection, state='readonly', width=400)
        self.folder_path_display.grid(row=0, column=1, padx=10, pady=10, sticky='nsew')

        # Create a button to show/hide tag_frame or Music Manager
        toggle_button = customtkinter.CTkButton(folder_selection, text="Music Manager", command=self.toggle_tag_frame)
        toggle_button.grid(row=0, column=2, padx=10, pady=10, sticky='w')

        # Create a button to show/hide tag_frame or Filter Music
        toggle_button = customtkinter.CTkButton(folder_selection, text="Filter Music")
        toggle_button.grid(row=0, column=3, padx=10, pady=10, sticky='w')

        # Create a button to show/hide tag_frame or Filter Duplicates
        toggle_button = customtkinter.CTkButton(folder_selection, text="Filter Duplicates")
        toggle_button.grid(row=0, column=4, padx=10, pady=10, sticky='w')

        # Create a PanedWindow to hold the Treeview
        self.paned_window = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        # paned_window.minsize(width=100)
        self.paned_window.grid(row=1, column=0, columnspan=2, sticky='nsew', padx=10, pady=(5, 25))

        bg_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkFrame"]["fg_color"])
        text_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkLabel"]["text_color"])
        selected_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkButton"]["fg_color"])

        style = ttk.Style()
        style.theme_use('default')
        style.configure("Treeview", headings=bg_color, background=bg_color, foreground=text_color, fieldbackground=bg_color, borderwidth=0)
        style.map('Treeview', background=[('selected', bg_color)], foreground=[('selected', selected_color)])

        # Create a Treeview widget to display music file information
        self.tree = ttk.Treeview(self.paned_window, columns=("", "", "", "", "", ""))
        self.paned_window.add(self.tree, weight=4)

        # Add vertical scrollbar
        tree_y_scrollbar = customtkinter.CTkScrollbar(self.tree, orientation="vertical", command=self.tree.yview, fg_color=bg_color, border_spacing=5)
        self.tree.configure(yscrollcommand=tree_y_scrollbar.set)
        tree_y_scrollbar.pack(side="right", fill="y",pady=(0, 0))

        # Add horizontal scrollbar
        tree_x_scrollbar = customtkinter.CTkScrollbar(self.tree, orientation="horizontal", command=self.tree.xview, fg_color=bg_color, border_spacing=5)
        self.tree.configure(xscrollcommand=tree_x_scrollbar.set)
        tree_x_scrollbar.pack(side="bottom", fill="x")

        # Column headings for the Treeview
        headings = ["File Name", "Title", "#", "Artist", "Album", "Album Artist", "Type"]
        column_widths = [180, 160, 30, 160, 160, 170, 70]
        column_anchors = ['w', 'w', 'center', 'w', 'w', 'w', 'center']  # Column anchors for alignment
        # total_width = sum(column_widths)
        for i, heading in enumerate(headings):
            self.tree.heading(f"#{i}", text=heading, command=lambda col=i: self.sort_treeview(col, False))
            # self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=False)
            if i == len(headings) - 1:
                self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=True)      
            else:
                self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=False)

        # reference event for updating and saving for the frame switch/toggle
        self.event_binding_selection_treeview = self.tree.bind("<<TreeviewSelect>>", self.on_treeview_select)

        # self.metadata_editor_window_frame()
        # self.music_manager_window_frame()

        # Configure grid column and row weights for resizing
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        # Add weights to the PanedWindow's components for resizing
        self.paned_window.grid_rowconfigure(0, weight=1)
        self.paned_window.grid_columnconfigure(1, weight=1)
        self.paned_window.grid_columnconfigure(0, weight=8)

        self.toggle_tag_frame()

        # self.tree.bind("<<TreeviewSelect>>", self.on_treeview_select)
        
        # Ends the Treeview part
        # ------------------------------------------

    def metadata_editor_window_frame(self):
        # Create a frame for tag editing and add it to the PanedWindow  
        self.tag_frame = customtkinter.CTkFrame(self.paned_window)
        self.paned_window.add(self.tag_frame)

        # Create label and entry widgets for editable and non-editable information
        editable_labels = ["Filename", "Title", "Album", "Album Artist", "Artist", "Genre", "Composer", "Comment"]
        left_editable_labels = ["Track", "Disc"]
        right_editable_labels = ["Total Tracks", "Total Discs"]
        left_non_editable_labels = ["Bitrate", "Sample Rate"]
        right_non_editable_labels = ["Bit-Depth", "Filesize"]

        # List of labels 
        self.complete_editable_labels = ["Year"] + editable_labels + left_editable_labels + right_editable_labels
        self.exclude_labels = ["Duration"] + left_non_editable_labels + right_non_editable_labels

        self.editable_entries = {}
        font_for_all = ("Helvetica", 11.5)
        row = 0
        for label in editable_labels:
            label_widget = customtkinter.CTkLabel(self.tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
            entry_widget = customtkinter.CTkEntry(self.tag_frame, font = font_for_all)
            entry_widget.grid(row=row, column=1, columnspan=3, sticky='we', padx=(5, 17), pady=2)
            self.editable_entries[label] = entry_widget
            row += 1

        for index in range(min(len(left_editable_labels), len(right_editable_labels))):
            label = left_editable_labels[index]
            inner_label = right_editable_labels[index]

            label_widget = customtkinter.CTkLabel(self.tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
            entry_widget = customtkinter.CTkEntry(self.tag_frame, font = font_for_all)
            entry_widget.grid(row=row, column=1, sticky='we', padx=(5, 5), pady=2)
            self.editable_entries[label] = entry_widget

            inner_label_widget = customtkinter.CTkLabel(self.tag_frame, text=inner_label)
            inner_label_widget.grid(row=row, column=2, sticky='w', padx=2, pady=2)
            inner_entry_widget = customtkinter.CTkEntry(self.tag_frame, font = font_for_all)
            inner_entry_widget.grid(row=row, column=3, sticky='we', padx=(5, 17), pady=2)
            self.editable_entries[inner_label] = inner_entry_widget
            row += 1

        # Create a section for "Year" and "Duration"
        year_label = customtkinter.CTkLabel(self.tag_frame, text="Year")
        year_label.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
        year_entry = customtkinter.CTkEntry(self.tag_frame, font = font_for_all)
        year_entry.grid(row=row, column=1, sticky='we', padx=(5, 5), pady=2)
        duration_label = customtkinter.CTkLabel(self.tag_frame, text="Duration")
        duration_label.grid(row=row, column=2, sticky='w', padx=2, pady=2)
        duration_entry = customtkinter.CTkLabel(self.tag_frame, text="", font = font_for_all)
        duration_entry.grid(row=row, column=3, sticky='we', padx=(0, 17), pady=2)
        self.editable_entries["Year"] = year_entry
        self.editable_entries["Duration"] = duration_entry
        row += 1

        for index in range(min(len(left_non_editable_labels), len(right_non_editable_labels))):
            label = left_non_editable_labels[index]
            inner_label = right_non_editable_labels[index]

            label_widget = customtkinter.CTkLabel(self.tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
            entry_widget = customtkinter.CTkLabel(self.tag_frame, text="", font = font_for_all)
            entry_widget.grid(row=row, column=1, sticky='we', padx=(0, 5), pady=2)
            self.editable_entries[label] = entry_widget

            inner_label_widget = customtkinter.CTkLabel(self.tag_frame, text=inner_label)
            inner_label_widget.grid(row=row, column=2, sticky='w', padx=2, pady=2)
            inner_entry_widget = customtkinter.CTkLabel(self.tag_frame, text="", font = font_for_all)
            inner_entry_widget.grid(row=row, column=3, sticky='we', padx=(0, 17), pady=2)
            self.editable_entries[inner_label] = inner_entry_widget
            row += 1

        # Create the "Album Art" view and button
        self.album_art_label = customtkinter.CTkLabel(self.tag_frame,  text="")
        self.album_art_label.grid(row=row, columnspan=4, rowspan=5, sticky='nsew', ipadx=20, ipady=30, pady=(0, 0))
        row += 5

        album_art_button = customtkinter.CTkButton(self.tag_frame, text="Select Album Art", command=self.select_album_art)
        album_art_button.grid(row=row, column=1, columnspan=2, sticky='e', pady=(0, 5))
        row += 1

        # Create Edit and Save buttons
        self.edit_button = customtkinter.CTkButton(self.tag_frame, text="Edit Tags", command=self.enable_editing)
        self.edit_button.grid(row=row, column=0, columnspan=2, sticky='nsew', padx=(17, 7), pady=3)
        save_button = customtkinter.CTkButton(self.tag_frame, text="Save", command=self.save_metadata)
        save_button.grid(row=row, column=2, columnspan=2, sticky='nsew', padx=(7, 17), pady=3)


        # Configure the grid column and row weights for resizing
        self.tag_frame.grid_rowconfigure(19, weight=1)  # Make the rows expand vertically
        self.tag_frame.grid_columnconfigure((1, 3), weight=1)  # Make the column 1 expand ,3 horizontally
        for row_index in range(20):
            self.tag_frame.grid_rowconfigure(row_index, weight=1)

        if self.event_binding_selection_treeview:
            self.on_treeview_select(self.event_binding_selection_treeview)
            
        # Ends the ui part
        # ------------------------------------------

    def sort_treeview(self, col, reverse):
        # Exclude "Type" column from sorting
        if col == 6:  # Adjust the column index accordingly
            return

        items = [(self.tree.set(item, col), item) for item in self.tree.get_children('')]
        items.sort(reverse=reverse)

        # Rearrange items in sorted positions
        for index, (val, item) in enumerate(items):
            self.tree.move(item, '', index)

        # Reverse sort next time
        self.tree.heading(col, command=lambda: self.sort_treeview(col, not reverse))


    def select_album_art(self):
        file_types = [("Image files", "*.jpg;*.jpeg;*.png")]
        album_art_path = filedialog.askopenfilename(filetypes=file_types)

        # Ensure the selected file is an image
        if album_art_path and not album_art_path.lower().endswith((".jpg", ".jpeg", ".png")):
            print("Please select a valid image file.")
        else:
            if album_art_path:
                with open(album_art_path, 'rb') as album_art_file:
                    self.album_art_data = album_art_file.read()
                    # Display the album art in the album_art_label
                    if self.album_art_data:
                        cover_art_image = Image.open(io.BytesIO(self.album_art_data))
                        photo = customtkinter.CTkImage(light_image=cover_art_image, dark_image=cover_art_image, size=(150, 150))
                        self.album_art_label.configure(image=photo)
                        self.album_art_label.image = photo  # Keep a reference
                    else:
                        self.album_art_label.configure(image=None)
                        self.album_art_label.image = None  # Remove the reference


    def on_treeview_select(self, event):
        # Get the selected item from the Treeview
        selected_item = self.tree.selection()
        self.add_trk_disc_total = False
        self.add_trk_disc_total_mp3 = False

        for entry_widget in self.editable_entries.values():
            entry_widget.configure(state='normal')

        if selected_item:
            # self.editable_flag = not self.editable_flag

            file_name = self.tree.item(selected_item, 'text')
            for root, dirs, files in os.walk(self.folder_path):
                if file_name in files:
                    file_path = os.path.join(root, file_name)
                    # found the file, break out of the loop
                    break
            else:
                print(f"File '{file_name}' not found in the directory tree.")
            
            audio = mutagen.File(file_path, easy=True)
            extract_metadata = self.get_metadata(file_path)

            update_entries = ["Title", "Album", "Album Artist", "Artist", "Genre", "Composer", "Comment", "Track", "Disc", "Total Tracks", "Year", "Total Discs"]

            if audio is not None:
                album_art_data = None

                # Extract album art from MP3 using eyeD3
                if audio.filename.endswith(".mp3"):
                    audiofile = eyed3.load(audio.filename)
                    if audiofile.tag and audiofile.tag.images:
                        album_art_data = audiofile.tag.images[0].image_data
                # Extract album art from FLAC using mutagen
                elif audio.filename.endswith(".flac"):
                    audiofile = mutagen.flac.FLAC(audio.filename)
                    if audiofile.pictures:
                        album_art_data = audiofile.pictures[0].data
                elif 'APIC:' in audio:
                    album_art_data = audio['APIC:'].data
                else:
                    print("Message: Album art not found or cannot be accessed.")
                    self.album_art_label.configure(image=None)
                    self.album_art_label.image = None

                if album_art_data:
                    image = Image.open(io.BytesIO(album_art_data))
                    photo = customtkinter.CTkImage(light_image=image, dark_image=image, size=(150, 150))
                    self.album_art_label.configure(image=photo)
                    self.album_art_label.image = photo
                else:
                    # Clear the label if no album art is found in the ID3 tags
                    self.album_art_label.configure(image=None)
                    self.album_art_label.image = None

                # Update metadata editor entries with the selected music file's information
                for key, entry_widget in self.editable_entries.items():
                    if key in self.metadata_key_mapping and key in extract_metadata and key in update_entries:
                        entry_widget.delete(0, 'end')
                        entry_widget.insert(0, extract_metadata[key])
                    elif key == "Duration":
                        entry_widget.configure(text=extract_metadata[key])
                    elif key == "Filename":
                        entry_widget.delete(0, 'end')
                        entry_widget.insert(0, os.path.splitext(file_name)[0])
                    elif key == "Bitrate":
                        entry_widget.configure(text=extract_metadata[key])
                    elif key == "Bit-Depth":
                        try:
                            # entry_widget.configure(text=extract_metadata[key])
                            entry_widget.configure(text=audio.info.bits_per_sample)
                        except:
                            entry_widget.configure(text="")
                            print("My warning:-> Couldn't extract Bit-Depth.")
                    elif key == "Sample Rate":
                        # entry_widget.configure(text=f"{extract_metadata[key]} kHz")
                        entry_widget.configure(text=f"{audio.info.sample_rate / 1000:.1f} kHz")
                    elif key == "Filesize":
                        entry_widget.configure(text=f"{os.path.getsize(file_path) / (1024 * 1024):.2f} MB")
                    elif key in audio:
                        if isinstance(entry_widget, customtkinter.CTkEntry):
                            entry_widget.delete(0, 'end')
                            entry_widget.insert(0, audio[key][0])
                    elif key in extract_metadata:
                        if isinstance(entry_widget, customtkinter.CTkEntry):
                            entry_widget.delete(0, 'end')
                            entry_widget.insert(0, audio[key][0])
                    else:
                        if isinstance(entry_widget, customtkinter.CTkEntry):
                            entry_widget.delete(0, 'end')

                for label, entry_widget in self.editable_entries.items():
                    if label in self.complete_editable_labels:
                        entry_widget.configure(state='readonly')

                self.edit_button.configure(text="Edit tags")

            else:
                # Reset metadata editor entries and clear the album art label
                for entry_widget in self.editable_entries.values():
                    entry_widget.delete(0, 'end')
                self.album_art_label.configure(image=None)
                self.album_art_label.image = None


    def select_folder(self):
        folder_path = "G:/musictotest"
        # folder_path = filedialog.askdirectory()
        if folder_path:
            self.folder_path = folder_path
            self.folder_path_display.configure(state='normal')
            self.folder_path_display.delete(0, 'end')
            self.folder_path_display.insert(0, folder_path)
            self.folder_path_display.configure(state='readonly')

            # pass folder path for music manager
            self.music_folder_path_pass = folder_path
            self.folder_path_pass(folder_path)

            # Clear the Treeview
            for item in self.tree.get_children():
                self.tree.delete(item)

            # Populate the Treeview with music file information
            for root, dirs, files in os.walk(folder_path):
                for file in files:
                    if any(file.endswith("." + format) for format in self.supported_formats):
                        file_path = os.path.join(root, file)
                        file_info = self.get_music_file_info(file_path)
                        self.tree.insert("", "end", text=file_info[0], values=file_info[1:])


    def get_metadata(self, file_path):
        try:
            song = taglib.File(file_path)
            # Extract track number and total tracks
            track_number, total_tracks = (song.tags.get("TRACKNUMBER", [""])[0].split('/') if song.tags.get("TRACKNUMBER") and '/' in song.tags.get("TRACKNUMBER", [""])[0] else [song.tags.get("TRACKNUMBER", [""])[0], ""]) if song.tags.get("TRACKNUMBER") else ("", "")
            
            # Extract disc number and total discs
            disc_number, total_discs = (song.tags.get("DISCNUMBER", [""])[0].split('/') if song.tags.get("DISCNUMBER") and '/' in song.tags.get("DISCNUMBER", [""])[0] else [song.tags.get("DISCNUMBER", [""])[0], ""]) if song.tags.get("DISCNUMBER") else ("", "")

            file_size = f"{os.path.getsize(file_path) / (1024 * 1024):.2f} MB"
            duration = f"{song.length / 60:.2f} sec"
            bitrate = f"{song.bitrate} kbps"            
            metadata = {
                "Title": song.tags.get("TITLE", [""])[0] if "TITLE" in song.tags else "",
                "Album": song.tags.get("ALBUM", [""])[0] if "ALBUM" in song.tags else "",
                "Album Artist": song.tags.get("ALBUMARTIST", [""])[0] if "ALBUMARTIST" in song.tags else "",
                "Artist": song.tags.get("ARTIST", [""])[0] if "ARTIST" in song.tags else "",
                "Genre": song.tags.get("GENRE", [""])[0] if "GENRE" in song.tags and song.tags.get("GENRE") else "",
                "Composer": song.tags.get("COMPOSER", [""])[0] if "COMPOSER" in song.tags and song.tags.get("COMPOSER") else "",
                "Track": track_number,
                "Total Tracks": total_tracks,
                "Disc": disc_number,
                "Total Discs": total_discs,
                "Year": song.tags.get("DATE", [""])[0] if "DATE" in song.tags else "",
                "Comment": song.tags.get("COMMENT", [""])[0] if "COMMENT" in song.tags else "",
                "Bitrate": bitrate,
                "Bit-Depth": "use Tinytag",
                "Duration": duration,
                "Filesize": file_size,
                "Sample Rate": "use Tinytag",
            }
            return metadata
        except Exception as e:
            print("!!!!Exception Occured!!!!")
            print(f"Error: {str(e)}")
            return ("Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown")


    def get_music_file_info(self, file_path):
        file_name = os.path.basename(file_path)
        file_ext = file_name.split(".")[-1].lower()

        if file_ext not in self.supported_formats:
            return (file_name, "", "", "", "", "", "Unknown")
        
        extract_metadata = self.get_metadata(file_path)

        title = extract_metadata.get('Title')
        track_number = extract_metadata.get('Track')
        artist = extract_metadata.get('Artist')
        album = extract_metadata.get('Album')
        album_artist = extract_metadata.get('Album Artist')

        return (file_name, title, track_number, artist, album, album_artist, file_ext)


    def enable_editing(self):
        self.editable_flag = not self.editable_flag  # Toggle the editable flag and set entry widgets accordingly
        state_of_entry = self.editable_entries["Title"].cget("state")

        if state_of_entry == "readonly":
            self.edit_button.configure(text="Cancel")
            # Enable the editable entry widgets for tag editing
            for entry_widget in self.editable_entries.values():
                entry_widget.configure(state='normal')
        elif state_of_entry == "normal":
            self.edit_button.configure(text="Edit tags")
            for label, entry_widget in self.editable_entries.items():
                if label in self.complete_editable_labels:
                    entry_widget.configure(state='readonly')


    def update_metadata(self, file_path, metadata):
        try:
            song = taglib.File(file_path)

            if "Title" in metadata:
                song.tags["TITLE"] = [metadata["Title"]]
            if "Album" in metadata:
                song.tags["ALBUM"] = [metadata["Album"]]
            if "Album Artist" in metadata:
                song.tags["ALBUMARTIST"] = [metadata["Album Artist"]]
            if "Artist" in metadata:
                song.tags["ARTIST"] = [metadata["Artist"]]
            if "Genre" in metadata:
                song.tags["GENRE"] = [metadata["Genre"]]
            if "Composer" in metadata:
                song.tags["COMPOSER"] = [metadata["Composer"]]
            if "Track" in metadata:
                track_total_value = self.editable_entries["Total Tracks"].get()
                track_number = f"{metadata['Track']}"
                if track_total_value:
                    if track_number:
                        # Remove all white spaces from the string
                        track_number = track_number.replace(" ", "")
                        if track_number.isdigit():
                            track_number = f"{track_number}"
                        else:
                            track_number = ""
                            print("Disc number not valid or not entered.")

                    # Remove all white spaces from the string
                    track_total_value = track_total_value.replace(" ", "")
                    if track_total_value.isdigit() and int(track_total_value) > 0:
                        track = f"{track_number}/{track_total_value}"
                    elif track_number:
                            # Remove all white spaces from the string
                            track_number = track_number.replace(" ", "")
                            if track_number.isdigit():
                                track = f"{track_number}"
                    else:
                        track = ""
                        print("Track number not valid or  not entered.")
                elif track_number:
                        # Remove all white spaces from the string
                        track_number = track_number.replace(" ", "")
                        if track_number.isdigit():
                            track = f"{track_number}"
                        else:
                            track = ""
                            print("Track number not valid or not entered.")
                else:
                    track = ""
                    print("Track number not valid or not entered.")
                    
                song.tags["TRACKNUMBER"] = [track]
            if "Disc" in metadata:
                disc_total_value = self.editable_entries["Total Discs"].get()
                disc_number = f"{metadata['Disc']}"
                if disc_total_value:
                    if disc_number:
                        # Remove all white spaces from the string
                        disc_number = disc_number.replace(" ", "")
                        if disc_number.isdigit():
                            disc_number = f"{disc_number}"
                        else:
                            disc_number = ""
                            print("Disc number not valid or not entered.")  

                    # Remove all white spaces from the string
                    disc_total_value = disc_total_value.replace(" ", "")
                    if disc_total_value.isdigit() and int(disc_total_value) > 0:
                        disc = f"{disc_number}/{disc_total_value}"
                    elif disc_number:
                        # Remove all white spaces from the string
                        disc_number = disc_number.replace(" ", "")
                        if disc_number.isdigit():
                            disc = f"{disc_number}"
                    else:
                        disc = ""
                        print("Disc number not valid or not entered.")
                elif disc_number:
                    # Remove all white spaces from the string
                    disc_number = disc_number.replace(" ", "")
                    if disc_number.isdigit():
                        disc = f"{disc_number}"
                    else:
                        disc = ""
                        print("Disc number not valid or not entered.")
                else:
                    disc = ""
                    print("Disc number not valid or not entered.")

                song.tags["DISCNUMBER"] = [disc]
            if "Year" in metadata:
                song.tags["DATE"] = [metadata["Year"]]
            if "Comment" in metadata:
                song.tags["COMMENT"] = [metadata["Comment"]]

            song.save()
        except Exception as e:
            print(f"Error: {str(e)}")


    def save_metadata(self):
        if self.editable_flag:
            self.enable_editing()

        # Save the edited metadata
        selected_item = self.tree.selection()
        if selected_item:
            file_name = self.tree.item(selected_item, 'text')
            for root, dirs, files in os.walk(self.folder_path):
                if file_name in files:
                    file_path = os.path.join(root, file_name)
                    # found the file, break out of the loop
                    break

        try:
            for meta_key, format_key in self.metadata_key_mapping.items():
                if meta_key not in self.exclude_labels:
                    new_value = self.editable_entries[meta_key].get()
                    if new_value:
                        metadata_to_update = {meta_key: new_value}
                        self.update_metadata(file_path, metadata_to_update)

        except Exception as e:
            print(f"Error: {str(e)}")

        # Disable the editable entry widgets
        for label, entry_widget in self.editable_entries.items():
            if label in self.complete_editable_labels:
                entry_widget.configure(state='readonly')
        self.album_art_label.configure(image=None)
        # self.album_art_data = None

        try:
            # Updating album art
            audio = mutagen.File(file_path, easy=True)

            if self.album_art_data:
                # Update album art in MP3 using eyeD3
                if audio.filename.endswith(".mp3"):
                    audiofile = eyed3.load(audio.filename)
                    audiofile.tag.images[0].image_data = self.album_art_data
                    audiofile.tag.save()

                # Update album art in FLAC using mutagen
                elif audio.filename.endswith(".flac"):
                    audiofile = mutagen.flac.FLAC(audio.filename)
                    audiofile.pictures[0].data = self.album_art_data
                    audiofile.save()

                # Update album art in other formats using mutagen
                elif 'APIC:' in audio:
                    audiofile = mutagen.File(audio.filename)
                    audiofile['APIC:'].data = self.album_art_data
                    audiofile.save()

                else:
                    print("Message: Could not update the album art.")
                    self.album_art_data = None
            
            self.album_art_data = None

        except Exception as e:
            # Handle the exception, e.g., show an error message to the user
            print(f"An error occurred: {e}")

    # Toggle the frames manager, filter, duplicates

    def toggle_tag_frame(self):
        self.tag_frame_visible = not self.tag_frame_visible
        if self.tag_frame_visible:
            self.paned_window.remove(self.tag_frame)
            self.music_manager_window_frame()
            self.update_path_label()
        else:
            self.metadata_editor_window_frame()
            if self.flag_music_manager_frame:
                self.paned_window.remove(self.music_manager_frame)


    # Start for the music manager ui

    def music_manager_window_frame(self):
        self.flag_music_manager_frame = True

        self.music_manager_frame = customtkinter.CTkFrame(self.paned_window)
        self.paned_window.add(self.music_manager_frame)

        row = 0
        font_for_music_manager = ("Helvetica", 11.5)
      

        self.frame_for_music_manager = customtkinter.CTkFrame(self.music_manager_frame)
        self.frame_for_music_manager.grid(row=row, sticky='we', padx=10, pady=(10, 5))

        customtkinter.CTkLabel(self.frame_for_music_manager, text="Source:        ").grid(row=row, column=0, sticky='nw', padx=10, pady=5)

        self.music_manager_folder_entry = customtkinter.CTkEntry(self.frame_for_music_manager)
        self.music_manager_folder_entry.grid(row=row, column=1, sticky='we', columnspan=2, padx=10, pady=5)

        self.button_for_music_manager = customtkinter.CTkButton(self.frame_for_music_manager, text="Select Folder", command=self.select_music_manager_folder_path).grid(row=row, column=4, padx=(5, 10), pady=5, sticky='w')
        row += 1

        # self.frame_for_music_manager.grid_rowconfigure(1, weight=1)
        self.frame_for_music_manager.grid_columnconfigure(1, weight=2)
        self.frame_for_music_manager.grid_columnconfigure((0, 2), weight=1)
        

        self.renamed_music_folder_frame = customtkinter.CTkFrame(self.music_manager_frame)
        self.renamed_music_folder_frame.grid(row=row, sticky='we', pady=(5, 10), padx=10)

        customtkinter.CTkLabel(self.renamed_music_folder_frame, text="Destination:").grid(row=row, column=0, sticky='w', padx=10, pady=5)

        self.renamed_music_folder_entry = customtkinter.CTkEntry(self.renamed_music_folder_frame)
        # self.renamed_music_folder_entry.configure(width=500)
        self.renamed_music_folder_entry.grid(row=row, column=1, sticky='we', padx=10, pady=5)

        self.renamed_music_folder_button = customtkinter.CTkButton(self.renamed_music_folder_frame, text="Select Folder", command=self.select_renamed_music_folder)
        self.renamed_music_folder_button.grid(row=row, column=4, padx=(5, 10), pady=5, sticky='w')
        row += 1

        # self.renamed_music_folder_frame.grid_rowconfigure(2, weight=1)
        self.renamed_music_folder_frame.grid_columnconfigure(1, weight=2)
        self.renamed_music_folder_frame.grid_columnconfigure((0, 2), weight=1)

        self.path_label = customtkinter.CTkLabel(self.music_manager_frame, text="")
        self.path_label.grid(row=row, sticky='we', pady=(0, 5))
        row += 1

        multi_frame = customtkinter.CTkFrame(self.music_manager_frame, width=50)
        multi_frame.grid(row=row, sticky='we', padx=10, pady=(5, 25))

        # for labels
        labels_frame = customtkinter.CTkFrame(multi_frame)
        labels_frame.grid(row=row, sticky='we', padx=5, pady=5)
        row += 1
        labels_frame.grid_columnconfigure((1, 2, 3), weight=1)

        customtkinter.CTkLabel(labels_frame, text="Select File Renaming Format:").grid(row=row, column=0, sticky='we', padx=(10,28), pady=5)
        customtkinter.CTkLabel(labels_frame, text="Select File Name Separator:").grid(row=row, column=1, sticky='we', padx=(0, 30), pady=5)
        customtkinter.CTkLabel(labels_frame, text="Select Folder Naming Format:").grid(row=row, column=2, sticky='we', padx=(0, 20), pady=5)
        customtkinter.CTkLabel(labels_frame, text="Add Track Number:").grid(row=row, column=3,columnspan = 2, sticky='nswe', padx=(0, 10), pady=5)
        row += 1

        # for dropdown button and track number
        combobox_frame = customtkinter.CTkFrame(multi_frame)
        combobox_frame.grid(row=row, sticky='we', padx=5, pady=5)
        combobox_frame.grid_columnconfigure((1, 2, 3, 4), weight=1)

        self.rename_format_combobox = customtkinter.CTkComboBox(combobox_frame, values=["Title", "Title - Artist", "Artist - Title", "Title - Album", "Title - Album Artist"], width=165, state="readonly")
        self.rename_format_combobox.grid(row=row, column=0, sticky='we', padx=(10,15), pady=5)
        self.rename_format_combobox.set("Title - Artist")

        self.separator_combobox = customtkinter.CTkComboBox(combobox_frame, values=["Hyphen: Name - Name", "Bracket: Name (Name)"], width=190, state="readonly")
        self.separator_combobox.grid(row=row, column=1, sticky='we', padx=(0, 20), pady=5)
        self.separator_combobox.set("Hyphen: Name - Name")

        self.folder_naming_combobox = customtkinter.CTkComboBox(combobox_frame, values=["Album", "Album Artist", "Artist"], state="readonly", width=145) 
        self.folder_naming_combobox.grid(row=row, column=2, sticky='we', padx=(0, 20), pady=5)
        self.folder_naming_combobox.set("Artist")

        self.track_number_option = customtkinter.StringVar()
        yes_radio = customtkinter.CTkRadioButton(combobox_frame, text="Yes", variable=self.track_number_option, value="Yes", radiobutton_width=17, radiobutton_height=17)
        yes_radio.grid(row=row, column=3, sticky='we', padx=(0, 0), pady=5)
        no_radio = customtkinter.CTkRadioButton(combobox_frame, text="No", variable=self.track_number_option, value="No", radiobutton_width=17, radiobutton_height=17)
        no_radio.grid(row=row, column=4, sticky='we', padx=(0, 0), pady=5)
        self.track_number_option.set("No")
        row += 1

        self.process_button = customtkinter.CTkButton(self.music_manager_frame, text="Click to rename and manage!", command=self.process_music_collection)
        self.process_button.grid(row=row, sticky='ns', padx=10, pady=(10, 15))
        row += 1

        self.message_text = customtkinter.CTkTextbox(self.music_manager_frame, wrap="word", corner_radius=7)
        self.message_text.grid(row=row, padx=10, sticky='we', pady=2)
        self.message_text.configure(height=210, scrollbar_button_color="grey")
        row += 1

        self.clear_messages_button = customtkinter.CTkButton(self.music_manager_frame, text="Clear Messages", command=self.clear_messages)
        self.clear_messages_button.grid(row=row, sticky='e', padx=10, pady=5, column=0)
        row += 1

        customtkinter.CTkLabel(self.music_manager_frame, wraplength=500, justify="center", text="For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Arial", 11)).grid(row=row, sticky='we', pady=2)
        row += 1

        first_message = "This 'Music Manager' program manages the music file in the format you select. If the required information (metadata) is missing, it makes no changes.\nFor checking duplicates it uses the filename (renamed and named) which is generated using file metadata. For checking duplicates you can also use 'Filter Duplicates' app to separate duplicates.\n\nThis program: \n   - Organizes your music files by renaming them based on their tags.\n   - Handles various music file formats, including MP3, FLAC, WAV, and many more.\n   - Offers quite a variety of file name formats to choose from:\n           - Title\n           - Title - Artist (e.g. Blinding Lights  - The Weeknd)\n           - Title - Album (e.g. Blinding Lights  - After Hours)\n           - Artist - Title\n           - Title - Album Artist\n   - Has options to choose a file name separator for separating tags:\n           - Hyphen  --  'Name - Name' (e.g. Blinding Lights  - The Weeknd)\n           - Small brackets  --  'Name (Name)' (e.g. Blinding Lights (The Weeknd))\n   - Lets you to choose the destination folder names in different formats:\n           - Artist (e.g. The Weeknd)\n           - Album (e.g. After Hours)\n           - Album Artist\n   - You can choose to keep the Track Number when renaming the file."
        self.message_text.insert("end", first_message)
        self.music_manager_frame.update()

        # Configure the grid column and row weights for resizing
        # self.music_manager_frame.grid_rowconfigure(2, weight=1)  # Make the first row expand vertically
        for row_index in range(11):
            self.tag_frame.grid_rowconfigure(row_index, weight=1)
        self.music_manager_frame.grid_columnconfigure(0, weight=1)  # Make the second column expand horizontally


    def folder_path_pass(self, folder_path):
        self.path_of_music_manager = folder_path
        if self.flag_music_manager_frame:
            self.music_manager_folder_entry.delete(0, "end")
            self.renamed_music_folder_entry.delete(0, "end")
            self.music_manager_folder_entry.insert(0, self.path_of_music_manager)
            self.update_path_label()


    def select_music_manager_folder_path(self):
        self.path_of_music_manager = filedialog.askdirectory()
        self.music_manager_folder_entry.delete(0, "end")
        self.music_manager_folder_entry.insert(0, self.path_of_music_manager)
        self.update_path_label()


    def select_renamed_music_folder(self):
        self.renamed_music_folder = filedialog.askdirectory()
        self.renamed_music_folder_entry.delete(0, "end")
        self.renamed_music_folder_entry.insert(0, self.renamed_music_folder)
        self.update_path_label()


    def update_path_label(self):
        if self.path_of_music_manager and self.renamed_music_folder:
            source_text = f"Source: {self.path_of_music_manager}"
            destination_text = f"Destination: {self.renamed_music_folder}"
            self.music_manager_folder_entry.delete(0, "end")
            self.music_manager_folder_entry.insert(0, self.path_of_music_manager)
            self.renamed_music_folder_entry.delete(0, "end")
            self.renamed_music_folder_entry.insert(0, self.renamed_music_folder)
            self.path_label.configure(text=source_text + "\n" + destination_text)
        elif self.path_of_music_manager:
            source_text = f"Source: {self.path_of_music_manager}"
            self.music_manager_folder_entry.delete(0, "end")
            self.music_manager_folder_entry.insert(0, self.path_of_music_manager)
            self.path_label.configure(text=source_text)
        elif self.renamed_music_folder:
            destination_text = f"Destination: {self.renamed_music_folder}"
            self.renamed_music_folder_entry.delete(0, "end")
            self.renamed_music_folder_entry.insert(0, self.renamed_music_folder)
            self.path_label.configure(text=destination_text)


    def process_music_collection(self):
        if not self.path_of_music_manager or not self.renamed_music_folder:
            self.open_error_message("Error! Choose folder path!!", "Please select both source and destination folders.")
            return

        special_characters = r'[._\[\]!@#$%^&*+=|;:"<>,\'?/\s\-]+$'
        special_characters_rename = r'[\\/:*?<>"|]' 
        combined_pattern = f"{special_characters}|{special_characters_rename}"

        music_files = []
        empty_dirs = []
        counter = 0
        alert_already_exist = 0
        no_file_counter = 0

        for root, dirs, files in os.walk(self.path_of_music_manager):
            if not dirs and not files:
                empty_dirs.append(root)
            for file in files:
                if file:
                    no_file_counter += 1
                if file.endswith(('.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', '.m4a')):
                    music_files.append(os.path.join(root, file))


        if empty_dirs and no_file_counter == 0:
            print('\nEmpty directories found!')
            self.open_info_message("Info! Folder is empty!!", "Source folder is empty. There are no files to process.")
            return
        elif not music_files:
            self.open_alert_message("Alert! No music files!!", "There is no music files in this folder.\n\nThis program supports '.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', and '.m4a' file types.")
        
        message = ""

        feedback_inserted = False
        feedback_message_start = f"\n\n----------------------------------------------------NEW START----------------------------------------------------\n\n"
        if not feedback_inserted:
            self.message_text.insert("end", feedback_message_start)
            feedback_inserted = True

        selected_format = self.rename_format_combobox.get()
        selected_folder_naming = self.folder_naming_combobox.get()
        selected_separator = self.separator_combobox.get()
        track_number_selection = self.track_number_option.get()

        for file_path in music_files:
            file = os.path.basename(file_path)

            try:
                tag = TinyTag.get(file_path)
            except Exception as e:
                print(f"Error: {str(e)} - {file_path}")
                message += f"\n\nError: {str(e)} - {file_path}\n"
                continue

            artist = tag.artist
            album = tag.album
            album_artist = tag.albumartist
            track_number = tag.track

            if artist:
                artists = [artist.strip() for artist in re.split(r'[,/]|(?:(?:ft|Ft|Feat|FEAT)\.?)|\&', artist)]
            else:
                artists = []

            if album_artist:
                album_artists = [album_artist.strip() for album_artist in re.split(r'[,/]|(?:(?:ft|Ft|Feat|FEAT)\.?)|\&', album_artist)]
            else:
                album_artists = []

            artist_name = artists[0] if artists else None
            album_artist_name = album_artists[0] if album_artists else None

            if track_number_selection == "Yes" and track_number and track_number is not None and int(track_number) >= 0:
                track_number_str = str(track_number).zfill(2)
            else:
                track_number_str = "NotFound"

            if tag.title is not None and tag.title.strip() != "":
                new_file_name = ""

                if track_number_selection == "Yes" and track_number_str != "NotFound":
                    new_file_name = f"{track_number_str} "

                if selected_format == "Title - Artist" and artist_name:
                    title = re.sub(combined_pattern, '', tag.title)
                    artist_name = re.sub(combined_pattern, '', artist_name)
                    if selected_separator == "Bracket: Name (Name)":
                        new_file_name += f"{title} ({artist_name}){os.path.splitext(file)[1]}"
                    else:
                        new_file_name += f"{title} - {artist_name}{os.path.splitext(file)[1]}"
                elif selected_format == "Artist - Title" and artist_name:
                    title = re.sub(combined_pattern, '', tag.title)
                    artist_name = re.sub(combined_pattern, '', artist_name)
                    if selected_separator == "Bracket: Name (Name)":
                        new_file_name += f"{artist_name} ({title}){os.path.splitext(file)[1]}"
                    else:
                        new_file_name += f"{artist_name} - {title}{os.path.splitext(file)[1]}"
                elif selected_format == "Title - Album Artist" and album_artist_name:
                    title = re.sub(combined_pattern, '', tag.title)
                    album_artist_name = re.sub(combined_pattern, '', album_artist_name)
                    if selected_separator == "Bracket: Name (Name)":
                        new_file_name += f"{title} ({album_artist_name}){os.path.splitext(file)[1]}"
                    else:
                        new_file_name += f"{title} - {album_artist_name}{os.path.splitext(file)[1]}"
                elif selected_format == "Title - Album" and tag.album is not None and tag.album.strip() != "":
                    title = re.sub(combined_pattern, '', tag.title)
                    album = re.sub(combined_pattern, '', album)
                    if selected_separator == "Bracket: Name (Name)":
                        new_file_name += f"{title} ({album}){os.path.splitext(file)[1]}"
                    else:
                        new_file_name += f"{title} - {album}{os.path.splitext(file)[1]}"
                else:
                    new_file_name += f"{tag.title}{os.path.splitext(file)[1]}"
                
                new_file_name = re.sub(combined_pattern, '', new_file_name)
            else:
                if artist_name:
                    artist_name = "Unknown Title"
                else:
                    artist_name = "Unknown"

                new_file_name = file

            if selected_folder_naming == "Album" and tag.album is not None and tag.album.strip() != "":
                album = re.sub(combined_pattern, '', album)
                dest_folder = os.path.join(self.renamed_music_folder, album)
            elif selected_folder_naming == "Album Artist" and album_artist_name:
                album_artist_name = re.sub(combined_pattern, '', album_artist_name)
                dest_folder = os.path.join(self.renamed_music_folder, album_artist_name)
            else:
                dest_folder = os.path.join(self.renamed_music_folder, artist_name or "Unknown Artist")
            
            new_file_path = os.path.join(dest_folder, new_file_name)

            if os.path.exists(new_file_path):
                alert_already_exist += 1
                # print(f"\nAlert: File '{new_file_name}' already exists in '{dest_folder}' and won't be moved.")
                message = f"Alert: File '{new_file_name}' already exists in '{dest_folder}' and won't be moved.\n"
                self.message_text.insert("end", message)
                self.message_text.see("end")
                message = ""

            else:
                if not os.path.exists(dest_folder):
                    os.makedirs(dest_folder)
                shutil.move(file_path, new_file_path)

                counter += 1

                # print(f"\nMoved '{file}' to '{dest_folder}'." if tag.title else f"Moved '{file}' to '{dest_folder}'. (Title is unavailable)")
                
                message += f"Moved '{file}' to '{dest_folder}'.\n" if tag.title else f"Moved '{file}' to '{dest_folder}'. (Title is unavailable)\n"

                self.message_text.insert("end", message)
                self.message_text.see("end")
                self.music_manager_frame.update()
                message = ""

        message += f"\nTotal files managed: '{counter}'."

        if counter > 0 and alert_already_exist == 0:
            file_managed_message = "Files have been successfully managed!\n\nTotal files managed: " + str(counter)
            self.open_success_message("Success! Process Completed!!", file_managed_message)
            
        if counter > 0 and alert_already_exist > 0:
            file_managed_withexisting = "Files have been successfully managed!, and some duplicates are found.\n\nTotal files managed: " + str(counter) + "\nMusic File already exists in destination: " + str(alert_already_exist)
            self.open_success_message("Success! Process Completed!!", file_managed_withexisting)
            message += f"\nMusic File already exists in destination: '{alert_already_exist}'."
            message += f"\nVerify the duplicates before deleting them."

        if alert_already_exist > 0 and counter == 0:
            already_exist_msg = "All files are found to be duplicates in destination. So, they are not moved.\n\nNumber of music file that exists in destination: " + str(alert_already_exist)
            self.open_alert_message("Alert! Duplicate files found!!", already_exist_msg)
            message += f"\nMusic File already exists in destination: '{alert_already_exist}'."
            message += f"\nVerify the duplicates before deleting them."
        
        message += "\n\nIf source folder is not empty, please check the 'Type' of the file!\nThis program supports '.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', and '.m4a' file types."

        # self.message_text.delete(1.0, "end")
        self.message_text.insert("end", message)
        self.message_text.see("end")

    def open_info_message(self, title, message):
        CustomMessageBox(title, message, "info")

    def open_error_message(self, title, message):
        CustomMessageBox(title, message, "error")

    def open_alert_message(self, title, message):
        CustomMessageBox(title, message, "alert")

    def open_success_message(self, title, message):
        CustomMessageBox(title, message, "success")

    def show_separate_music_dialog(self):
        separate_dialog = FilterMusic()
        self.message_text.insert("end", "\n\nFilter Files window opened!\n")
        self.message_text.see("end")
        self.music_manager_frame.update()    
        separate_dialog.run()

    def run_filter_duplicates(self):
        another_dialog = DuplicateMusicFilter()
        self.message_text.insert("end", "\n\nFilter Duplicates window opened!\n")
        self.message_text.see("end")
        self.music_manager_frame.update()    
        another_dialog.run()
        
    def clear_messages(self):
        self.message_text.delete(1.0, "end")










if __name__ == "__main__":
    root = customtkinter.CTk()
    app = MusicMetadataEditor(root)
    root.mainloop()
