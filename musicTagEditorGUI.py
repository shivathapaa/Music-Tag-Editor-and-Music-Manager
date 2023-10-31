import os
import io
import tkinter as tk
from tkinter import ttk
from tkinter import filedialog
import mutagen
import customtkinter
from mutagen.mp3 import EasyMP3
from mutagen.flac import FLAC
from mutagen.wave import WAVE
from mutagen.aiff import AIFF
from PIL import Image, ImageTk
import eyed3  # for MP3 files
from mutagen.id3 import ID3, APIC, TIT2, TALB, TPE2, TPE1, TCON, TCOM, TRCK, TPOS, TDRC, COMM
from mutagen.easyid3 import EasyID3
from mutagen.m4a import M4A
from mutagen.id3 import Frame
from mutagen import File
from mutagen.id3 import ID3, TXXX
import taglib


class MusicMetadataEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Music Metadata Editor")
        self.folder_path = None  # Store the selected folder path

        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")
        self.album_art_data = None
        self.editable = False  # Add an editable flag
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
        self.metadata_key_mapping_wav_aif = {
            "Title": "TIT2",
            "Album": "TALB",
            "Album Artist": "TPE2",
            "Artist": "TPE1",
            "Genre": "TCON",
            "Composer": "TCOM",
            "Comment": "COMM",
            "Track": "TRCK",
            "Disc": "TPOS",
            "Year": "TDRC"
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

        # Create a PanedWindow to hold the Treeview
        paned_window = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        # paned_window.minsize(width=100)
        paned_window.grid(row=1, column=0, columnspan=2, sticky='nsew', padx=10, pady=(5, 25))

        bg_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkFrame"]["fg_color"])
        text_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkLabel"]["text_color"])
        selected_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkButton"]["fg_color"])

        style = ttk.Style()
        style.theme_use('default')
        style.configure("Treeview", headings=bg_color, background=bg_color, foreground=text_color, fieldbackground=bg_color, borderwidth=0)
        style.map('Treeview', background=[('selected', bg_color)], foreground=[('selected', selected_color)])

        # Create a Treeview widget to display music file information
        self.tree = ttk.Treeview(paned_window, columns=("", "", "", "", "", ""))
        paned_window.add(self.tree, weight=4)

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


        # Create a frame for tag editing and add it to the PanedWindow  
        tag_frame = customtkinter.CTkFrame(paned_window)
        paned_window.add(tag_frame)

        # Create label and entry widgets for editable and non-editable information
        editable_labels = ["Filename", "Title", "Album", "Album Artist", "Artist", "Genre", "Composer", "Comment"]
        left_editable_labels = ["Track", "Disc"]
        right_editable_labels = ["Total Tracks", "Total Discs"]
        left_non_editable_labels = ["Bitrate", "Sample Rate"]
        right_non_editable_labels = ["Bit-Depth", "Filesize"]

        # List of labels 
        self.complete_editable_labels = editable_labels + left_editable_labels + right_editable_labels
        self.exclude_labels = ["Duration"] + left_non_editable_labels + right_non_editable_labels

        self.editable_entries = {}
        font_for_all = ("Helvetica", 11.5)
        row = 0
        for label in editable_labels:
            label_widget = customtkinter.CTkLabel(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
            entry_widget = customtkinter.CTkEntry(tag_frame, font = font_for_all)
            entry_widget.grid(row=row, column=1, columnspan=3, sticky='we', padx=(5, 17), pady=2)
            self.editable_entries[label] = entry_widget
            row += 1

        for index in range(min(len(left_editable_labels), len(right_editable_labels))):
            label = left_editable_labels[index]
            inner_label = right_editable_labels[index]

            label_widget = customtkinter.CTkLabel(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
            entry_widget = customtkinter.CTkEntry(tag_frame, font = font_for_all)
            entry_widget.grid(row=row, column=1, sticky='we', padx=(5, 5), pady=2)
            self.editable_entries[label] = entry_widget

            inner_label_widget = customtkinter.CTkLabel(tag_frame, text=inner_label)
            inner_label_widget.grid(row=row, column=2, sticky='w', padx=2, pady=2)
            inner_entry_widget = customtkinter.CTkEntry(tag_frame, font = font_for_all)
            inner_entry_widget.grid(row=row, column=3, sticky='we', padx=(5, 17), pady=2)
            self.editable_entries[inner_label] = inner_entry_widget
            row += 1

        # Create a section for "Year" and "Duration"
        year_label = customtkinter.CTkLabel(tag_frame, text="Year")
        year_label.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
        year_entry = customtkinter.CTkEntry(tag_frame, font = font_for_all)
        year_entry.grid(row=row, column=1, sticky='we', padx=(5, 5), pady=2)
        duration_label = customtkinter.CTkLabel(tag_frame, text="Duration")
        duration_label.grid(row=row, column=2, sticky='w', padx=2, pady=2)
        duration_entry = customtkinter.CTkLabel(tag_frame, text="", font = font_for_all)
        duration_entry.grid(row=row, column=3, sticky='we', padx=(0, 17), pady=2)
        self.editable_entries["Year"] = year_entry
        self.editable_entries["Duration"] = duration_entry
        row += 1

        for index in range(min(len(left_non_editable_labels), len(right_non_editable_labels))):
            label = left_non_editable_labels[index]
            inner_label = right_non_editable_labels[index]

            label_widget = customtkinter.CTkLabel(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=(17, 0), pady=2)
            entry_widget = customtkinter.CTkLabel(tag_frame, text="", font = font_for_all)
            entry_widget.grid(row=row, column=1, sticky='we', padx=(0, 5), pady=2)
            self.editable_entries[label] = entry_widget

            inner_label_widget = customtkinter.CTkLabel(tag_frame, text=inner_label)
            inner_label_widget.grid(row=row, column=2, sticky='w', padx=2, pady=2)
            inner_entry_widget = customtkinter.CTkLabel(tag_frame, text="", font = font_for_all)
            inner_entry_widget.grid(row=row, column=3, sticky='we', padx=(0, 17), pady=2)
            self.editable_entries[inner_label] = inner_entry_widget
            row += 1

        # Create the "Album Art" view and button
        self.album_art_label = customtkinter.CTkLabel(tag_frame,  text="")
        self.album_art_label.grid(row=row, columnspan=4, rowspan=5, sticky='nsew', ipadx=20, ipady=30, pady=(0, 0))
        row += 5

        album_art_button = customtkinter.CTkButton(tag_frame, text="Select Album Art", command=self.select_album_art)
        album_art_button.grid(row=row, column=1, columnspan=2, sticky='e', pady=(0, 5))
        row += 1

        # Create Edit and Save buttons
        self.edit_button = customtkinter.CTkButton(tag_frame, text="Edit Tags", command=self.enable_editing)
        self.edit_button.grid(row=row, column=0, columnspan=2, sticky='nsew', padx=(17, 7), pady=3)
        save_button = customtkinter.CTkButton(tag_frame, text="Save", command=self.save_metadata)
        save_button.grid(row=row, column=2, columnspan=2, sticky='nsew', padx=(7, 17), pady=3)

        # # Create a vertical scrollbar
        # vertical_scrollbar = customtkinter.CTkScrollbar(self.root, orient="vertical", command=self.tree.yview, fg_color=bg_color, border_spacing=5)

        # self.tree.configure(yscrollcommand=vertical_scrollbar.set)
        # vertical_scrollbar.grid(row=1, column=2, sticky="ns")

        # Configure grid column and row weights for resizing
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        # Configure the grid column and row weights for resizing
        tag_frame.grid_rowconfigure(19, weight=1)  # Make the first row expand vertically
        tag_frame.grid_columnconfigure((1, 3), weight=1)  # Make the second column expand horizontally
        for row_index in range(20):
            tag_frame.grid_rowconfigure(row_index, weight=1)

        # Add weights to the PanedWindow's components for resizing
        paned_window.grid_rowconfigure(0, weight=1)
        paned_window.grid_columnconfigure(1, weight=1)
        paned_window.grid_columnconfigure(0, weight=8)

        self.tree.bind("<<TreeviewSelect>>", self.on_treeview_select)
        
        # Ends the ui part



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
        album_art_path = filedialog.askopenfilename()
        if album_art_path:
            with open(album_art_path, 'rb') as album_art_file:
                self.album_art_data = album_art_file.read()
                # Display the album art in the album_art_label
                if self.album_art_data:
                    image = Image.open(io.BytesIO(self.album_art_data))
                    photo = customtkinter.CTkImage(light_image=image, dark_image=image, size=(150, 150))
                    self.album_art_label.configure(image=photo)
                    self.album_art_label.image = photo  # Keep a reference
                else:
                    self.album_art_label.configure(image=None)
                    self.album_art_label.image = None  # Keep a reference


    def on_treeview_select(self, event):
        # Get the selected item from the Treeview
        selected_item = self.tree.selection()
        self.add_trk_disc_total = False
        self.add_trk_disc_total_mp3 = False

        for entry_widget in self.editable_entries.values():
            entry_widget.configure(state='normal')

        if selected_item:
            self.editable = not self.editable

            file_name = self.tree.item(selected_item, 'text')
            for root, dirs, files in os.walk(self.folder_path):
                if file_name in files:
                    file_path = os.path.join(root, file_name)
            
            audio = mutagen.File(file_path, easy=True)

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
                    if key in self.metadata_key_mapping and self.metadata_key_mapping[key] in audio:
                        if key == "Track" or key == "Disc":  # Check if it's the "Track" metadata
                            both_trk_disc_value_mp3 = audio[self.metadata_key_mapping[key]][0]
                            if '/' in both_trk_disc_value_mp3:
                                self.add_trk_disc_total_mp3 = True
                                # separated "track_number" and "total_tracks"
                                track_disc_mp3, total_mp3 = both_trk_disc_value_mp3.split('/')

                                # Display track number and total tracks in your entry widget
                                entry_widget.delete(0, 'end')
                                entry_widget.insert(0, track_disc_mp3)

                                if key == "Track":
                                    total_entry_widget = self.editable_entries["Total Tracks"]
                                else:
                                    total_entry_widget = self.editable_entries["Total Discs"]

                                total_entry_widget.delete(0, 'end')
                                total_entry_widget.insert(0, total_mp3)
                            else:
                                # Handle cases where the format is not as expected
                                entry_widget.delete(0, 'end')
                                entry_widget.insert(0, both_trk_disc_value_mp3)
                        else:
                            entry_widget.delete(0, 'end')
                            entry_widget.insert(0, audio[self.metadata_key_mapping[key]][0])
                            
                    elif key in self.metadata_key_mapping_wav_aif and self.metadata_key_mapping_wav_aif[key] in audio:

                        if key == "Track" or key == "Disc":  # Check if it's the "Track" metadata
                            both_trk_disc_value = audio[self.metadata_key_mapping_wav_aif[key]][0]
                            if '/' in both_trk_disc_value:
                                self.add_trk_disc_total = True
                                # separated "track_number" and "total_tracks"
                                track_disc, total = both_trk_disc_value.split('/')

                                # Display track number and total tracks in your entry widget
                                entry_widget.delete(0, 'end')
                                entry_widget.insert(0, track_disc)

                                if key == "Track":
                                    total_entry_widget = self.editable_entries["Total Tracks"]
                                else:
                                    total_entry_widget = self.editable_entries["Total Discs"]

                                total_entry_widget.delete(0, 'end')
                                total_entry_widget.insert(0, total)
                            else:
                                # Handle cases where the format is not as expected
                                entry_widget.delete(0, 'end')
                                entry_widget.insert(0, both_trk_disc_value)
                        else:
                            entry_widget.delete(0, 'end')
                            entry_widget.insert(0, audio[self.metadata_key_mapping_wav_aif[key]][0])
                            
                    elif key == "Duration":
                        entry_widget.configure(text=f"{audio.info.length / 60:.2f} sec")
                    elif key == "Filename":
                        entry_widget.delete(0, 'end')
                        entry_widget.insert(0, os.path.splitext(file_name)[0])
                    elif key == "Bitrate":
                        entry_widget.configure(text=f"{audio.info.bitrate / 1000:.1f} kbps")
                    elif key == "Bit-Depth":
                        try:
                            entry_widget.configure(text=audio.info.bits_per_sample)
                        except:
                            entry_widget.configure(text="")
                            print("Think: My warning:-> 'MPEGInfo' object has no attribute 'bits_per_sample'")
                    elif key == "Sample Rate":
                        entry_widget.configure(text=f"{audio.info.sample_rate / 1000:.1f} kHz")
                    elif key == "Filesize":
                        entry_widget.configure(text=f"{os.path.getsize(file_path) / (1024 * 1024):.2f} MB")
                    elif key in audio:
                        if isinstance(entry_widget, customtkinter.CTkEntry):
                            entry_widget.delete(0, 'end')
                            entry_widget.insert(0, audio[key][0])
                    else:
                        if key == "Total Tracks" and self.add_trk_disc_total == True or key == "Total Discs" and self.add_trk_disc_total == True:
                            continue
                        if key == "Total Tracks" and self.add_trk_disc_total_mp3 == True or key == "Total Discs" and self.add_trk_disc_total_mp3 == True:
                            continue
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
            track_number, total_tracks = (song.tags.get("TRACKNUMBER", [""])[0].split('/') if '/' in song.tags.get("TRACKNUMBER", [""])[0] else [song.tags.get("TRACKNUMBER", [""])[0], ""])
            
            # Extract disc number and total discs
            disc_number, total_discs = ((song.tags.get("DISCNUMBER", [""])[0].split('/') if '/' in song.tags.get("DISCNUMBER", [""])[0] else [song.tags.get("DISCNUMBER", [""])[0], ""]) if "DISCNUMBER" in song.tags and '/' in song.tags.get("DISCNUMBER", [""]) else ["", ""])

            file_size = f"{os.path.getsize(file_path) / (1024 * 1024):.2f} MB"
            duration = f"{song.length / 60:.2f} sec"
            bitrate = f"{song.bitrate / 1000:.1f} kbps"
            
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
        self.editable = not self.editable  # Toggle the editable flag and set entry widgets accordingly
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


    def save_metadata(self):
        # if self.editable:
        #     self.enable_editing()

        # Save the edited metadata
        selected_item = self.tree.selection()
        if selected_item:
            file_name = self.tree.item(selected_item, 'text')
            for root, dirs, files in os.walk(self.folder_path):
                if file_name in files:
                    file_path = os.path.join(root, file_name)
                    print(file_path)

            # try:
            # audio = mutagen.File(file_path, easy=True)
            # # for key in audio.keys(): print(key)

            # if audio:
            #     # Handle album art
            #     # if self.album_art_data:
            #     #     if isinstance(audio, M4A):
            #     #         audio['covr'] = [APIC(3, 'image/jpeg', 3, 'Front cover', self.album_art_data)]
            #     #     else:
            #     #         # For FLAC and other formats
            #     #         audio.tags.add(APIC(3, 'image/jpeg', 3, 'Front cover', self.album_art_data))
            #     # for meta_key, format_key in self.metadata_key_mapping.items():
            #     #     if meta_key in self.metadata_key_mapping and self.metadata_key_mapping[key] in audio:

            #     #     elif key in self.metadata_key_mapping_wav_aif and self.metadata_key_mapping_wav_aif[key] in audio:
                    
            #     for meta_key, format_key in self.metadata_key_mapping.items():
            #         # print(meta_key + "   :   " + format_key)
            #         if meta_key not in self.exclude_labels:
            #             new_value = self.editable_entries[meta_key].get()
            #             if new_value:
            #                 if isinstance(audio, EasyID3):
            #                     audio[format_key] = new_value
            #                 elif isinstance(audio, EasyMP3): # for mp3
            #                     # if meta_key == "Track":
            #                     #     track_total_value = self.editable_entries["Total Tracks"].get()
            #                     #     if track_total_value > 0:
            #                     #         new_value = str(new_value) + '/' + str(track_total_value)
            #                     #     audio[format_key] = new_value
            #                     # elif meta_key == "Disc":
            #                     #     disc_total_value = self.editable_entries["Total Discs"].get()
            #                     #     if disc_total_value > 0:
            #                     #         new_value = str(new_value) + '/' + str(disc_total_value)
            #                     #     audio[format_key] = new_value
            #                     # else:
            #                     #     audio[format_key] = new_value
            #                     audio[format_key] = new_value
            #                 elif isinstance(audio, FLAC):
            #                     audio[format_key] = new_value
            #                     print(audio[format_key])
            #                 elif isinstance(audio, M4A):
            #                     audio[format_key] = [new_value]


            if file_path.endswith(".wav"):
                audio = WAVE(file_path)
            elif file_path.endswith('.aif'):
                audio = AIFF(file_path)
            else:
                print("Unsupported file format")

            audio_file = file_path
                        
            try:
                metadata = mutagen.File(audio_file, easy=True)
                
                if metadata is not None:
                    # List the available tags in the file
                    available_tags = list(metadata.keys())
            except Exception as e:
                print(f"Error reading metadata tags for {audio_file}: {e}")

            if available_tags:
                print(f"Available tags in {audio_file}:")
                for tag in available_tags:
                    print(tag)
            else:
                print(f"No metadata found in {audio_file}")

            print("----------\n\n")
            # print(audio)
            # audio.save()
            # Disable the editable entry widgets
            # for label, entry_widget in self.editable_entries.items():
            #     if label in self.complete_editable_labels:
            #         entry_widget.configure(state='readonly')
            # self.album_art_label.configure(image=None)
            # self.album_art_data = None
            # except Exception as e:
            #     # Handle the exception, e.g., show an error message to the user
            #     print(f"An error occurred: {e}")


if __name__ == "__main__":
    root = customtkinter.CTk()
    app = MusicMetadataEditor(root)
    root.mainloop()
