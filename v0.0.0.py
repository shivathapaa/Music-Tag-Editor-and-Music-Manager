import os
import io
import tkinter as tk
from tkinter import ttk
from tkinter import filedialog
import mutagen
from mutagen.id3 import APIC
from mutagen.easyid3 import EasyID3
from PIL import Image, ImageTk


class MusicMetadataEditor:
    def __init__(self, root):
        self.root = root

        self.root.title("Music Metadata Editor")
        self.folder_path = None  # Store the selected folder path

        self.editable = False  # Add an editable flag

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
        folder_selection = ttk.Frame(self.root)
        folder_selection.grid(row=0, column=0, sticky='w')

        # Create the "Select Folder" button
        select_folder_button = ttk.Button(folder_selection, text="Select Folder", command=self.select_folder)
        select_folder_button.grid(row=0, column=0, padx=10, pady=10, sticky='w')

        # Create a read-only text box to display the selected folder path
        self.folder_path_display = ttk.Entry(folder_selection, state='readonly', width=60)
        self.folder_path_display.grid(row=0, column=1, padx=10, pady=10, sticky='w')

        # Create a PanedWindow to hold the Treeview
        paned_window = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        # paned_window.minsize(width=100)
        paned_window.grid(row=1, column=0, columnspan=2, sticky='nsew', padx=10, pady=(5, 25))

        # Create a Treeview widget to display music file information
        self.tree = ttk.Treeview(paned_window, columns=("", "", "", "", "", ""))
        paned_window.add(self.tree, weight=2)

        # Create a style for the Treeview
        style = ttk.Style()
        style.configure("Treeview", padding=(0, 0, 15, 15))

        # Apply the style to the Treeview
        self.tree.config(style="Treeview")

        # Add vertical scrollbar
        tree_y_scrollbar = ttk.Scrollbar(self.tree, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_y_scrollbar.set)
        tree_y_scrollbar.pack(side="right", fill="y")

        # Add horizontal scrollbar
        tree_x_scrollbar = ttk.Scrollbar(self.tree, orient="horizontal", command=self.tree.xview)
        self.tree.configure(xscrollcommand=tree_x_scrollbar.set)
        tree_x_scrollbar.pack(side="bottom", fill="x")


        # # Create a horizontal scrollbar for paned_window and link it to the Treeview
        # tree_scroll_x = ttk.Scrollbar(paned_window, orient=tk.HORIZONTAL, command=self.tree.xview)
        # tree_scroll_x.grid(row=1, column=0, sticky="ew")
        # self.tree['xscrollcommand'] = tree_scroll_x.set

        # # Create a vertical scrollbar for paned_window and link it to the Treeview
        # tree_scroll_y = ttk.Scrollbar(paned_window, orient=tk.VERTICAL, command=self.tree.yview)
        # tree_scroll_y.grid(row=1, column=1, sticky="ns")
        # tree_scroll_y.place(relx=1.0, rely=0.0, relheight=0.975, anchor="ne")
        # self.tree['yscrollcommand'] = tree_scroll_y.set

        # # for later reference for horizontal and vertical scrollbar
        # tree_scroll_y = ttk.Scrollbar(self.tree, orient=tk.VERTICAL, command=self.tree.yview)
        # self.tree['yscrollcommand'] = tree_scroll_y.set
        # tree_scroll_y.pack(fill="y", side="right")

        # tree_scroll_x = ttk.Scrollbar(self.tree, orient=tk.HORIZONTAL, command=self.tree.xview)
        # self.tree['xscrollcommand'] = tree_scroll_x.set
        # tree_scroll_x.pack(fill="both", side="bottom")
        

        # Column headings for the Treeview
        headings = ["File Name", "Title", "#", "Artist", "Album", "Album Artist", "Type"]
        column_widths = [180, 160, 30, 160, 160, 170, 60]
        column_anchors = ['w', 'w', 'center', 'w', 'w', 'w', 'center']  # Column anchors for alignment
        # total_width = sum(column_widths)
        for i, heading in enumerate(headings):
            self.tree.heading(f"#{i}", text=heading, command=lambda col=i: self.sort_treeview(col, False))
            self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=False)

            # if i == len(headings) - 1:
            #     self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=True)      
            # else:
            #     self.tree.column(f"#{i}", width=column_widths[i], anchor=column_anchors[i], stretch=False)
            

        # Create a frame for tag editing
        # tag_frame = ttk.Frame(self.root)
        # tag_frame.grid(row=1, column=2, sticky='nsew')

        # Create a frame for tag editing and add it to the PanedWindow  
        tag_frame = ttk.Frame(paned_window)
        paned_window.add(tag_frame)

        # Create label and entry widgets for editable and non-editable information
        editable_labels = ["Title", "Album", "Album Artist", "Artist", "Genre", "Composer", "Comment"]
        left_editable_labels = ["Track", "Disc"]
        right_editable_labels = ["Total Tracks", "Total Discs"]
        left_non_editable_labels = ["Bitrate", "Sample Rate"]
        right_non_editable_labels = ["Bit-Depth", "Filesize"]

        self.editable_entries = {}
        row = 0
        for label in editable_labels:
            label_widget = ttk.Label(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=2, pady=3)
            entry_widget = ttk.Entry(tag_frame)
            entry_widget.grid(row=row, column=1, columnspan=3, sticky='we', padx=2, pady=3)
            self.editable_entries[label] = entry_widget
            row += 1

        for index in range(min(len(left_editable_labels), len(right_editable_labels))):
            label = left_editable_labels[index]
            inner_label = right_editable_labels[index]

            label_widget = ttk.Label(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=2, pady=3)
            entry_widget = ttk.Entry(tag_frame)
            entry_widget.grid(row=row, column=1, sticky='we', padx=2, pady=3)
            self.editable_entries[label] = entry_widget

            inner_label_widget = ttk.Label(tag_frame, text=inner_label)
            inner_label_widget.grid(row=row, column=2, sticky='w', padx=2, pady=3)
            inner_entry_widget = ttk.Entry(tag_frame)
            inner_entry_widget.grid(row=row, column=3, sticky='we', padx=2, pady=3)
            self.editable_entries[inner_label] = inner_entry_widget
            row += 1

        # Create a section for "Year" and "Duration"
        year_label = ttk.Label(tag_frame, text="Year")
        year_label.grid(row=row, column=0, sticky='w', padx=2, pady=3)
        year_entry = ttk.Entry(tag_frame)
        year_entry.grid(row=row, column=1, sticky='we', padx=2, pady=3)
        duration_label = ttk.Label(tag_frame, text="Duration")
        duration_label.grid(row=row, column=2, sticky='w', padx=2, pady=3)
        duration_entry = ttk.Label(tag_frame, text="")
        duration_entry.grid(row=row, column=3, sticky='we', padx=2, pady=3)
        self.editable_entries["Year"] = year_entry
        self.editable_entries["Duration"] = duration_entry
        row += 1

        for index in range(min(len(left_non_editable_labels), len(right_non_editable_labels))):
            label = left_non_editable_labels[index]
            inner_label = right_non_editable_labels[index]

            label_widget = ttk.Label(tag_frame, text=label)
            label_widget.grid(row=row, column=0, sticky='w', padx=2, pady=3)
            entry_widget = ttk.Label(tag_frame, text="")
            entry_widget.grid(row=row, column=1, sticky='we', padx=2, pady=3)
            self.editable_entries[label] = entry_widget

            inner_label_widget = ttk.Label(tag_frame, text=inner_label)
            inner_label_widget.grid(row=row, column=2, sticky='w', padx=2, pady=3)
            inner_entry_widget = ttk.Label(tag_frame, text="")
            inner_entry_widget.grid(row=row, column=3, sticky='we', padx=2, pady=3)
            self.editable_entries[inner_label] = inner_entry_widget
            row += 1

        # buttons_and_image_frame = ttk.Frame(tag_frame)
        # buttons_and_image_frame.grid(row=row, column=0, columnspan=4, sticky='nsew')
        
        # Create the "Album Art" view and button
        self.album_art_label = ttk.Label(tag_frame)
        self.album_art_label.grid(row=row, column=1, columnspan=4, rowspan=4, sticky='nsew', pady=(15, 10))
        row += 4

        album_art_button = ttk.Button(tag_frame, text="Select Album Art", command=self.select_album_art)
        album_art_button.grid(row=row, column=1, columnspan=2, sticky='nsew', padx=(6, 0), pady=5)
        row += 1

        # Create Edit and Save buttons
        self.edit_button = ttk.Button(tag_frame, text="Edit Tags", command=self.enable_editing)
        self.edit_button.grid(row=row, column=0, columnspan=2, sticky='nsew', padx=2, pady=5)
        save_button = ttk.Button(tag_frame, text="Save", command=self.save_metadata)
        save_button.grid(row=row, column=2, columnspan=2, sticky='nsew', padx=2, pady=5)

        # Configure grid column and row weights for resizing
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        # Configure the grid column and row weights for resizing
        tag_frame.grid_rowconfigure(19, weight=1)  # Make the first row expand vertically
        tag_frame.grid_columnconfigure((1, 3), weight=1)  # Make the second column expand horizontally

        # Add weights to the PanedWindow's components for resizing
        paned_window.grid_rowconfigure(0, weight=1)
        paned_window.grid_columnconfigure(0, weight=1)

        self.tree.bind("<<TreeviewSelect>>", self.on_treeview_select)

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
            self.album_art_path_display.config(state='normal')
            self.album_art_path_display.delete(0, 'end')
            self.album_art_path_display.insert(0, album_art_path)
            self.album_art_path_display.config(state='readonly')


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
                        entry_widget.config(text=f"{audio.info.length / 60:.2f} sec")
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

                # Display the album art image if available
                # Check if album art is available in the ID3 tags
                if 'APIC:' in audio:
                    album_art = audio['APIC:'].data
                    if album_art:
                        image = Image.open(io.BytesIO(album_art))
                        width, height = 200, 200
                        image = image.resize((width, height), Image.BILINEAR)
                        photo = ImageTk.PhotoImage(image)
                                # Configure the label with the resized image
                        self.album_art_label.config(image=photo)
                        self.album_art_label.image = photo  # Keep a reference to prevent garbage collection
                    else:
                        # Clear the label if the album art is empty
                        self.album_art_label.config(image=None)
                        print("\n\n\n\n\nfirst else")
                else:
                    # Clear the label if no album art is found in the ID3 tags
                    self.album_art_label.config(image=None)
                    print("\n\n\n\n\n\nsecond first else")
            else:
                # Reset metadata editor entries and clear the album art label
                for entry_widget in self.editable_entries.values():
                    entry_widget.delete(0, 'end')
                self.album_art_label.config(image=None)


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
        self.editable = not self.editable  # Toggle the editable flag and set entry widgets accordingly
        # Enable the editable entry widgets for tag editing
        for entry_widget in self.editable_entries.values():
            entry_widget.config(state='normal')

        for inner_entry_widget in self.editable_entries.values():
            inner_entry_widget.config(state='normal')


        self.edit_button.config(text="Cancel" if self.editable else "Edit Tags")

    def save_metadata(self):
        if self.editable:
            self.enable_editing()

        # Get the album art path
        album_art_path = self.album_art_path_display.get()

        # Save the edited metadata
        selected_item = self.tree.selection()
        if selected_item:
            file_name = self.tree.item(selected_item, 'text')
            print(file_name)
            file_path = os.path.join(self.folder_path, file_name)
            print(file_path)
            try:
                audio = EasyID3(file_path)
                for key, entry_widget in self.editable_entries.items():
                    new_value = entry_widget.get()
                    if new_value:
                        audio[key] = new_value

                # Handle album art
                if album_art_path:
                    # Open the image file and add it to the ID3 tag
                    with open(album_art_path, 'rb') as album_art_file:
                        album_art_data = album_art_file.read()
                        audio.tags.add(APIC(3, 'image/jpeg', 3, 'Front cover', album_art_data))

                audio.save()
                # Disable the editable entry widgets
                for entry_widget in self.editable_entries.values():
                    entry_widget.delete(0, 'end')
                    entry_widget.config(state='readonly')
                self.album_art_path_display.delete(0, 'end')
                self.album_art_path_display.config(state='readonly')
            except Exception as e:
                # Handle the exception, e.g., show an error message to the user
                print(f"An error occurred: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = MusicMetadataEditor(root)
    root.mainloop()
