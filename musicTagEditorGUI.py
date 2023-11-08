import os
import io
import re
import shutil
from datetime import datetime
# for music player
import pygame
# tkinter and customtkinter for ui
import customtkinter
import tkinter as tk
from tkinter import ttk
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
from mutagen.mp4 import MP4
from mutagen.id3 import APIC


class MusicMetadataEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Music Metadata Editor")
        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")
        self.sort_order = {}  # Dictionary to store the sort order for each column

        # Get the current appearance mode.
        self.appearance_mode = customtkinter.get_appearance_mode()

        self.folder_path = None  # Store the selected folder path

        # path of source and destinaion folder mm, fd, and ff
        self.renamed_music_folder = None
        self.path_of_music_manager = None
        self.destination_dup_folder_fd = None
        self.source_dup_folder_fd = None
        self.source_folder_ff = None
        self.destination_folder_ff = None

        self.selected_items_in_treeview = None
        self.pass_folder_path_after_using_mm_ff_fd = None # for refreshing after using mm, fd, and ff
        self.file_name_for_check_after_ff_fd_mm = None
        self.to_compare_file_names_for_ff_fd_mm = []
        self.sort_column = None  # Keep track of the currently sorted column

        self.total_music_counter = 0

        pygame.init()  # Initialize pygame
        self.music_playlist = []  # Store music file paths
        self.current_index = 0  # Index of the currently playing music
        self.music_paused = False # Track if music is playing or not

        # flags for frame visibility toggle
        self.tag_frame_visible = False
        self.flag_music_manager_frame = False
        self.flag_filter_files_frame_visible = False
        self.flag_filter_duplicates_frame_visible = False

        self.track_disc_error = False
        self.already_showed_bitdepth_notification = False
        self.error_message_display_for_save = False

        self.corrupted_file_found = False
        self.corrupt_file_print_once_only_message = True

        self.mm_ff_fd_used = False

        self.custom_extensions = []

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
        main_folder_selection_entry = customtkinter.CTkFrame(self.root)
        main_folder_selection_entry.grid(row=0, column=0, sticky='w', pady=10)

        self.play_pause_next_prev_button_frame = customtkinter.CTkFrame(self.root)
        self.play_pause_next_prev_button_frame.grid(row=0, column=1, sticky='we', pady=10)

        mm_ff_fd_frame_selection = customtkinter.CTkFrame(self.root)
        mm_ff_fd_frame_selection.grid(row=0, column=2, sticky='e', pady=10, padx=5)

        # Create the "Select Folder" button
        select_folder_button = customtkinter.CTkButton(main_folder_selection_entry, text="Select Folder", command=self.select_folder)
        select_folder_button.grid(row=0, column=0, padx=10, pady=10)

        # Create a read-only text box to display the selected folder path
        self.folder_path_display = customtkinter.CTkEntry(main_folder_selection_entry, state='readonly', width=300)
        self.folder_path_display.grid(row=0, column=1, padx=(0, 10), pady=10, sticky='ns')

        # # create a label for displaying file_type
        # self.music_file_type = customtkinter.CTkLabel(main_folder_selection_entry, text="")
        # self.music_file_type.grid(row=0, column=2, sticky='w', padx=(10, 10), pady=10)

        self.now_playing_label = customtkinter.CTkLabel(self.play_pause_next_prev_button_frame, text="")
        # will configure in play_music()

        previous_button_image = customtkinter.CTkImage(light_image=Image.open("icons/buttons/play_previous.png"), dark_image=Image.open("icons/buttons/play_previous.png"), size=(20, 20))
        previous_button = customtkinter.CTkLabel(self.play_pause_next_prev_button_frame, text="")
        previous_button.grid(row=0, column=1, padx=(10, 0), pady=10, sticky='e')
        previous_button.configure(image=previous_button_image, text="")
        # Bind the click event to the label
        previous_button.bind("<Button-1>", lambda event: self.previous_music())

        self.play_button_image = customtkinter.CTkImage(light_image=Image.open("icons/buttons/play.png"), dark_image=Image.open("icons/buttons/play.png"), size=(25, 25))
        play_button = customtkinter.CTkLabel(self.play_pause_next_prev_button_frame, text="")
        play_button.grid(row=0, column=2, padx=(10, 0), pady=10, sticky='e')
        play_button.configure(image=self.play_button_image, text="")
        # Bind the click event to the label
        play_button.bind("<Button-1>", lambda event: self.play_music(self.event_binding_selection_treeview))
        
        self.pause_button_image = customtkinter.CTkImage(light_image=Image.open("icons/buttons/pause.png"), dark_image=Image.open("icons/buttons/pause.png"), size=(25, 25))
        self.pause_button = customtkinter.CTkLabel(self.play_pause_next_prev_button_frame)
        # self.pause_button configured from pause_music()
        # Bind the click event to the label
        self.pause_button.bind("<Button-1>", lambda event: self.pause_music())
        
        next_button_image = customtkinter.CTkImage(light_image=Image.open("icons/buttons/play_next.png"), dark_image=Image.open("icons/buttons/play_next.png"), size=(20, 20))
        next_button = customtkinter.CTkLabel(self.play_pause_next_prev_button_frame, text="")
        next_button.grid(row=0, column=3, padx=(10, 10), pady=10, sticky='e')
        next_button.configure(image=next_button_image, text="")
        # Bind the click event to the label
        next_button.bind("<Button-1>", lambda event: self.next_music())

        # create a label for displaying number of total music files
        self.total_tracks_label = customtkinter.CTkLabel(mm_ff_fd_frame_selection, text="")
        self.total_tracks_label.grid(row=0, column=0, sticky='w', padx=(10, 0), pady=10)

        # Create a button to show/hide tag_frame or Music Manager
        self.toggle_button_mm = customtkinter.CTkButton(mm_ff_fd_frame_selection, text="Music Manager", command=self.toggle_tag_frame_and_music_manager)
        self.toggle_button_mm.grid(row=0, column=1, padx=(10, 0), pady=10, sticky='e')

        # Create a button to show/hide tag_frame or Filter Music
        self.toggle_button_ff = customtkinter.CTkButton(mm_ff_fd_frame_selection, text="Filter Music", command=self.toggle_tag_frame_and_filter_files)
        self.toggle_button_ff.grid(row=0, column=2, padx=(10, 0), pady=10, sticky='e')

        # Create a button to show/hide tag_frame or Filter Duplicates
        self.toggle_button_fd = customtkinter.CTkButton(mm_ff_fd_frame_selection, text="Filter Duplicates", command=self.toggle_tag_frame_and_filter_duplicates)
        self.toggle_button_fd.grid(row=0, column=3, padx=(10, 10), pady=10, sticky='e')

        # Make the frames responsive (for horizontal only, (For vertical = change self.root row(0)))
        main_folder_selection_entry.grid_columnconfigure((0, 1, 2), weight=1)
        main_folder_selection_entry.grid_rowconfigure(0, weight=1)

        mm_ff_fd_frame_selection.grid_columnconfigure((0, 1, 2, 3), weight=1)
        mm_ff_fd_frame_selection.grid_rowconfigure(0, weight=1)

        self.play_pause_next_prev_button_frame.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)
        self.play_pause_next_prev_button_frame.grid_rowconfigure(0, weight=1)

        # Create a PanedWindow to hold the Treeview
        self.paned_window = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        # paned_window.minsize(width=100)
        self.paned_window.grid(row=1, column=0, columnspan=3, sticky='nsew', padx=10, pady=(5, 15))

        bg_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkFrame"]["fg_color"])
        text_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkLabel"]["text_color"])
        selected_color = root._apply_appearance_mode(customtkinter.ThemeManager.theme["CTkButton"]["fg_color"])

        # Create a custom style for treeview
        style = ttk.Style()
        style.theme_use('default')
        style.configure("Treeview.Heading")
        style.configure("Treeview", headings=bg_color, background=bg_color, foreground=text_color, fieldbackground=bg_color, borderwidth=0, rowheight=30, font=("Arial", 9))
        style.map('Treeview', background=[('selected', bg_color)], foreground=[('selected', selected_color)])

        # Create a Treeview widget to display music file information
        self.tree = ttk.Treeview(self.paned_window, columns=("", "", "", "", "", "", "", "", ""))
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
        headings = ["SN", "File Name", "Title", "#", "Artist", "Album", "Album Artist", "Duration", "Type", "Modified"]
        column_widths = [50, 180, 160, 30, 160, 160, 170, 65, 40, 160]
        column_anchors = ['w', 'w', 'w', 'center', 'w', 'w', 'w', 'center', 'center', 'center']  # Column anchors for alignment
        # total_width = sum(column_widths)
        for i, heading in enumerate(headings):
            self.tree.heading(f"#{i}", text=heading, command=lambda col=i: self.sort_treeview(col))
            # self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=False)
            if i == len(headings) - 1:
                self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=True)      
            else:
                self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=False)

        # reference event for updating and saving for the frame switch/toggle
        self.event_binding_selection_treeview = self.tree.bind("<<TreeviewSelect>>", self.on_treeview_select)

        # Bind double-click event to Treeview items
        self.tree.bind("<Double-1>", self.play_music)

        self.metadata_editor_window_frame()
        # self.music_manager_window_frame()

        # Configure grid column and row weights for resizing
        self.root.grid_columnconfigure((0, 2), weight=1)
        self.root.grid_columnconfigure(1, weight=2)
        self.root.grid_rowconfigure(1, weight=1)

        # Add weights to the PanedWindow's components for resizing
        self.paned_window.grid_rowconfigure(0, weight=1)
        self.paned_window.grid_columnconfigure(1, weight=1)
        self.paned_window.grid_columnconfigure(0, weight=8)

        # self.toggle_tag_frame_and_music_manager()

        # self.tree.bind("<<TreeviewSelect>>", self.on_treeview_select)
        
        # Ends the Treeview part
        # ------------------------------------------------------------

    def metadata_editor_window_frame(self):
        self.tag_frame_visible = True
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

        # keep reference of the treeview selected items even when the frame changes mm, ff, fd, te
        if self.event_binding_selection_treeview:
            self.on_treeview_select(self.event_binding_selection_treeview)
            
        # Ends the ui part
        # ---------------------------------------------------------------

    def play_music(self, event):
        self.music_playing = True
        try:
            selected_item = self.tree.selection()[0]
            file_name = self.tree.item(selected_item, 'values')[0]
            now_playing_title = self.tree.item(selected_item, 'values')[1]
            if not now_playing_title:
                filename_without_extension, file_extension = os.path.splitext(file_name)
                now_playing_title = filename_without_extension

            for root, dirs, files in os.walk(self.folder_path):
                if file_name in files:
                    file_path = os.path.join(root, file_name)
                    # found the file, break out of the loop
                    break

            # Find the index of the selected music in the playlist
            self.current_index = self.music_playlist.index(file_path)

            if file_name.lower().endswith("m4a"):
                print("M4A file playback is not supported till date.")
                notification_message = f"{file_name} cannot be played.\nPlayback of 'M4A' file is not supported till date."
                self.show_notification(notification_message)
            else:
                # configure pause button
                self.pause_button.grid(row=0, column=2, padx=(10, 0), pady=10, sticky='e')
                self.pause_button.configure(image=self.pause_button_image, text="")

                self.now_playing_label.grid(row=0, column=0, padx=(10, 0), pady=10, sticky='w')
                title_to_show = f"Now playing:\n{now_playing_title}"
                self.now_playing_label.configure(text=title_to_show)

                # Load and play the selected music
                if not self.music_paused:
                    pygame.mixer.music.load(self.music_playlist[self.current_index])
                    pygame.mixer.music.play()
                    # Queue all remaining songs in the playlist
                    for i in range(self.current_index + 1, len(self.music_playlist)-1):
                        if not self.music_playlist[i].lower().endswith("m4a"):
                            pygame.mixer.music.queue(self.music_playlist[i])
                else:
                    pygame.mixer.music.unpause()
                    self.music_paused = False
        except Exception as e:
            print(f"Exception: Some error occured in play_music(). {str(e)}")
            notification_message = "Some error occured. Playback of 'M4A' file is not supported till date."
            self.show_notification(notification_message)
            

    def get_fileName_and_title_for_player(self, file_path):
        extract_metadata = self.get_metadata(file_path)
        extract_title =  extract_metadata['Title']
        if extract_title:
            return extract_title
        else:
            filename_with_extension = os.path.basename(file_path)
            filename_without_extension, file_extension = os.path.splitext(filename_with_extension)
            return filename_without_extension

    def pause_music(self):
        if not self.music_paused:
            self.pause_button.grid(row=0, column=2, padx=(10, 0), pady=10, sticky='e')
            self.pause_button.configure(image=self.play_button_image, text="")
            pygame.mixer.music.pause()
            self.music_paused = True
        else:
            self.pause_button.grid(row=0, column=2, padx=(10, 0), pady=10, sticky='e')
            self.pause_button.configure(image=self.pause_button_image, text="")
            pygame.mixer.music.unpause()
            self.music_paused = False

    def next_music(self):
        # Play the next music in the playlist
        try:
            if self.current_index + 1 < len(self.music_playlist):
                self.current_index += 1

                get_fileName_or_title = self.get_fileName_and_title_for_player(self.music_playlist[self.current_index])
                if not self.music_playlist[self.current_index].lower().endswith("m4a"):
                    pygame.mixer.music.load(self.music_playlist[self.current_index])
                    pygame.mixer.music.play()

                    # update now playing label
                    self.now_playing_label.grid(row=0, column=0, padx=(10, 0), pady=10, sticky='w')
                    self.now_playing_label.configure(text=f"Now playing:\n{get_fileName_or_title}")
                else:
                    print("From next_music(): M4A file playback is not supported till date.")
                    notification_message = f"'M4A': {get_fileName_or_title} cannot be played.\nSkipped!"
                    self.show_notification(notification_message)

                # Queue all remaining songs in the playlist
                for i in range(self.current_index + 1, len(self.music_playlist)):
                    if not self.music_playlist[i].lower().endswith("m4a"):
                        pygame.mixer.music.queue(self.music_playlist[i])
            else:
                print("From next_music(): Resort or play any other file again!")
                notification_message = f"Resort or play any other file again!"
                self.show_notification(notification_message)
        except Exception as e:
            print(f"Exception: Error in next_music(). {str(e)}")
            notification_message = "Some error occured. Playback of 'M4A' file is not supported till date."
            self.show_notification(notification_message)

    def previous_music(self):
        # Play the previous music in the playlist
        try:
            if self.current_index - 1 >= 0:
                self.current_index -= 1

                get_fileName_or_title = self.get_fileName_and_title_for_player(self.music_playlist[self.current_index])
                if not self.music_playlist[self.current_index].lower().endswith("m4a"):
                    pygame.mixer.music.load(self.music_playlist[self.current_index])
                    pygame.mixer.music.play()

                    # update now playing label
                    self.now_playing_label.grid(row=0, column=0, padx=(10, 0), pady=10, sticky='w')
                    self.now_playing_label.configure(text=f"Now playing:\n{get_fileName_or_title}")
                else:
                    print("From previous_music(): M4A file playback is not supported till date.")
                    notification_message = f"'M4A': {get_fileName_or_title} cannot be played.\nSkipped!"
                    self.show_notification(notification_message)

                # Queue all remaining songs in the playlist
                for i in range(self.current_index + 1, len(self.music_playlist)):
                    if not self.music_playlist[i].lower().endswith("m4a"):
                        pygame.mixer.music.queue(self.music_playlist[i])
            else:
                print("From previous_music(): Resort or play any other file again!")
                notification_message = f"Resort or play any other file again!"
                self.show_notification(notification_message)
        except Exception as e:
            print(f"Exception: Error in previous_music(). {str(e)}")
            notification_message = "Some error occured. Playback of 'M4A' file is not supported till date."
            self.show_notification(notification_message)

    def sort_treeview(self, col):
        self.music_playlist = []

        # Exclude "sn" column from sorting
        if col == 0:
            return

        col -= 1

        # Toggle the sort order for the column
        if col in self.sort_order:
            self.sort_order[col] = not self.sort_order[col]
        else:
            self.sort_order[col] = False  # Default to ascending order

        reverse = self.sort_order[col]

        data = [(self.tree.set(item, col), item) for item in self.tree.get_children('')]
        data.sort(reverse=reverse, key=lambda x: str(x[0]).lower())  # Sort values case-insensitively

        for index, (val, item) in enumerate(data):
            self.tree.move(item, '', index)

        for index, (val, item) in enumerate(data):
            file_name = self.tree.item(item, 'values')[0]
            for root, dirs, files in os.walk(self.folder_path):
                if file_name in files:
                    file_path = os.path.join(root, file_name)
                    # found the file, add to the list
                    # Update the original order list based on the sorted order
                    self.music_playlist.append(file_path)

        # Update the column header arrow indicator (optional)
        self.update_column_indicator(col, reverse)
        self.update_serial_numbers()


    def update_column_indicator(self, col, reverse):
        # Remove " ▼" from the last sorted column
        if self.sort_column or self.sort_column == 0:
            if " ▼" in self.tree.heading(self.sort_column)["text"]:
                self.tree.heading(self.sort_column, text=self.tree.heading(self.sort_column)["text"].replace(" ▼", ""))
            elif " ▲" in self.tree.heading(self.sort_column)["text"]:
                self.tree.heading(self.sort_column, text=self.tree.heading(self.sort_column)["text"].replace(" ▲", ""))
        
        # Update the currently sorted column header to indicate sorting order
        arrow = " ▼" if self.sort_order.get(col, False) else " ▲"
        self.tree.heading(col, text=self.tree.heading(col)["text"].replace(" ▼", "") + arrow)
        self.sort_column = col


    def update_serial_numbers(self):
        for index, item in enumerate(self.tree.get_children('')):
            self.tree.item(item, text=index + 1)


    def select_album_art(self):
        file_types = [("Image files", "*.jpg;*.jpeg;*.png")]
        album_art_path = filedialog.askopenfilename(filetypes=file_types)

        # Ensure the selected file is an image
        if album_art_path and not album_art_path.lower().endswith((".jpg", ".jpeg", ".png")):
            print("Please select a valid image file.")
            self.open_error_message("Error! Invalid image selected!!", "Please select appropriate image file.\nIt accepts .jpg, .jpeg or, .png.")
        else:
            if album_art_path:
                with open(album_art_path, 'rb') as album_art_file:
                    self.album_art_data = album_art_file.read()
                    # Display the album art in the album_art_label
                    if self.album_art_data:
                        cover_art_image = Image.open(io.BytesIO(self.album_art_data))
                        photo = customtkinter.CTkImage(light_image=cover_art_image, dark_image=cover_art_image, size=(150, 150))
                        self.album_art_label.configure(image=photo, text="")
                        self.album_art_label.image = photo  # Keep a reference
                    else:
                        self.album_art_label.configure(image="")
                        self.album_art_label.image = None  # Remove the reference

    def insert_albumart_in_main_ui(self, audio):
        if audio is not None:
            album_art_data = None

            # Extract album art from MP3 using eyeD3
            if audio.filename.lower().endswith(".mp3"):
                audiofile = eyed3.load(audio.filename)
                if audiofile.tag and audiofile.tag.images:
                    album_art_data = audiofile.tag.images[0].image_data
            # Extract album art from m4a using mutagen MP4
            elif audio.filename.lower().endswith(".m4a"):
                audiofile = mutagen.mp4.MP4(audio.filename)
                if 'covr' in audiofile:
                    album_art_data = audiofile['covr'][0]
            # Extract album art from FLAC using mutagen
            elif audio.filename.lower().endswith(".flac"):
                audiofile = mutagen.flac.FLAC(audio.filename)
                if audiofile.pictures:
                    album_art_data = audiofile.pictures[0].data
            elif 'APIC:' in audio:
                album_art_data = audio['APIC:'].data
            else:
                print("Message: Album art not found or cannot be accessed.")
                self.album_art_label.configure(image="", text="No album art found\nfor this muisc.")
                self.album_art_label.image = None

            if album_art_data:
                image = Image.open(io.BytesIO(album_art_data))
                photo = customtkinter.CTkImage(light_image=image, dark_image=image, size=(150, 150))
                self.album_art_label.configure(image=photo, text="")
                self.album_art_label.image = photo
            else:
                # Clear the label if no album art is found in the ID3 tags
                self.album_art_label.configure(image="")
                self.album_art_label.image = None

    def on_treeview_select(self, event):
        file_path = None
        # Get the selected item from the Treeview
        selected_item = self.tree.selection()
        # store selected_item as global variable for refreshing it after tag update
        self.selected_items_in_treeview = selected_item
        self.add_trk_disc_total = False
        self.add_trk_disc_total_mp3 = False

        for entry_widget in self.editable_entries.values():
            entry_widget.configure(state='normal')

        if selected_item:
            # self.editable_flag = not self.editable_flag

            file_name = self.tree.item(selected_item, 'values')[0]
            self.file_name_for_check_after_ff_fd_mm = file_name
            for root, dirs, files in os.walk(self.folder_path):
                if file_name in files:
                    file_path = os.path.join(root, file_name)
                    # found the file, break out of the loop
                    break
            else:
                print(f"File '{file_name}' not found in the directory tree.")
            
            if file_path:
                try:
                    audio = mutagen.File(file_path, easy=True)
                except Exception as e:
                    print(f"An error occurred: {e}")
                    audio = None
                    self.corrupted_file_found =  True
                    notification_message = "This file is corrupted or cannot be accessed for updating metadata."
                    self.show_notification(notification_message)

                extract_metadata = self.get_metadata(file_path)
            else:
                self.open_alert_message("Alert! Refresh/Reselect folder path!!", "It looks like you have used other functionalities, please re-select the folder path to refresh the path changes.")

            update_entries = ["Title", "Album", "Album Artist", "Artist", "Genre", "Composer", "Comment", "Track", "Disc", "Total Tracks", "Year", "Total Discs"]

            if audio is not None:
                self.insert_albumart_in_main_ui(audio)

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
                        # update the music file type label in the row 0
                        # self.music_file_type.configure(text=f"Type: {file_name.split('.')[-1].lower()}")
                    elif key == "Bitrate":
                        entry_widget.configure(text=extract_metadata[key])
                    elif key == "Bit-Depth":
                        try:
                            # entry_widget.configure(text=extract_metadata[key])
                            entry_widget.configure(text=audio.info.bits_per_sample)
                        except Exception as e:
                            print(f"An error occurred: {e}")
                            entry_widget.configure(text="")
                            # show this notification only once to the user
                            if self.already_showed_bitdepth_notification:
                                pass
                            else:
                                self.already_showed_bitdepth_notification = True
                                notification_message = "Couldn't extract Bit-Depth of file type: 'mp3'."
                                self.show_notification(notification_message)
                            # print("My warning:-> Couldn't extract Bit-Depth.")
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
                    try:
                        entry_widget.delete(0, 'end')
                    except Exception as e:
                        print(f"An error occurred: {e}")
                        self.corrupt_file_print_once_only_message = True
                        
                if self.corrupt_file_print_once_only_message:
                    print("My AttributeError: 'CTkLabel' object has no attribute 'delete'.")

                self.album_art_label.configure(image="")
                self.album_art_label.image = None

                self.corrupt_file_print_once_only_message = False


    def select_folder(self):
        self.total_music_counter = 0
        if self.mm_ff_fd_used:
            folder_path = self.pass_folder_path_after_using_mm_ff_fd
        else:    
            folder_path = filedialog.askdirectory()
            self.pass_folder_path_after_using_mm_ff_fd = folder_path

        if folder_path:
            self.folder_path = folder_path
            self.folder_path_display.configure(state='normal')
            self.folder_path_display.delete(0, 'end')
            self.folder_path_display.insert(0, folder_path)
            self.folder_path_display.configure(state='readonly')

            # pass folder path for music manager, filter files, filter duplicates
            self.folder_path_pass_music_manager(folder_path)
            self.folder_path_pass_filter_duplicates(folder_path)
            self.folder_path_pass_filter_files(folder_path)

            # Clear the Treeview
            for item in self.tree.get_children():
                self.tree.delete(item)

            # Populate the Treeview with music file information
            for root, dirs, files in os.walk(folder_path):
                for file in files:
                    if any(file.lower().endswith("." + format) for format in self.supported_formats):
                        file_path = os.path.join(root, file)
                        self.file_info = self.get_music_file_info(file_path)
                        self.total_music_counter += 1
                        # Insert the item with a image, index/serial number, and values
                        item = self.tree.insert("", "end", image=self.file_info[0], text=self.total_music_counter, values=self.file_info[1:])
                        self.music_playlist.append(file_path)

            # Update total tracks label in row 0
            self.total_tracks_label.configure(text=f"Total: {self.total_music_counter}")

            if self.appearance_mode == "Light":
                # For Light mode
                # Apply the custom styles to the TreeView items based on their position
                for i, item in enumerate(self.tree.get_children()):
                    if i % 2 != 0:
                        self.tree.tag_configure("EvenRow.Treeview", background="#FAF9F6")
                        self.tree.item(item, tags=("EvenRow.Treeview",))
            else:
                # For Dark mode
                # Apply the custom styles to the TreeView items based on their position
                for i, item in enumerate(self.tree.get_children()):
                    if i % 2 != 0:
                        self.tree.tag_configure("EvenRow.Treeview", background="#262728")
                        self.tree.item(item, tags=("EvenRow.Treeview",))


    def refresh_after_ff_fd_mm(self):
        previous_file_not_found = False
        if self.file_name_for_check_after_ff_fd_mm:
            prev_file_name = self.file_name_for_check_after_ff_fd_mm
            for item in self.tree.get_children():
                values = self.tree.item(item, 'values')
                if values and values[0] == prev_file_name:
                    self.tree.selection_set(item)  # Select the row with the matching file path
                    previous_file_not_found = False
                    break
                else:
                    previous_file_not_found = True

            if previous_file_not_found:
                print("Previously selected file doesnot exists after the changes.")
        else:
            print("Previously selected file doesnot exists after the changes.")


    def refresh_treeview_after_tag_update(self, audio, file_path):
        if self.selected_items_in_treeview:
            selected_individual_item = self.selected_items_in_treeview[0]
            # Clear the Treeview selected item for refreshing updates
            for item in self.tree.get_children():
                if item == selected_individual_item:
                    item_index_of_selected_item = self.tree.index(item)
                    selected_individual_file_info = self.get_music_file_info(file_path)
                    # Re-insert the updated item at the same position
                    # increment the index to cover 0 start i.e.item_index_of_selected_item + 1
                    self.tree.item(item, image=selected_individual_file_info[0], text=item_index_of_selected_item + 1, values=selected_individual_file_info[1:])

            self.insert_albumart_in_main_ui(audio)
   
            if self.track_disc_error == True and self.error_message_display_for_save == False:
                self.open_error_message("Error! Invalid Track and/or Disc No.!!", "You have entered invalid Disc/Track number or/and Disc/Track total details.\n\nPlease input valid details and try again.\nHowever, your other changes are saved!")
            elif self.track_disc_error == False and self.error_message_display_for_save == True:
                self.open_error_message("Error! Invalid Year!!", "Please enter valid 'Year' data i.e., YYYY for 'mp3', and\n YYYY-MM-DD or YYYY-MM or YYYY for other file types.\nHowever, other changes have been saved.")
            elif self.track_disc_error == True and self.error_message_display_for_save == True:
                self.open_error_message("Error! Invalid Track and/or Disc No. and/or Year!!", "You have entered invalid Disc/Track number or/and Disc/Track total details.\n\Please enter valid data!.\nFor 'Year' data i.e., YYYY for 'mp3', and,\n YYYY-MM-DD or YYYY-MM or YYYY for other file types.\nHowever, your other changes are saved!")
            else:
                if self.corrupted_file_found == False and self.value_updated_to_save == True and self.album_art_updated == False:
                    notification_message = "Metadata updated successfully."
                    self.show_notification(notification_message)
                elif self.corrupted_file_found == False and self.value_updated_to_save == True and self.album_art_updated == True:
                    notification_message = "Metadata with Album art updated successfully."
                    self.show_notification(notification_message)
                elif self.corrupted_file_found == False and self.value_updated_to_save == False and self.album_art_updated == True:
                    notification_message = "Album art updated successfully."
                    self.show_notification(notification_message)
                else:
                    notification_message = "No changes made to save."
                    self.show_notification(notification_message)

            self.corrupted_file_found = False
            self.album_art_updated = False
            self.track_disc_error = False
            self.error_message_display_for_save = False
                
        # self.on_treeview_select(self.event_binding_selection_treeview)

    # Get the absolute path for the refreshering after updating or saving tags
    def get_item_path_of_selected_item_treeview(self, treeview_tree, selected_item_id):
        full_file_name = treeview_tree.item(selected_item_id, 'values')[0]
        for root, dirs, files in os.walk(self.folder_path):
            if full_file_name in files:
                absolute_file_path = os.path.join(root, full_file_name)
                # found the file, break out of the loop
                break

        return absolute_file_path


    def get_metadata(self, file_path):
        try:
            # for passing album art to distinguish more clearly (like in android music player)
            # audio = mutagen.File(file_path, easy=True)
            # if audio is not None:
            #     album_art_data = None

            #     # Extract album art from MP3 using eyeD3
            #     if audio.filename.lower().endswith(".mp3"):
            #         audiofile = eyed3.load(audio.filename)
            #         if audiofile.tag and audiofile.tag.images:
            #             album_art_data = audiofile.tag.images[0].image_data
            #     # Extract album art from FLAC using mutagen
            #     elif audio.filename.lower().endswith(".flac"):
            #         audiofile = mutagen.flac.FLAC(audio.filename)
            #         if audiofile.pictures:
            #             album_art_data = audiofile.pictures[0].data
            #     elif 'APIC:' in audio:
            #         album_art_data = audio['APIC:'].data
            #     else:
            #         print("Message: Album art not found or cannot be accessed.")

            #     if album_art_data:
            #         image = Image.open(io.BytesIO(album_art_data))
            #         # Resize the image to fit in row size
            #         desired_size = (25, 25)
            #         image = image.resize(desired_size, Image.BILINEAR)
            #         # Convert the PIL Image to a PhotoImage
            #         photo = ImageTk.PhotoImage(image)
            #     else:
            #         # Clear the label if no album art is found in the ID3 tags
            #         photo = ""
            #         print("Message: Album art not found or cannot be accessed.")
            photo = ""  # Remove it if above code uncommented

            song = taglib.File(file_path)
            # Extract track number and total tracks
            track_number, total_tracks = (song.tags.get("TRACKNUMBER", [""])[0].split('/') if song.tags.get("TRACKNUMBER") and '/' in song.tags.get("TRACKNUMBER", [""])[0] else [song.tags.get("TRACKNUMBER", [""])[0], ""]) if song.tags.get("TRACKNUMBER") else ("", "")
            
            # Extract disc number and total discs
            disc_number, total_discs = (song.tags.get("DISCNUMBER", [""])[0].split('/') if song.tags.get("DISCNUMBER") and '/' in song.tags.get("DISCNUMBER", [""])[0] else [song.tags.get("DISCNUMBER", [""])[0], ""]) if song.tags.get("DISCNUMBER") else ("", "")

            file_size = f"{os.path.getsize(file_path) / (1024 * 1024):.2f} MB"
            duration_in_seconds = song.length
            minutes = int(duration_in_seconds // 60)
            seconds = int(duration_in_seconds % 60)
            duration = f"{minutes:02}:{seconds:02}"
            bitrate = f"{song.bitrate} kbps"

            modifiedDate = os.path.getmtime(file_path)
            # Convert the timestamp to a formatted date
            formatted_date = datetime.fromtimestamp(modifiedDate).strftime("%Y/%m/%d %H:%M:%S")

            filename_with_extension = os.path.basename(file_path)
            filename_without_extension, file_extension = os.path.splitext(filename_with_extension)

            try: 
                year = song.tags.get("DATE", [""])[0] if "DATE" in song.tags else "" 
            except Exception as e: 
                print(f"An error occurred: {e}")
                year = ""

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
                "Year": year,
                "Comment": song.tags.get("COMMENT", [""])[0] if "COMMENT" in song.tags else "",
                "Bitrate": bitrate,
                "Bit-Depth": "use Tinytag",
                "Duration": duration,
                "Filesize": file_size,
                "Sample Rate": "use Tinytag",
                "album_art": photo,
                "modified_date": formatted_date,
                "Filename": filename_without_extension,
                "file_extension": file_extension,
            }
            return metadata
        except Exception as e:
            notification_message = "Some metadata could not be accessed. Try to filter files and try again."
            self.show_notification(notification_message)
            print("!!!!Exception Occured!!!!")
            print(f"Error: {str(e)}")
            return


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
        album_art = extract_metadata.get('album_art')
        modified_date = extract_metadata.get('modified_date')
        duration = extract_metadata.get('Duration')

        return (album_art, file_name, title, track_number, artist, album, album_artist, duration, file_ext, modified_date)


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
            if file_path:
                song = taglib.File(file_path)
            else:
                self.open_error_message("Error! No music file selected!!", "No file selected. \nPlease select a file to update.")
                return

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
                            print("Track number not valid or not entered.")
                            self.track_disc_error = True

                    # Remove all white spaces from the string
                    track_total_value = track_total_value.replace(" ", "")
                    if track_total_value.isdigit():
                        if int(track_total_value) > 0:
                            track = f"{track_number}/{track_total_value}"
                    elif track_number:
                            # Remove all white spaces from the string
                            track_number = track_number.replace(" ", "")
                            if track_number.isdigit():
                                track = f"{track_number}"
                    else:
                        track = ""
                        print("Track number not valid or  not entered.")
                        self.track_disc_error = True
                elif track_number:
                        # Remove all white spaces from the string
                        track_number = track_number.replace(" ", "")
                        if track_number.isdigit():
                            track = f"{track_number}"
                        else:
                            track = ""
                            print("Track number not valid or not entered.")
                            self.track_disc_error = True
                else:
                    track = ""
                    print("Track number not valid or not entered.")
                    self.track_disc_error = True
                    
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
                            self.track_disc_error = True
                    # Remove all white spaces from the string
                    disc_total_value = disc_total_value.replace(" ", "")
                    if disc_total_value.isdigit():
                        if int(disc_total_value) > 0:
                            disc = f"{disc_number}/{disc_total_value}"
                    elif disc_number:
                        # Remove all white spaces from the string
                        disc_number = disc_number.replace(" ", "")
                        if disc_number.isdigit():
                            disc = f"{disc_number}"
                    else:
                        disc = ""
                        print("Disc number not valid or not entered.")
                        self.track_disc_error = True
                elif disc_number:
                    # Remove all white spaces from the string
                    disc_number = disc_number.replace(" ", "")
                    if disc_number.isdigit():
                        disc = f"{disc_number}"
                    else:
                        disc = ""
                        print("Disc number not valid or not entered.")
                        self.track_disc_error = True
                else:
                    disc = ""
                    print("Disc number not valid or not entered.")
                    self.track_disc_error = True

                song.tags["DISCNUMBER"] = [disc]
            if "Year" in metadata:
                year_date = self.editable_entries["Year"].get()
                # song.tags["DATE"] = [metadata["Year"]]
                if file_path.lower().endswith(".mp3"):
                    # Check the length of the digit string
                    if len(year_date) == 4:
                        # Year is in YYYY format
                        song.tags["DATE"] = [year_date]
                    else:
                        # Year doesn't match either format
                        self.error_message_display_for_save = True
                else:
                    # Check the length of the digit string
                    if len(year_date) == 4:
                        # Year is in YYYY format
                        song.tags["DATE"] = [year_date]
                    elif (len(year_date) == 7 and year_date[4] == "-" and year_date[5:].isdigit()) or (len(year_date) == 10 and year_date[4] == "-" and year_date[7] == "-" and year_date[5:7].isdigit() and year_date[8:].isdigit()):
                        # Year is in YYYY-MM format or YYYY-MM-DD format
                        song.tags["DATE"] = [year_date]
                    else:
                        # Year doesn't match either format
                        self.error_message_display_for_save = True # message will be passed (from refresh function)

            if "Comment" in metadata:
                song.tags["COMMENT"] = [metadata["Comment"]]

            song.save()
        except Exception as e:
            print(f"Error: {str(e)}")
            notification_message = "Some problem occured while saving tags. Recheck the input data."
            self.show_notification(notification_message)


    def save_metadata(self):
        file_path = None
        self.value_updated_to_save = False
        self.album_art_updated = False
        get_metadata_to_compare = []
        
        if self.editable_flag:
            self.enable_editing()

        # Save the edited metadata
        selected_item = self.tree.selection()
        if self.folder_path:
            if selected_item:
                file_name = self.tree.item(selected_item, 'values')[0]
                for root, dirs, files in os.walk(self.folder_path):
                    if file_name in files:
                        file_path = os.path.join(root, file_name)
                        # found the file, break out of the loop
                        break
        else:
            self.open_error_message("Error! No folder selected!!", "No folder selected. There are no files to save.")
            return


        try:
            if file_path:
                get_metadata_to_compare = self.get_metadata(file_path)

            for meta_key, format_key in self.metadata_key_mapping.items():
                if meta_key not in self.exclude_labels:
                    if meta_key in get_metadata_to_compare:
                        if self.editable_entries[meta_key].get() == get_metadata_to_compare[meta_key]:
                            new_value = ""
                        else:
                            new_value = self.editable_entries[meta_key].get()

                    if new_value:
                        self.value_updated_to_save = True
                        metadata_to_update = {meta_key: new_value}
                        if file_path:
                            self.update_metadata(file_path, metadata_to_update)
                        else:
                            self.open_error_message("Error! No music file selected!!", "No file selected. \nPlease select a file to update.")
                            return

            if self.value_updated_to_save == True:
                # self.value_updated_to_save = False
                print("Updated Successfully!")
            else:
                print("No value changed to update.")
        except Exception as e:
            print(f"Error: {str(e)}")

        # Disable the editable entry widgets
        for label, entry_widget in self.editable_entries.items():
            if label in self.complete_editable_labels:
                entry_widget.configure(state='readonly')
        self.album_art_label.configure(image="")
        # self.album_art_data = None

        try:
            if file_path:
                # Updating album art
                try:
                    audio = mutagen.File(file_path, easy=True)
                except Exception as e:
                    print(f"An error occurred: {e}")
                    audio = None
                    self.corrupted_file_found = True
                    notification_message = "This file is corrupted or cannot be accessed for updating metadata."
                    self.show_notification(notification_message)
            else:
                self.open_error_message("Error! No music file selected!!", "No file selected. \nPlease select a file to update.")
                return

            if self.album_art_data:
                # Update album art in MP3 using eyeD3
                if audio.filename.lower().endswith(".mp3"):
                    audiofile = eyed3.load(audio.filename)
                    audiofile.tag.images[0].image_data = self.album_art_data
                    audiofile.tag.save()
                    self.album_art_updated = True

                # Update album art in m4a using mutagen MP4
                elif audio.filename.lower().endswith(".m4a"):
                    audiofile = mutagen.mp4.MP4(audio.filename)
                    if 'covr' in audiofile:
                        # Remove existing cover art (if any)
                        del audiofile['covr']

                    # Add the new album art
                    audiofile['covr'] = [self.album_art_data]
                    audiofile.save()
                    self.album_art_updated = True

                # Update album art in FLAC using mutagen
                elif audio.filename.lower().endswith(".flac"):
                    audiofile = mutagen.flac.FLAC(audio.filename)
                    audiofile.pictures[0].data = self.album_art_data
                    audiofile.save()
                    self.album_art_updated = True

                # Update album art in other formats using mutagen
                elif 'APIC:' in audio:
                    audiofile = mutagen.File(audio.filename)
                    audiofile['APIC:'].data = self.album_art_data
                    audiofile.save()
                    self.album_art_updated = True

                else:
                    print("Message: Could not update the album art.")
                    notification_message = "Could not update the album art."
                    self.show_notification(notification_message)
                    self.album_art_data = None
                    self.album_art_updated = False
            
            self.album_art_data = None

            if self.editable_entries["Filename"].get() != get_metadata_to_compare["Filename"]:
                new_filename = self.editable_entries["Filename"].get() + get_metadata_to_compare["file_extension"]
                self.value_updated_to_save = True
                os.rename(file_path, os.path.join(os.path.dirname(file_path), new_filename))
                file_path = os.path.join(os.path.dirname(file_path), new_filename)

            audio = mutagen.File(file_path, easy=True)
            if audio is not None:
                self.refresh_treeview_after_tag_update(audio, file_path)

        except Exception as e:
            # Handle the exception, e.g., show an error message to the user
            print(f"An error occurred: {e}")

    # Tooggles ---------------------------------------------------------------------------------------
    # Toggle the frames manager, filter, duplicates

    def toggle_tag_frame_and_music_manager(self):
        if self.tag_frame_visible:
            self.paned_window.remove(self.tag_frame)
            self.tag_frame_visible = False
            self.toggle_button_mm.configure(text="Tag Editor")
            self.music_manager_window_frame()
            self.update_path_label_music_manager()
        elif self.flag_music_manager_frame:
            self.paned_window.remove(self.music_manager_frame)
            self.flag_music_manager_frame = False
            self.toggle_button_mm.configure(text="Music Manager")
            self.metadata_editor_window_frame()
        elif self.flag_filter_duplicates_frame_visible:
            self.paned_window.remove(self.frame_filter_duplicate)
            self.flag_filter_duplicates_frame_visible = False
            self.toggle_button_fd.configure(text="Filter Duplicates")
            self.toggle_button_mm.configure(text="Tag Editor")
            self.music_manager_window_frame()
            self.update_path_label_music_manager()
        elif self.flag_filter_files_frame_visible:
            self.paned_window.remove(self.filter_files_frame_ff)
            self.flag_filter_files_frame_visible = False
            self.toggle_button_ff.configure(text="Filter Files")
            self.toggle_button_mm.configure(text="Tag Editor")
            self.music_manager_window_frame()
            self.update_path_label_music_manager()


    def toggle_tag_frame_and_filter_duplicates(self):
        if self.tag_frame_visible:
            self.paned_window.remove(self.tag_frame)
            self.tag_frame_visible = False
            self.toggle_button_fd.configure(text="Tag Editor")
            self.filter_duplicates_window()
            self.update_path_label_filter_duplicates()
        elif self.flag_music_manager_frame:
            self.paned_window.remove(self.music_manager_frame)
            self.flag_music_manager_frame = False
            self.toggle_button_mm.configure(text="Music Manager")
            self.toggle_button_fd.configure(text="Tag Editor")
            self.filter_duplicates_window()
            self.update_path_label_filter_duplicates()
        elif self.flag_filter_duplicates_frame_visible:
            self.paned_window.remove(self.frame_filter_duplicate)
            self.flag_filter_duplicates_frame_visible = False
            self.toggle_button_fd.configure(text="Filter Duplicate")
            self.metadata_editor_window_frame()
        elif self.flag_filter_files_frame_visible:
            self.paned_window.remove(self.filter_files_frame_ff)
            self.flag_filter_files_frame_visible = False
            self.toggle_button_ff.configure(text="Filter Files")
            self.toggle_button_fd.configure(text="Tag Editor")
            self.filter_duplicates_window()
            self.update_path_label_filter_duplicates()


    def toggle_tag_frame_and_filter_files(self):
        if self.tag_frame_visible:
            self.paned_window.remove(self.tag_frame)
            self.tag_frame_visible = False
            self.toggle_button_ff.configure(text="Tag Editor")
            self.frame_for_file_filter_by_extension()
            self.update_path_label_filter_files()
        elif self.flag_music_manager_frame:
            self.paned_window.remove(self.music_manager_frame)
            self.flag_music_manager_frame = False
            self.toggle_button_mm.configure(text="Music Manager")
            self.toggle_button_ff.configure(text="Tag Editor")
            self.frame_for_file_filter_by_extension()
            self.update_path_label_filter_files()
        elif self.flag_filter_duplicates_frame_visible:
            self.paned_window.remove(self.frame_filter_duplicate)
            self.flag_filter_duplicates_frame_visible = False
            self.toggle_button_fd.configure(text="Filter Duplicates")
            self.toggle_button_ff.configure(text="Tag Editor")
            self.frame_for_file_filter_by_extension()
            self.update_path_label_filter_files()
        elif self.flag_filter_files_frame_visible:
            self.paned_window.remove(self.filter_files_frame_ff)
            self.flag_filter_files_frame_visible = False
            self.toggle_button_ff.configure(text="Filter Files")
            self.metadata_editor_window_frame()
            


    # ==================================================================================================
    # Start for the music manager ui

    def music_manager_window_frame(self):
        self.flag_music_manager_frame = True

        self.music_manager_frame = customtkinter.CTkFrame(self.paned_window)
        self.paned_window.add(self.music_manager_frame)

        row = 0
        font_for_music_manager = ("Helvetica", 11.5)
      

        self.frame_for_music_manager = customtkinter.CTkFrame(self.music_manager_frame)
        self.frame_for_music_manager.grid(row=row, sticky='we', padx=10, pady=(10, 5))

        customtkinter.CTkLabel(self.frame_for_music_manager, text="Source:        ").grid(row=row, column=0, sticky='w', padx=(10, 0), pady=5)

        self.music_manager_folder_entry_mm = customtkinter.CTkEntry(self.frame_for_music_manager)
        self.music_manager_folder_entry_mm.grid(row=row, column=1, sticky='we', padx=(5, 5), pady=5)

        self.button_for_music_manager_mm = customtkinter.CTkButton(self.frame_for_music_manager, text="Select Folder", command=self.select_music_manager_folder_path).grid(row=row, column=4, padx=(5, 10), pady=5, sticky='w')
        row += 1

        self.frame_for_music_manager.grid_rowconfigure(0, weight=1)
        self.frame_for_music_manager.grid_columnconfigure(1, weight=4)
        self.frame_for_music_manager.grid_columnconfigure((0, 2), weight=1)
        

        self.renamed_music_folder_frame_mm = customtkinter.CTkFrame(self.music_manager_frame)
        self.renamed_music_folder_frame_mm.grid(row=row, sticky='we', pady=(5, 10), padx=10)

        customtkinter.CTkLabel(self.renamed_music_folder_frame_mm, text="Destination:").grid(row=row, column=0, sticky='w', padx=(10, 0), pady=5)

        self.renamed_music_folder_entry_mm = customtkinter.CTkEntry(self.renamed_music_folder_frame_mm)
        # self.renamed_music_folder_entry_mm.configure(width=500)
        self.renamed_music_folder_entry_mm.grid(row=row, column=1, sticky='we', padx=(5, 5), pady=5)

        self.renamed_music_folder_button_mm = customtkinter.CTkButton(self.renamed_music_folder_frame_mm, text="Select Folder", command=self.select_renamed_music_folder)
        self.renamed_music_folder_button_mm.grid(row=row, column=4, padx=(5, 10), pady=5, sticky='w')
        row += 1

        self.renamed_music_folder_frame_mm.grid_rowconfigure(1, weight=1)
        self.renamed_music_folder_frame_mm.grid_columnconfigure(1, weight=4)
        self.renamed_music_folder_frame_mm.grid_columnconfigure((0, 2), weight=1)

        self.path_label_mm = customtkinter.CTkLabel(self.music_manager_frame, text="")
        self.path_label_mm.grid(row=row, sticky='we', pady=(0, 5))
        row += 1

        multi_frame_mm = customtkinter.CTkFrame(self.music_manager_frame, width=50)
        multi_frame_mm.grid(row=row, sticky='we', padx=10, pady=(5, 25))

        # for labels
        labels_frame_mm = customtkinter.CTkFrame(multi_frame_mm)
        labels_frame_mm.grid(row=row, sticky='we', padx=5, pady=5)
        row += 1

        customtkinter.CTkLabel(labels_frame_mm, text="Select File Renaming Format:").grid(row=row, column=0, sticky='we', padx=(10,28), pady=5)
        customtkinter.CTkLabel(labels_frame_mm, text="Select File Name Separator:").grid(row=row, column=1, sticky='we', padx=(0, 30), pady=5)
        customtkinter.CTkLabel(labels_frame_mm, text="Select Folder Naming Format:").grid(row=row, column=2, sticky='we', padx=(0, 20), pady=5)
        customtkinter.CTkLabel(labels_frame_mm, text="Add Track Number:").grid(row=row, column=3,columnspan = 2, sticky='nswe', padx=(0, 10), pady=5)
        row += 1

        # for dropdown button and track number
        combobox_frame_mm = customtkinter.CTkFrame(multi_frame_mm)
        combobox_frame_mm.grid(row=row, sticky='we', padx=5, pady=5)
        combobox_frame_mm.grid_columnconfigure((1, 2, 3, 4), weight=1)

        self.rename_format_combobox_mm = customtkinter.CTkComboBox(combobox_frame_mm, values=["Title", "Title - Artist", "Artist - Title", "Title - Album", "Title - Album Artist"], width=165, state="readonly")
        self.rename_format_combobox_mm.grid(row=row, column=0, sticky='we', padx=(10,15), pady=5)
        self.rename_format_combobox_mm.set("Title - Artist")

        self.separator_combobox_mm = customtkinter.CTkComboBox(combobox_frame_mm, values=["Hyphen: Name - Name", "Bracket: Name (Name)"], width=190, state="readonly")
        self.separator_combobox_mm.grid(row=row, column=1, sticky='we', padx=(0, 20), pady=5)
        self.separator_combobox_mm.set("Hyphen: Name - Name")

        self.folder_naming_combobox_mm = customtkinter.CTkComboBox(combobox_frame_mm, values=["Album", "Album Artist", "Artist"], state="readonly", width=145) 
        self.folder_naming_combobox_mm.grid(row=row, column=2, sticky='we', padx=(0, 20), pady=5)
        self.folder_naming_combobox_mm.set("Artist")

        self.track_number_option_mm = customtkinter.StringVar()
        yes_radio = customtkinter.CTkRadioButton(combobox_frame_mm, text="Yes", variable=self.track_number_option_mm, value="Yes", radiobutton_width=17, radiobutton_height=17)
        yes_radio.grid(row=row, column=3, sticky='we', padx=(0, 0), pady=5)
        no_radio = customtkinter.CTkRadioButton(combobox_frame_mm, text="No", variable=self.track_number_option_mm, value="No", radiobutton_width=17, radiobutton_height=17)
        no_radio.grid(row=row, column=4, sticky='we', padx=(0, 0), pady=5)
        self.track_number_option_mm.set("No")
        row += 1

        self.process_button_mm = customtkinter.CTkButton(self.music_manager_frame, text="Click to rename and manage!", command=self.process_music_collection)
        self.process_button_mm.grid(row=row, sticky='ns', padx=10, pady=(10, 15))
        row += 1

        self.message_text_mm = customtkinter.CTkTextbox(self.music_manager_frame, wrap="word", corner_radius=7)
        self.message_text_mm.grid(row=row, padx=10, sticky='we', pady=2)
        self.message_text_mm.configure(height=210, scrollbar_button_color="grey")
        row += 1

        self.clear_messages_button_mm = customtkinter.CTkButton(self.music_manager_frame, text="Clear Messages", command=self.clear_messages)
        self.clear_messages_button_mm.grid(row=row, sticky='e', padx=10, pady=5, column=0)
        row += 1

        customtkinter.CTkLabel(self.music_manager_frame, wraplength=500, justify="center", text="For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Arial", 11)).grid(row=row, sticky='we', pady=2)
        row += 1

        first_message_mm = "This 'Music Manager' program manages the music file in the format you select. If the required information (metadata) is missing, it makes no changes.\nFor checking duplicates it uses the filename (renamed and named) which is generated using file metadata. For checking duplicates you can also use 'Filter Duplicates' app to separate duplicates.\n\nThis program: \n   - Organizes your music files by renaming them based on their tags.\n   - Handles various music file formats, including MP3, FLAC, WAV, and many more.\n   - Offers quite a variety of file name formats to choose from:\n           - Title\n           - Title - Artist (e.g. Blinding Lights  - The Weeknd)\n           - Title - Album (e.g. Blinding Lights  - After Hours)\n           - Artist - Title\n           - Title - Album Artist\n   - Has options to choose a file name separator for separating tags:\n           - Hyphen  --  'Name - Name' (e.g. Blinding Lights  - The Weeknd)\n           - Small brackets  --  'Name (Name)' (e.g. Blinding Lights (The Weeknd))\n   - Lets you to choose the destination folder names in different formats:\n           - Artist (e.g. The Weeknd)\n           - Album (e.g. After Hours)\n           - Album Artist\n   - You can choose to keep the Track Number when renaming the file."
        self.message_text_mm.insert("end", first_message_mm)
        self.music_manager_frame.update()

        # Configure the grid column and row weights for resizing
        # self.music_manager_frame.grid_rowconfigure(2, weight=1)  # Make the first row expand vertically
        for row_index in range(11):
            self.music_manager_frame.grid_rowconfigure(row_index, weight=1)
        self.music_manager_frame.grid_columnconfigure(0, weight=1)  # Make the second column expand horizontally


    def folder_path_pass_music_manager(self, folder_path):
        self.path_of_music_manager = folder_path
        if self.flag_music_manager_frame:
            self.music_manager_folder_entry_mm.delete(0, "end")
            self.renamed_music_folder_entry_mm.delete(0, "end")
            self.music_manager_folder_entry_mm.insert(0, self.path_of_music_manager)
            self.update_path_label_music_manager()


    def select_music_manager_folder_path(self):
        self.path_of_music_manager = filedialog.askdirectory()
        self.music_manager_folder_entry_mm.delete(0, "end")
        self.music_manager_folder_entry_mm.insert(0, self.path_of_music_manager)
        self.update_path_label_music_manager()


    def select_renamed_music_folder(self):
        self.renamed_music_folder = filedialog.askdirectory()
        self.renamed_music_folder_entry_mm.delete(0, "end")
        self.renamed_music_folder_entry_mm.insert(0, self.renamed_music_folder)
        self.update_path_label_music_manager()


    def update_path_label_music_manager(self):
        if self.path_of_music_manager and self.renamed_music_folder:
            source_text = f"Source: {self.path_of_music_manager}"
            destination_text = f"Destination: {self.renamed_music_folder}"
            self.music_manager_folder_entry_mm.delete(0, "end")
            self.music_manager_folder_entry_mm.insert(0, self.path_of_music_manager)
            self.renamed_music_folder_entry_mm.delete(0, "end")
            self.renamed_music_folder_entry_mm.insert(0, self.renamed_music_folder)
            self.path_label_mm.configure(text=source_text + "\n" + destination_text)
        elif self.path_of_music_manager:
            source_text = f"Source: {self.path_of_music_manager}"
            self.music_manager_folder_entry_mm.delete(0, "end")
            self.music_manager_folder_entry_mm.insert(0, self.path_of_music_manager)
            self.path_label_mm.configure(text=source_text)
        elif self.renamed_music_folder:
            destination_text = f"Destination: {self.renamed_music_folder}"
            self.renamed_music_folder_entry_mm.delete(0, "end")
            self.renamed_music_folder_entry_mm.insert(0, self.renamed_music_folder)
            self.path_label_mm.configure(text=destination_text)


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
                if file.lower().endswith(('.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', '.m4a')):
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
            self.message_text_mm.insert("end", feedback_message_start)
            feedback_inserted = True

        selected_format = self.rename_format_combobox_mm.get()
        selected_folder_naming = self.folder_naming_combobox_mm.get()
        selected_separator = self.separator_combobox_mm.get()
        track_number_selection = self.track_number_option_mm.get()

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
                self.message_text_mm.insert("end", message)
                self.message_text_mm.see("end")
                message = ""

            else:
                if not os.path.exists(dest_folder):
                    os.makedirs(dest_folder)
                shutil.move(file_path, new_file_path)

                counter += 1

                # print(f"\nMoved '{file}' to '{dest_folder}'." if tag.title else f"Moved '{file}' to '{dest_folder}'. (Title is unavailable)")
                
                message += f"Moved '{file}' to '{dest_folder}'.\n" if tag.title else f"Moved '{file}' to '{dest_folder}'. (Title is unavailable)\n"

                self.message_text_mm.insert("end", message)
                self.message_text_mm.see("end")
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

        # self.message_text_mm.delete(1.0, "end")
        self.message_text_mm.insert("end", message)
        self.message_text_mm.see("end")

        # reload the main treeview for the path/file changes
        self.mm_ff_fd_used = True
        self.select_folder()
        self.mm_ff_fd_used = False
        self.refresh_after_ff_fd_mm()


    def open_info_message(self, title, message):
        CustomMessageBox(self.root, title, message, "info")

    def open_error_message(self, title, message):
        CustomMessageBox(self.root, title, message, "error")

    def open_alert_message(self, title, message):
        CustomMessageBox(self.root, title, message, "alert")

    def open_success_message(self, title, message):
        CustomMessageBox(self.root, title, message, "success")

    def show_separate_music_dialog(self):
        separate_dialog = FilterMusic()
        self.message_text_mm.insert("end", "\n\nFilter Files window opened!\n")
        self.message_text_mm.see("end")
        self.music_manager_frame.update()    
        separate_dialog.run()

    def run_filter_duplicates(self):
        another_dialog = DuplicateMusicFilter()
        self.message_text_mm.insert("end", "\n\nFilter Duplicates window opened!\n")
        self.message_text_mm.see("end")
        self.music_manager_frame.update()    
        another_dialog.run()
        
    def clear_messages(self):
        self.message_text_mm.delete(1.0, "end")

    # End of Music Manager
    # ===========================================================================================================

    # Start of Filter Files

    def filter_duplicates_window(self):
        self.flag_filter_duplicates_frame_visible = True

        self.frame_filter_duplicate = customtkinter.CTkFrame(self.paned_window)
        self.paned_window.add(self.frame_filter_duplicate)

        row = 0
        # font_for_filter_duplicates = ("Helvetica", 11.5)

        self.frame_for_filter_folder_selection = customtkinter.CTkFrame(self.frame_filter_duplicate)
        self.frame_for_filter_folder_selection.grid(row=row, sticky='we', padx=10, pady=(10, 5))

        customtkinter.CTkLabel(self.frame_for_filter_folder_selection, text="Source       :").grid(row=row, sticky='w', column=0, padx=(10,0), pady=(10, 5))
        self.source_folder_entry_fd = customtkinter.CTkEntry(self.frame_for_filter_folder_selection)
        self.source_folder_entry_fd.configure(width=250)
        self.source_folder_entry_fd.grid(row=row, sticky='we', column=1, padx=(5,5), pady=(10, 5))

        customtkinter.CTkButton(self.frame_for_filter_folder_selection, text="Select Folder", command=self.select_source_folder).grid(row=row, sticky='e', column=2, padx=(5,10), pady=(10, 5))
        row += 1

        customtkinter.CTkLabel(self.frame_for_filter_folder_selection, text="Destination:").grid(row=row, sticky='w', column=0, padx=(10,0), pady=(10, 10))
        self.destination_folder_entry_fd = customtkinter.CTkEntry(self.frame_for_filter_folder_selection)
        self.destination_folder_entry_fd.configure(width=250)
        self.destination_folder_entry_fd.grid(row=row, sticky='we', column=1, padx=(5, 5), pady=(10, 10))

        customtkinter.CTkButton(self.frame_for_filter_folder_selection, text="Select Folder", command=self.select_destination_folder).grid(row=row, column=2, sticky='e', padx=(5,10), pady=(10, 10))
        row += 1

        self.frame_for_filter_folder_selection.grid_rowconfigure((0, 1), weight=1)
        self.frame_for_filter_folder_selection.grid_columnconfigure(1, weight=2)
        self.frame_for_filter_folder_selection.grid_columnconfigure((0, 2), weight=1)

        customtkinter.CTkLabel(self.frame_filter_duplicate, text="Filter Duplicates By:").grid(row=row, sticky='we', pady=(10, 0))
        row += 1

        duplicate_options_fd = ["Title", "Album Name", "Artist", "Album Artist", "Title and Album", "Title and Artist", "Title and Album Artist"]
        self.duplicate_option_fd = customtkinter.CTkComboBox(self.frame_filter_duplicate, values=duplicate_options_fd, state="readonly", width=176)
        self.duplicate_option_fd.grid(row=row, sticky='ns', pady=(0, 5))
        self.duplicate_option_fd.set("Title and Album")
        row += 1

        self.duplicate_option_fd.configure(command=self.alert_message_option)

        customtkinter.CTkButton(self.frame_filter_duplicate, text="Filter Duplicates", command=self.filter_duplicates).grid(row=row, sticky='ns', pady=(25, 15))
        row += 1

        self.feedback_text_fd = customtkinter.CTkTextbox(self.frame_filter_duplicate, wrap="word", corner_radius=7)
        self.feedback_text_fd.grid(row=row, sticky='we', padx=(10,10), pady=(10, 5))
        self.feedback_text_fd.configure(height=240, scrollbar_button_color="grey")
        row += 1

        customtkinter.CTkButton(self.frame_filter_duplicate, text="Clear Message", command=self.clear_feedback).grid(row=row, sticky='e', padx=(10,10), pady=(0, 15))
        row += 1

        customtkinter.CTkLabel(self.frame_filter_duplicate, wraplength=500, justify="center", text="For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Arial", 11)).grid(row=row, sticky='we', padx=(10,10), pady=(20, 5))
        row += 1

        first_feedback_message_fd = ""
        first_feedback_message_fd += f"Finding duplicates by comparing metadata takes numerious steps depending on the total number of files used at once. So, you can use small batch at once for very fast performance or use giant batch for moderately fast performance.\n\nFilter Duplicates (this program):\n   - Filters music files by selecting different comparison options. It mainly uses the metadata of the file rather than the filename. You get to choose from the following options:\n          - Title\n          - Artist\n          - Album\n          - Album Artist\n          - Title and Artist\n          - Title and Album\n          - Title and Album Artist\n   - This script can handle a wide range of music file types, ensuring compatibility with popular music formats like .mp3, .flac, .wav, .aif, .m4a, and many more.\n\n\nFor more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n\n"
        self.feedback_text_fd.insert("end", first_feedback_message_fd)
        self.frame_filter_duplicate.update_idletasks() 

        for row_index in range(9):
            self.frame_filter_duplicate.grid_rowconfigure(row_index, weight=1)
        self.frame_filter_duplicate.grid_columnconfigure(0, weight=1)  # Make the second column expand horizontally
        

    def alert_message_option(self, event):
        single_duplicate_option = self.duplicate_option_fd.get()
        alert_options = ["Title", "Album Name", "Artist", "Album Artist"]
        alert_feedback_message = ""
        if single_duplicate_option in alert_options:
            alert_feedback_message += f"\nYou've chosen single tag! Think twice before choosing single tag while filtering duplicates.\n\nI always recommend using multiple tag options like:\n'Title and Album', 'Title and Artist', and/or 'Title and Album Artist'.\n\nUsing two tag options will keep you on a safer side while making comparision.\n\nNote: When you use larger batch, the program may seem overloaded. But, don't close the program, you'll get results as purposed. Don't worry! the program works as intended, just choose options wisely.\n\nFor more info visit:https://github.com/shivathapaa/GUI-for-Music-Manager\n"
            self.update_feedback(alert_feedback_message)
            self.open_alert_message("Alert! Choose options wisely!!", "Think twice before choosing single tag while filtering duplicates.\nI recommend using multiple tag options.\nYou can still use single tag if you want.")
        else:
            alert_feedback_message += f"\n\nGreat! you've chosen multiple tag option.\n\nI always recommend using multiple tag options like:\n'Title and Album', 'Title and Artist', and/or 'Title and Album Artist'.\n\nUsing two tag options will keep you on a safer side while making comparision.\n\nNote: When you use larger batch, the program may seem overloaded. But, don't close the program, you'll get results as purposed. Don't worry! the program works as intended, just choose options wisely.\n\nFor more info visit:https://github.com/shivathapaa/GUI-for-Music-Manager\n\n"
            self.update_feedback(alert_feedback_message)


    def folder_path_pass_filter_duplicates(self, folder_path):
        self.source_dup_folder_fd = folder_path
        if self.flag_filter_duplicates_frame_visible:
            self.source_folder_entry_fd.delete(0, "end")
            self.destination_folder_entry_fd.delete(0, "end")
            self.source_folder_entry_fd.insert(0, self.source_dup_folder_fd)
            self.update_path_label_filter_duplicates()

    def select_source_folder(self):
        self.source_dup_folder_fd = self.get_directory_dialog()
        # self.source_folder.set(self.source_dup_folder_fd)
        self.source_folder_entry_fd.delete(0, "end")
        self.source_folder_entry_fd.insert(0, self.source_dup_folder_fd)

    def select_destination_folder(self):
        self.destination_dup_folder_fd = self.get_directory_dialog()
        # self.destination_folder.set(self.destination_dup_folder_fd)
        self.destination_folder_entry_fd.delete(0, "end")
        self.destination_folder_entry_fd.insert(0, self.destination_dup_folder_fd)

    def update_path_label_filter_duplicates(self):
        if self.source_dup_folder_fd and self.destination_dup_folder_fd:
            self.source_folder_entry_fd.delete(0, "end")
            self.source_folder_entry_fd.insert(0, self.source_dup_folder_fd)
            self.destination_folder_entry_fd.delete(0, "end")
            self.destination_folder_entry_fd.insert(0, self.destination_dup_folder_fd)
        elif self.source_dup_folder_fd:
            self.source_folder_entry_fd.delete(0, "end")
            self.source_folder_entry_fd.insert(0, self.source_dup_folder_fd)
        elif self.destination_dup_folder_fd:
            self.destination_folder_entry_fd.delete(0, "end")
            self.destination_folder_entry_fd.insert(0, self.destination_dup_folder_fd)

    def get_directory_dialog(self):
        top = customtkinter.CTkToplevel(self.frame_filter_duplicate)
        top.withdraw()
        folder = filedialog.askdirectory(parent=top)
        top.destroy()
        return folder

    def clear_feedback(self):
        self.feedback_text_fd.delete(1.0, "end")

    def filter_duplicates(self):
        source_folder = self.source_dup_folder_fd
        destination_folder = self.destination_dup_folder_fd
        duplicate_option = self.duplicate_option_fd.get()

        if not source_folder or not destination_folder:
            self.open_error_message("Error! Path not selected!!", "Please select both source and destination folders.")
            return

        if not os.path.exists(destination_folder):
            os.makedirs(destination_folder)

        feedback_message = ""
        found_music = False
        duplicates_found = False
        duplicate_file_names = []

        feedback_inserted = False
        feedback_message_start = f"\n\n---------------------------------------NEW START---------------------------------------\n\n"

        counterFirstLvl = 0
        counterSecondLvl = 0
        counterThirdLvl = 0
        counterFourthLvl = 0
        counterFifthLvl = 0
        anothercounter = 0

        # dictionary to store file paths
        duplicate_files = {}
        dup_lvl_one = {}
        dup_lvl_two = {}
        dup_lvl_three = {}
        dup_lvl_four = {}
        destination_path = ""

        for root, dirs, files in os.walk(source_folder):
            for file in files:
                if file.lower().endswith(('.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', '.m4a')):
                    found_music = True
                    file_path = os.path.join(root, file)

                    if duplicate_option == "Title":
                        tag = self.get_tag(file_path)
                        key = tag.title if tag and tag.title is not None and tag.title.strip() != "" else file
                    elif duplicate_option == "Album Name":
                        tag = self.get_tag(file_path)
                        key = tag.album if tag and tag.album is not None and tag.album.strip() != "" else file
                    elif duplicate_option == "Artist":
                        tag = self.get_tag(file_path)
                        key = tag.artist if tag and tag.artist is not None and tag.artist.strip() != "" else file
                    elif duplicate_option == "Album Artist":
                        tag = self.get_tag(file_path)
                        key = tag.albumartist if tag and tag.albumartist is not None and tag.albumartist.strip() != "" else file
                    elif duplicate_option == "Title and Album":
                        tag = self.get_tag(file_path)
                        key = f"{tag.title} - {tag.album}" if tag and tag.title is not None and tag.title.strip() != "" and tag.album is not None and tag.album.strip() != "" else file
                    elif duplicate_option == "Title and Artist":
                        tag = self.get_tag(file_path)
                        key = f"{tag.title} - {tag.artist}" if tag and tag.title is not None and tag.title.strip() != "" and tag.artist is not None and tag.artist.strip() != "" else file
                    elif duplicate_option == "Title and Album Artist":
                        tag = self.get_tag(file_path)
                        key = f"{tag.title} - {tag.albumartist}" if tag and tag.title is not None and tag.title.strip() != "" and tag.albumartist is not None and tag.albumartist.strip() != "" else file
                    else:
                        key = file


                    if key in duplicate_files:
                        duplicates_found = True
                        if not feedback_inserted:
                            self.feedback_text_fd.insert("end", feedback_message_start)
                            feedback_inserted = True

                        duplicate_subfolder = os.path.join(destination_folder, "Duplicates", f"A-01 Duplicates by {duplicate_option}")
                        if not os.path.exists(duplicate_subfolder):
                            os.makedirs(duplicate_subfolder)
                        
                        if key not in dup_lvl_one:
                            dup_lvl_one[key] = file_path
                            destination_path = os.path.join(duplicate_subfolder, file)
                            counterFirstLvl += 1
                        else:
                            if key not in dup_lvl_two:
                                dup_lvl_two[key] = file_path
                                lvl2_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "A-02 Second Copy(2) of Duplicates Found")
                                if not os.path.exists(lvl2_multiple_duplicates_folder):
                                    os.makedirs(lvl2_multiple_duplicates_folder)
                                destination_path = os.path.join(lvl2_multiple_duplicates_folder, file)
                                counterSecondLvl += 1
                            else:
                                if key not in dup_lvl_three:
                                    dup_lvl_three[key] = file_path
                                    lvl3_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "A-03 Third Copy(3) Duplicates Found")
                                    if not os.path.exists(lvl3_multiple_duplicates_folder):
                                        os.makedirs(lvl3_multiple_duplicates_folder)
                                    destination_path = os.path.join(lvl3_multiple_duplicates_folder, file)
                                    counterThirdLvl += 1
                                else:
                                    if key not in dup_lvl_four:
                                        dup_lvl_four[key] = file_path
                                        lvl4_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "A-04 Fourth Copy(4) of Duplicates Found")
                                        if not os.path.exists(lvl4_multiple_duplicates_folder):
                                            os.makedirs(lvl4_multiple_duplicates_folder)
                                        destination_path = os.path.join(lvl4_multiple_duplicates_folder, file)
                                        counterFourthLvl += 1
                                    else:
                                        lvl4_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "A-05 Fifith Copy(5) Renamed File (Duplicates)")
                                        if not os.path.exists(lvl4_multiple_duplicates_folder):
                                            os.makedirs(lvl4_multiple_duplicates_folder)
                                        duplicate_file_names.append(file)
                                        destination_path = os.path.join(lvl4_multiple_duplicates_folder, file)
                                        counterFifthLvl += 1
                                        if os.path.exists(destination_path):
                                            anothercounter += 1
                                            new_file_path = str(anothercounter) + " " + file
                                            destination_path = os.path.join(lvl4_multiple_duplicates_folder, new_file_path)
                                                                
                        shutil.move(file_path, destination_path)
                        feedback_message = f"Moved duplicate file: {file}\n"
                        self.feedback_text_fd.see("end")
                        self.update_feedback(feedback_message)
                        feedback_message = ""
                    else:
                        duplicate_files[key] = file_path

        if not found_music:
            self.open_info_message("Info! Folder empty!!", "Source folder is empty or there are no music files.")
            return

        if not duplicates_found:
            feedback_message += f"\nNo duplicates found based on {duplicate_option}.\n"
            duplicate_not_foundmsg = "There are no duplicates found based on '" + duplicate_option + "'."
            self.open_info_message("Info! No duplicate found!!", duplicate_not_foundmsg)

        if counterFifthLvl > 0:
            duplicate_file_names_str = ", ".join(duplicate_file_names)
            feedback_message += f"\n--------------ALERT! - More than four copies found!--------------\nAll copies are Preserved! Last other copies are renamed in the 'A*05 Fifith Copy(5) Renamed File (Duplicates)' folder.\n\nRenamed Files: {duplicate_file_names_str}\n"
            feedback_message += f"\nMore than Four Copy(4) of Duplicates Found. All copies are Preserved! Last other copies are renamed in the 'A*05 Fifith Copy(5) Renamed File (Duplicates)' folder. Renamed files:  {counterFifthLvl}\n"

        if counterFirstLvl > 0:
            feedback_message += f"\nDuplicates found! Files moved: {counterFirstLvl}\n"
            if counterSecondLvl > 0:
                feedback_message += f"Second Copy(2) of Duplicates Found. Files moved:  {counterSecondLvl}\n"
            if counterThirdLvl > 0:
                feedback_message += f"Third Copy(3) of Duplicates Found. Files moved:  {counterThirdLvl}\n"
            if counterFourthLvl > 0:
                feedback_message += f"Fourth Copy(4) of Duplicates Found. Files moved:  {counterFourthLvl}\n"
            if counterFifthLvl > 0:
                feedback_message += f"More than four copy of Duplicates Found. Files renamed:  {counterFifthLvl}\n"

        sum = counterFirstLvl + counterSecondLvl + counterThirdLvl + counterFourthLvl
        feedback_message += f"\nTotal duplicate files moved:  {sum}"
        last_success_message = "Total duplicate files moved: " + str(sum) 

        if sum > 0:
            if counterFifthLvl > 0:
                feedback_message += f"  +  {counterFifthLvl} (renamed)."
                last_success_message += "  +  " + str(counterFifthLvl) + " (renamed).\n\nFor more detail, look feedback message box."
                self.open_success_message("Success! Process completed!!", last_success_message)
            else:
                self.open_success_message("Success! Process Completed!!", last_success_message)
        
        # self.feedback_text_fd.delete(1.0, "end")
        self.feedback_text_fd.insert("end", feedback_message)
        self.feedback_text_fd.see("end")

        # reload the main treeview for the path/file changes
        self.mm_ff_fd_used = True
        self.select_folder()
        self.mm_ff_fd_used = False
        self.refresh_after_ff_fd_mm()


    def get_tag(self, file_path):
        try:
            tag = TinyTag.get(file_path)
            return tag
        except Exception as e:
            print(f"Error reading tags: {e}")
            return None

    def update_feedback(self, message):
        # self.feedback_text_fd.delete(1.0, "end")
        self.feedback_text_fd.insert("end", message)
        self.feedback_text_fd.see("end")
        self.frame_filter_duplicate.update_idletasks()  # update GUI immediately

    # End of filter duplicates
    # ==========================================================================================================

    # Start of Filter files / music

    def frame_for_file_filter_by_extension(self):
        self.flag_filter_files_frame_visible = True

        self.filter_files_frame_ff = customtkinter.CTkFrame(self.paned_window)
        self.paned_window.add(self.filter_files_frame_ff)

        row = 0

        self.folder_selection_frame_ff = customtkinter.CTkFrame(self.filter_files_frame_ff)
        self.folder_selection_frame_ff.grid(row=row, sticky='we', padx=10, pady=(10, 5))

        customtkinter.CTkLabel(self.folder_selection_frame_ff, text="Source         :").grid(row=row, column=0, sticky='w', padx=(10, 5), pady=(10, 5))
        # self.source_folder_frame = customtkinter.CTkFrame(self.folder_selection_frame_ff)
        # self.source_folder_frame.grid(row=row, column=1, sticky='we', padx=(5, 5), pady=(10, 5))
        self.source_folder_entry_ff = customtkinter.CTkEntry(self.folder_selection_frame_ff)
        self.source_folder_entry_ff.grid(row=row, column=1, sticky='we', padx=(0, 5), pady=(10, 5))
        customtkinter.CTkButton(self.folder_selection_frame_ff, text="Select Folder", command=self.select_filter_files_source_folder).grid(row=row, column=2, sticky='e', padx=(5, 10), pady=(10, 5))
        row += 1

        customtkinter.CTkLabel(self.folder_selection_frame_ff, text="Destination:").grid(row=row, column=0, sticky='w', padx=(10, 5), pady=(10, 10))
        # self.destination_folder_frame = customtkinter.CTkFrame(self.folder_selection_frame_ff)
        # self.destination_folder_frame.grid(row=row, sticky='we', padx=(5, 5), pady=(10, 10))
        self.destination_folder_entry_ff = customtkinter.CTkEntry(self.folder_selection_frame_ff)
        self.destination_folder_entry_ff.grid(row=row, column=1, sticky='we', padx=(0, 5), pady=(10, 10))
        customtkinter.CTkButton(self.folder_selection_frame_ff, text="Select Folder", command=self.select_filter_files_dest_folder).grid(row=row, column=2, sticky='e', padx=(5, 10), pady=(10, 10))
        row += 1

        self.folder_selection_frame_ff.grid_rowconfigure((0, 1), weight=1)
        self.folder_selection_frame_ff.grid_columnconfigure(1, weight=100)
        self.folder_selection_frame_ff.grid_columnconfigure((0, 2), weight=1)

        custom_extensions_frame_ff = customtkinter.CTkFrame(self.filter_files_frame_ff)
        custom_extensions_frame_ff.grid(row=row, sticky='we', padx=10, pady=(10, 5))

        customtkinter.CTkLabel(custom_extensions_frame_ff, text="Add extensions to filter:").grid(row=row, column=0, sticky='we', padx=(5, 5), pady=(10, 10))
        self.custom_extensions_entry_ff = customtkinter.CTkEntry(custom_extensions_frame_ff, width=25, placeholder_text="Add here (e.g., mp3, txt)")
        self.custom_extensions_entry_ff.grid(row=row, column=1, sticky='we', padx=(0, 5), pady=(10, 10))
        self.custom_extensions_entry_ff.configure(width=145)
        customtkinter.CTkButton(custom_extensions_frame_ff, text="Add", command=self.add_custom_extension).grid(row=row, column=2, sticky='we', padx=(0, 5), pady=(10, 10))
        customtkinter.CTkButton(custom_extensions_frame_ff, text="Delete", command=self.delete_custom_extensions).grid(row=row, column=3, sticky='we', padx=(0, 10), pady=(10, 10))
        row += 1

        custom_extensions_frame_ff.grid_rowconfigure(2, weight=1)
        custom_extensions_frame_ff.grid_columnconfigure(1, weight=3)
        custom_extensions_frame_ff.grid_columnconfigure((0, 2, 3), weight=1)

        self.selected_extensions_label_ff = customtkinter.CTkLabel(self.filter_files_frame_ff, text="", wraplength=420, font=("Arial", 9))
        self.selected_extensions_label_ff.grid(row=row, sticky='ns', padx=10, pady=(10, 5))
        row += 1


        customtkinter.CTkButton(self.filter_files_frame_ff, text="Filter Files", command=self.filter_files_by_extenstion).grid(row=row, sticky='ns', padx=10, pady=(10, 5))
        row += 1

        self.feedback_text_ff = customtkinter.CTkTextbox(self.filter_files_frame_ff, wrap="word", corner_radius=7)
        self.feedback_text_ff.grid(row=row, sticky='we', padx=10, pady=(10, 2))
        self.feedback_text_ff.configure(height=200, scrollbar_button_color="grey")
        row += 1
 
        self.clear_feedback_button_ff = customtkinter.CTkButton(self.filter_files_frame_ff, text="Clear Message", command=self.clear_feedback)
        self.clear_feedback_button_ff.grid(row=row, sticky='e', padx=10, pady=(0, 5))
        row += 1
        

        self.description_label_ff = customtkinter.CTkLabel(self.filter_files_frame_ff, wraplength=480, justify="center", text="By default, there is no extension selected.\nAdd single extension at a time, like, flac or png or mp4 etc. Extensions are case sensitive.", font=("Arial", 12))
        self.description_label_ff.grid(row=row, sticky='we', padx=10, pady=(10, 5))
        row += 1
        self.description_label_ff = customtkinter.CTkLabel(self.filter_files_frame_ff, wraplength=550, justify="center", text="For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Arial", 11))
        self.description_label_ff.grid(row=row, sticky='we', padx=10, pady=(10, 5))
        row += 1

        first_feedback_message_ff = "This program filter the files of your selected file type (extension).\n\nFile filtering (this program):\n   - Quickly filters and separates specific file types (e.g., MP3, M4A, flac, aif, txt, bmp, docs, mp4, etc.) from your collection.\n   - Choose your own file type to filter. You can add custom file types (extensions) to the filter.\n   - Helps you keep your collection organized by separating different music file types.\n\n'Filter Files' button filters the selected extension files from other files present in source folder.\n\nFor more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n"

        self.feedback_text_ff.insert("end", first_feedback_message_ff)
        self.filter_files_frame_ff.update()
        
        # Configure the grid column and row weights for resizing
        self.filter_files_frame_ff.grid_columnconfigure(0, weight=1)  # Make the column 1 expand ,3 horizontally
        for row_index in range(10):
            self.filter_files_frame_ff.grid_rowconfigure(row_index, weight=1) # Make the rows expand vertically


    def select_filter_files_source_folder(self):
        folder = self.ask_directory_path_dialog()
        self.source_folder_ff = folder
        self.source_folder_entry_ff.delete(0, "end")
        self.source_folder_entry_ff.insert(0, folder)
        # self.filter_files_frame_ff.focus_force()


    def select_filter_files_dest_folder(self):
        folder = self.ask_directory_path_dialog()
        self.destination_folder_ff = folder
        self.destination_folder_entry_ff.delete(0, "end")
        self.destination_folder_entry_ff.insert(0, folder)
        # self.filter_files_frame_ff.focus_force()


    def folder_path_pass_filter_files(self, folder_path):
        self.source_folder_ff = folder_path
        if self.flag_filter_files_frame_visible:
            self.source_folder_entry_ff.delete(0, "end")
            self.destination_folder_entry_ff.delete(0, "end")
            self.source_folder_entry_ff.insert(0, self.source_folder_ff)
            self.update_path_label_filter_files()


    def update_path_label_filter_files(self):
        if self.source_folder_ff and self.destination_folder_ff:
            # print(self.destination_folder_ff)
            self.source_folder_entry_ff.delete(0, "end")
            self.source_folder_entry_ff.insert(0, self.source_folder_ff)
            self.destination_folder_entry_ff.delete(0, "end")
            self.destination_folder_entry_ff.insert(0, self.destination_folder_ff)
        elif self.source_folder_ff:
            self.source_folder_entry_ff.delete(0, "end")
            self.source_folder_entry_ff.insert(0, self.source_folder_ff)
        elif self.destination_folder_ff:
            self.destination_folder_entry_ff.delete(0, "end")
            self.destination_folder_entry_ff.insert(0, self.destination_folder_ff)


    def ask_directory_path_dialog(self):
        top = customtkinter.CTkToplevel(self.filter_files_frame_ff)
        top.withdraw()
        folder = filedialog.askdirectory(parent=top)
        top.destroy()
        return folder
    
    def add_custom_extension(self):
        extension = self.custom_extensions_entry_ff.get().strip()
        if extension and extension not in self.custom_extensions:
            extension = "." + extension if not extension.startswith(".") else extension
            self.custom_extensions.append(extension)
            self.custom_extensions_entry_ff.delete(0, "end")
            self.feedback_text_ff.insert("end", "\nAdded extension: \"" + extension + "\"\n") 
            self.feedback_text_ff.see("end")

            self.update_selected_extensions_label()

    def update_selected_extensions_label(self):
        selected_extensions = ", ".join(self.custom_extensions)
        self.selected_extensions_label_ff.configure(text=f"Selected Extensions: {selected_extensions}", font=("Arial", 12))

    def delete_custom_extensions(self):
        self.custom_extensions = []  
        self.update_selected_extensions_label() 
        self.feedback_text_ff.delete(1.0, "end")
        self.feedback_text_ff.insert("end", "All extensions have been deleted.\nYou can add new ones, if you'd like to filter more files.")


    def filter_files_by_extenstion(self):
        source_folder = self.source_folder_ff
        destination_folder = self.destination_folder_ff

        counter = 0
        file_already_exist = 0

        if not source_folder or not destination_folder:
            self.open_error_message("Error! Folders not selected!!", "Please select both source and destination folders.")
            return

        file_extensions = tuple(self.custom_extensions)

        if not os.path.exists(destination_folder):
            os.makedirs(destination_folder)

        feedback_message = ""
        found_music = False
        moved_file_one = False
        file_exists_counter = False
        singleFile = True

        feedback_inserted = False
        feedback_message_start = f"\n\n----------------------------------------------------NEW START----------------------------------------------------\n\n"

        for root, dirs, files in os.walk(source_folder):
            for file in files:
                if file.endswith(file_extensions):
                    singleFile = False
                    found_music = True
                    moved_file_one = True
                    source_path = os.path.join(root, file)
                    destination_path = os.path.join(destination_folder, file)

                    if not feedback_inserted:
                        self.feedback_text_ff.insert("end", feedback_message_start)
                        feedback_inserted = True

                    if os.path.exists(destination_path):
                        file_already_exist += 1
                        feedback_message = f"Skipped file (already exists): {file}\n"
                    else:
                        shutil.move(source_path, destination_path)
                        feedback_message = f"Moved file: {file}\n"
                        counter += 1

                    self.feedback_text_ff.insert("end", feedback_message)
                    self.feedback_text_ff.see("end")
                    # self.filter_files_frame_ff.update()
                    feedback_message = ""

                elif file:
                    found_music = True
                    if moved_file_one:
                        file_exists_counter = True
                    elif not moved_file_one:
                        file_exists_counter = False


        if not self.custom_extensions:
            self.open_error_message("Error! File extenstion not added!", "You haven't added the file extension.\n\nYou can add any file type extension to filter like, mp3, flac, m4a, mp4, doc, txt, bmp, png, jpg, and may more.")
            return

        if not found_music and file_extensions:
            self.open_info_message("Info! Folder empty!!", "Source folder is empty.\n\nThere is no files in source folder.")
            return
        elif not file_exists_counter:
            if singleFile:
                self.open_alert_message("Alert! Selected .ext file not found!!", "There is no files with the selected extenstion.\n\nYou can try different file extension.")
                return

        feedback_message += "\nSelected files separated successfully.\n"
        feedback_message += f"Total files moved: '{counter}'.\n"
        feedback_message += f"No. of Skipped file (already exists): '{file_already_exist}'.\n"
        if file_already_exist > 0:
            feedback_message += f"\nIt filters file by the file name. So, if file already exists then I recommend to verify file metadata before deleting it."
        
        already_exist_message = "All files already exist in destination.\n\nNo. of Skipped file (already exists): " + str(file_already_exist)
        if file_already_exist > 0 and counter == 0:
            self.open_alert_message("Alert! All File exists!!", already_exist_message)
        
        if file_already_exist == 0 and counter > 0:
            onlysuccessmessage = "Selected files separated successfully.\n\nTotal files moved: " + str(counter) + "\nNo duplicates found."
            self.open_success_message("Success! Process Completed!!", onlysuccessmessage)

        if file_already_exist > 0 and counter > 0:
            successmessage = "Selected files separated successfully.\n\nTotal files moved: " + str(counter) + "\nNo. of Skipped file (already exists): " + str(file_already_exist)
            self.open_success_message("Success! Process completed!!", successmessage)

        # self.feedback_text_ff.delete(1.0, "end")
        self.feedback_text_ff.insert("end", feedback_message)  # Display message
        self.feedback_text_ff.see("end")

        # reload the main treeview for the path/file changes
        self.mm_ff_fd_used = True
        self.select_folder()
        self.mm_ff_fd_used = False
        self.refresh_after_ff_fd_mm()


    def clear_feedback(self):
        self.feedback_text_ff.delete(1.0, "end")


    # End of filter files/music
    # ====================================================================

    def show_notification(self, notification_message):
        notification = customtkinter.CTkToplevel(self.root)
        notification.title("Notification")
        notification.geometry("600x50+400+250")  # Both size and position
        notification.attributes('-topmost', True)  # Show on top of other windows
        # set icon image
        icon_path_notification = "icons\infobit.ico"
        if os.path.exists(icon_path_notification):
            # notification.iconbitmap(icon_path_notification)
            notification.after(110, lambda: notification.iconbitmap(icon_path_notification))

        notification_message_font = ("Arial", 14)

        notification_label = customtkinter.CTkLabel(notification, text=notification_message, font=notification_message_font)
        notification_label.grid(row=0, column=0, padx=10, pady=10)

        # Configure the column to expand and fill available space
        notification.grid_rowconfigure(0, weight=1)
        notification.grid_columnconfigure(0, weight=1)

        def close_notification():
            notification.destroy()

        notification.after(2000, close_notification)  # Close the notification after some milliseconds


if __name__ == "__main__":
    root = customtkinter.CTk()
    app = MusicMetadataEditor(root)
    root.mainloop()
