import os
import shutil
import re
import tkinter as tk
from tinytag import TinyTag
from tkinter import ttk, filedialog, messagebox
from ttkthemes import ThemedTk
from filterMusic import FilterMusic
from filterDuplicates import DuplicateMusicFilter


class MusicCollectionManagerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Music Manager")
        self.root.iconbitmap("images/icons/musicManager.ico")
        

        self.mb_music_folder = ""
        self.renamed_music_folder = ""

        self.create_widgets()


    def create_widgets(self):
      
        tk.Label(self.root, text="Source Music Folder:").pack(pady=10)
        self.mb_music_folder_frame = ttk.Frame(self.root)
        self.mb_music_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.mb_music_folder_entry = ttk.Entry(self.mb_music_folder_frame)
        self.mb_music_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.mb_music_folder_button = ttk.Button(self.mb_music_folder_frame, text="Select Folder", command=self.select_mb_music_folder)
        self.mb_music_folder_button.pack(side="right")

        tk.Label(self.root, text="Destination Folder:").pack()
        self.renamed_music_folder_frame = ttk.Frame(self.root)
        self.renamed_music_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.renamed_music_folder_entry = ttk.Entry(self.renamed_music_folder_frame)
        self.renamed_music_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.renamed_music_folder_button = ttk.Button(self.renamed_music_folder_frame, text="Select Folder", command=self.select_renamed_music_folder)
        self.renamed_music_folder_button.pack(side="right")

        self.path_label = tk.Label(self.root, text="")
        self.path_label.pack(pady=(5, 10))

        # for labels
        labels_frame = ttk.Frame(self.root)
        labels_frame.pack(fill="x", padx=10, pady=(0, 5))

        tk.Label(labels_frame, text="Select File Renaming Format:").pack(side="left", anchor="w",  padx=(5, 5))
        tk.Label(labels_frame, text="Select File Name Separator:").pack(side="left", anchor="e",  padx=(21, 15))
        tk.Label(labels_frame, text="Select Folder Naming Format:").pack(side="left", anchor="e",  padx=(7, 15))
        tk.Label(labels_frame, text="Add Track Number:").pack(side="left", anchor="e",  padx=(7, 5))

        # for dropdown button and track number
        combobox_frame = ttk.Frame(self.root)
        combobox_frame.pack(fill="x", padx=10, pady=(0, 12))

        self.rename_format_combobox = ttk.Combobox(combobox_frame, values=["Title", "Title - Artist", "Artist - Title", "Title - Album", "Title - Album Artist"], width=18, state="readonly")
        self.rename_format_combobox.pack(side="left", padx=(16, 5))
        self.rename_format_combobox.set("Title - Artist")

        self.separator_combobox = ttk.Combobox(combobox_frame, values=["Hyphen: Name - Name", "Bracket: Name (Name)"], width=20, state="readonly")
        self.separator_combobox.pack(side="left", padx=(43, 13))
        self.separator_combobox.set("Hyphen: Name - Name")

        self.folder_naming_combobox = ttk.Combobox(combobox_frame, values=["Album", "Album Artist", "Artist"], state="readonly") #, width=9
        self.folder_naming_combobox.pack(side="left", padx=(18, 10))
        self.folder_naming_combobox.set("Artist")

        self.track_number_option = tk.StringVar()
        yes_radio = ttk.Radiobutton(combobox_frame, text="Yes", variable=self.track_number_option, value="Yes")
        yes_radio.pack(side="left", padx=(22, 5))
        no_radio = ttk.Radiobutton(combobox_frame, text="No", variable=self.track_number_option, value="No")
        no_radio.pack(side="left", padx=(5, 10))
        self.track_number_option.set("No")

        self.process_button = ttk.Button(self.root, text="Click to rename and manage!", command=self.process_music_collection)
        self.process_button.pack(pady=(10, 15))

        self.message_text = tk.Text(self.root, wrap="word", height=7)
        self.message_text.pack(fill="both", padx=10, pady=(0, 10))

        self.clear_messages_button = ttk.Button(self.root, text="Clear Messages", command=self.clear_messages)
        self.clear_messages_button.pack(padx=10, anchor="ne")

        sameline_frame = ttk.Frame(self.root)
        sameline_frame.pack(fill="x", padx=10, pady=(3, 12))

        self.separate_music_button = ttk.Button(sameline_frame, text="Filter Music", command=self.show_separate_music_dialog)
        self.separate_music_button.pack(side="left", padx=(15, 15))

        filter_duplicates_button = ttk.Button(sameline_frame, text="Filter Duplicates", command=self.run_filter_duplicates)
        filter_duplicates_button.pack(side="left", padx=5)

        description_label_sec = tk.Label(self.root, wraplength=550, justify="center", text="Filter Music - Separates the file by extensions like, mp3, flac, txt, doc, and more.\nFilter Duplicates - Filters the duplicate file by comparing different metadata.\n\nThis program renames the music file with the format you selected. If the required information (metadata) is missing, it makes no changes.\n For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager", font=("Helvetica", 9))
        description_label_sec.pack(pady=2)

        description_label = tk.Label(self.root, wraplength=500, justify="center", text="*Click the 'Filter Music' button to filter the files.*\n", font=("Helvetica", 7))
        description_label.pack(pady=2)


    def select_mb_music_folder(self):
        self.mb_music_folder = filedialog.askdirectory()
        self.mb_music_folder_entry.delete(0, "end")
        self.mb_music_folder_entry.insert(0, self.mb_music_folder)
        self.update_path_label()


    def select_renamed_music_folder(self):
        self.renamed_music_folder = filedialog.askdirectory()
        self.renamed_music_folder_entry.delete(0, "end")
        self.renamed_music_folder_entry.insert(0, self.renamed_music_folder)
        self.update_path_label()


    def update_path_label(self):
        source_text = f"Source: {self.mb_music_folder}"
        destination_text = f"Destination: {self.renamed_music_folder}"
        self.path_label.config(text=source_text + "\n" + destination_text)


    def process_music_collection(self):
        if not self.mb_music_folder or not self.renamed_music_folder:
            messagebox.showerror("Error", "Please select both source and destination folders.")
            return

        special_characters = r'[._\[\]!@#$%^&*+=|;:"<>,\'?/\s\-]+$'
        special_characters_rename = r'[\\/:*?<>"|]' 
        combined_pattern = f"{special_characters}|{special_characters_rename}"

        music_files = []
        empty_dirs = []
        counter = 0
        alert_already_exist = 0

        for root, dirs, files in os.walk(self.mb_music_folder):
            if not dirs and not files:
                empty_dirs.append(root)
            for file in files:
                if file.endswith(('.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', '.m4a')):
                    music_files.append(os.path.join(root, file))


        if not music_files and empty_dirs:
            print('\nEmpty directories found!')
            messagebox.showinfo("Info", "Source folder is empty. There are no music files to process.")
            return
        
        message = ""

        selected_format = self.rename_format_combobox.get()
        selected_folder_naming = self.folder_naming_combobox.get()
        selected_separator = self.separator_combobox.get()
        track_number_selection = self.track_number_option.get()
        print("First tryyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy:  ")
        print(track_number_selection)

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

                print(f"\nAlert: File '{new_file_name}' already exists in '{dest_folder}' and won't be moved.")

                message += f"Alert: File '{new_file_name}' already exists in '{dest_folder}' and won't be moved.\n"

            else:
                if not os.path.exists(dest_folder):
                    os.makedirs(dest_folder)
                shutil.move(file_path, new_file_path)

                counter += 1

                print(f"\nMoved '{file}' to '{dest_folder}'." if tag.title else f"Moved '{file}' to '{dest_folder}'. (Title is unavailable)")
                
                message += f"Moved '{file}' to '{dest_folder}'.\n" if tag.title else f"Moved '{file}' to '{dest_folder}'. (Title is unavailable)\n"

                self.message_text.insert("end", message)
                self.message_text.see("end")
                self.root.update()    

        message += f"\nTotal files managed: '{counter}'."
        message += f"\nFile already exitsts in destination: '{alert_already_exist}'."
        message += "\n\nIf source folder is not empty, please check the 'Type' of the file!\nThis program supports '.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', '.m4a' file types."

        self.message_text.delete(1.0, "end")
        self.message_text.insert("end", message)
        self.message_text.see("end")

    def run_filter_duplicates(self):
        another_dialog = DuplicateMusicFilter()
        
    def clear_messages(self):
        self.message_text.delete(1.0, "end")

    def show_separate_music_dialog(self):
        separate_dialog = FilterMusic()

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    root = ThemedTk(theme="breeze")
    root.geometry("750x660")
    app = MusicCollectionManagerGUI(root)
    app.run()
