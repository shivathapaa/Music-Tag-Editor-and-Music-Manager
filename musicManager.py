import os
import shutil
import re
import customtkinter
from tinytag import TinyTag
from customtkinter import filedialog
from filterMusic import FilterMusic
from customMessageBox import CustomMessageBox
from filterDuplicates import DuplicateMusicFilter

# Library missing error handle for Build

# import os
# import shutil
# import re
# from customMessageBox import CustomMessageBox
# try:
#     import customtkinter
#     from tinytag import TinyTag
#     from customtkinter import filedialog
#     from filterMusic import FilterMusic
#     from filterDuplicates import DuplicateMusicFilter
# except ImportError as e:
#     CustomMessageBox("Music Manager Library import error!", "One or more required libraries are missing. Please ensure you didn't delete files.\nProgram will not run as expected unless you download file again, or restore the deleted files!", "error")


class MusicCollectionManagerGUI:
    def __init__(self, root):
        self.root = root

        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")

        self.mb_music_folder = ""
        self.renamed_music_folder = ""

        self.create_widgets()

    def create_widgets(self):
      
        customtkinter.CTkLabel(self.root, text="Source Music Folder:").pack(pady=10)
        self.mb_music_folder_frame = customtkinter.CTkFrame(self.root)
        self.mb_music_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.mb_music_folder_entry = customtkinter.CTkEntry(self.mb_music_folder_frame, textvariable=self.mb_music_folder)
        self.mb_music_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.mb_music_folder_button = customtkinter.CTkButton(self.mb_music_folder_frame, text="Select Folder", command=self.select_mb_music_folder).pack(side="right")

        customtkinter.CTkLabel(self.root, text="Destination Folder:").pack()
        self.renamed_music_folder_frame = customtkinter.CTkFrame(self.root)
        self.renamed_music_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.renamed_music_folder_entry = customtkinter.CTkEntry(self.renamed_music_folder_frame, textvariable=self.renamed_music_folder)
        self.renamed_music_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.renamed_music_folder_button = customtkinter.CTkButton(self.renamed_music_folder_frame, text="Select Folder", command=self.select_renamed_music_folder)
        self.renamed_music_folder_button.pack(side="right")

        self.path_label = customtkinter.CTkLabel(self.root, text="")
        self.path_label.pack(pady=(5, 10))

        multi_frame = customtkinter.CTkFrame(self.root, width=50)
        multi_frame.pack(anchor="center", padx=10)

        # for labels
        labels_frame = customtkinter.CTkFrame(multi_frame)
        labels_frame.pack(fill="x", padx=5, pady=(5, 5))

        customtkinter.CTkLabel(labels_frame, text="Select File Renaming Format:").pack(side="left", padx=(20, 5))
        customtkinter.CTkLabel(labels_frame, text="Select File Name Separator:").pack(side="left", padx=(40, 5))
        customtkinter.CTkLabel(labels_frame, text="Select Folder Naming Format:").pack(side="left", padx=(40, 5))
        customtkinter.CTkLabel(labels_frame, text="Add Track Number:").pack(side="left", padx=(47, 0))

        # for dropdown button and track number
        combobox_frame = customtkinter.CTkFrame(multi_frame)
        combobox_frame.pack(fill="both", padx=5, pady=(0, 5))

        self.rename_format_combobox = customtkinter.CTkComboBox(combobox_frame, values=["Title", "Title - Artist", "Artist - Title", "Title - Album", "Title - Album Artist"], width=165, state="readonly")
        self.rename_format_combobox.pack(side="left", padx=(19, 5))
        self.rename_format_combobox.set("Title - Artist")

        self.separator_combobox = customtkinter.CTkComboBox(combobox_frame, values=["Hyphen: Name - Name", "Bracket: Name (Name)"], width=190, state="readonly")
        self.separator_combobox.pack(side="left", padx=(25, 5))
        self.separator_combobox.set("Hyphen: Name - Name")

        self.folder_naming_combobox = customtkinter.CTkComboBox(combobox_frame, values=["Album", "Album Artist", "Artist"], state="readonly", width=145) 
        self.folder_naming_combobox.pack(side="left", padx=(34, 5))
        self.folder_naming_combobox.set("Artist")

        self.track_number_option = customtkinter.StringVar()
        yes_radio = customtkinter.CTkRadioButton(combobox_frame, text="Yes", variable=self.track_number_option, value="Yes", radiobutton_width=17, radiobutton_height=17)
        yes_radio.pack(side="left", padx=(45, 0))
        no_radio = customtkinter.CTkRadioButton(combobox_frame, text="No", variable=self.track_number_option, value="No", radiobutton_width=17, radiobutton_height=17)
        no_radio.pack(side="left", padx=(0, 7))
        self.track_number_option.set("No")

        self.process_button = customtkinter.CTkButton(self.root, text="Click to rename and manage!", command=self.process_music_collection)
        self.process_button.pack(pady=(18, 23))

        self.message_text = customtkinter.CTkTextbox(self.root, wrap="word", corner_radius=7)
        self.message_text.pack(fill="both", padx=10, pady=(0, 10))
        self.message_text.configure(height=135, scrollbar_button_color="grey")

        self.clear_messages_button = customtkinter.CTkButton(self.root, text="Clear Messages", command=self.clear_messages)
        self.clear_messages_button.pack(padx=10, anchor="ne")

        sameline_multi_frame = customtkinter.CTkFrame(self.root)
        sameline_multi_frame.pack(anchor="w", padx=5, pady=(1, 12))

        sameline_frame = customtkinter.CTkFrame(sameline_multi_frame)
        sameline_frame.pack(fill="none", padx=5, pady=5)
        separate_music_button = customtkinter.CTkButton(sameline_frame, text="Filter Files", command=self.show_separate_music_dialog)
        separate_music_button.pack(side="left", padx=(5, 10), pady=5)

        filter_duplicates_button = customtkinter.CTkButton(sameline_frame, text="Filter Duplicates", command=self.run_filter_duplicates)
        filter_duplicates_button.pack(side="left", padx=(10, 5), pady=5)

        description_label_sec = customtkinter.CTkLabel(self.root, wraplength=730, justify="center", text="Filter Files - Separates the file by extensions like, mp3, flac, txt, doc, and more.\nFilter Duplicates - Filters the duplicate file by comparing different metadata.\n", font=("Arial", 12))
        description_label_sec.pack(pady=5)

        customtkinter.CTkLabel(self.root, wraplength=500, justify="center", text="For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Arial", 11)).pack(pady=(5, 5))

        first_message = "This 'Music Manager' program manages the music file in the format you select. If the required information (metadata) is missing, it makes no changes.\nFor checking duplicates it uses the filename (renamed and named) which is generated using file metadata. For checking duplicates you can also use 'Filter Duplicates' app to separate duplicates.\n\nThis program: \n   - Organizes your music files by renaming them based on their tags.\n   - Handles various music file formats, including MP3, FLAC, WAV, and many more.\n   - Offers quite a variety of file name formats to choose from:\n           - Title\n           - Title - Artist (e.g. Blinding Lights  - The Weeknd)\n           - Title - Album (e.g. Blinding Lights  - After Hours)\n           - Artist - Title\n           - Title - Album Artist\n   - Has options to choose a file name separator for separating tags:\n           - Hyphen  --  'Name - Name' (e.g. Blinding Lights  - The Weeknd)\n           - Small brackets  --  'Name (Name)' (e.g. Blinding Lights (The Weeknd))\n   - Lets you to choose the destination folder names in different formats:\n           - Artist (e.g. The Weeknd)\n           - Album (e.g. After Hours)\n           - Album Artist\n   - You can choose to keep the Track Number when renaming the file."
        self.message_text.insert("end", first_message)
        self.root.update()  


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
        self.path_label.configure(text=source_text + "\n" + destination_text)


    def process_music_collection(self):
        if not self.mb_music_folder or not self.renamed_music_folder:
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

        for root, dirs, files in os.walk(self.mb_music_folder):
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
                self.root.update()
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
        self.root.update()    
        separate_dialog.run()

    def run_filter_duplicates(self):
        another_dialog = DuplicateMusicFilter()
        self.message_text.insert("end", "\n\nFilter Duplicates window opened!\n")
        self.message_text.see("end")
        self.root.update()    
        another_dialog.run()
        
    def clear_messages(self):
        self.message_text.delete(1.0, "end")

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    root = customtkinter.CTk()
    root.title("Music Manager")
    
    icon_path_root = "icons\musicManager.ico"
    if os.path.exists(icon_path_root):
        root.iconbitmap(icon_path_root)

    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight() - 70
    # titlebar_height = root.winfo_rooty() - root.winfo_y() - 20
    window_width = 830
    window_height = 670
    window_x = (screen_width - window_width) // 2
    window_y = (screen_height - window_height) // 2
    # window_y = (screen_height - window_height - titlebar_height) // 2
    root.geometry(f"{window_width}x{window_height}+{window_x}+{window_y}")

    app = MusicCollectionManagerGUI(root)
    app.run()
