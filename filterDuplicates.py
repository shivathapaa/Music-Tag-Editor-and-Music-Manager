import os
import shutil
import customtkinter
from tinytag import TinyTag
from customtkinter import filedialog
from customMessageBox import CustomMessageBox

class DuplicateMusicFilter:
    def __init__(self):
        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")

        self.dialog = customtkinter.CTk()
        self.dialog.title("Filter Duplicate Music")
        self.dialog.geometry("550x610")
        icon_path = "icons\separate.ico"
        if os.path.exists(icon_path):
            self.dialog.iconbitmap(icon_path)

        self.source_folder = customtkinter.StringVar()
        self.destination_folder = customtkinter.StringVar()
        self.duplicate_option = customtkinter.StringVar()

        self.create_widgets()

    def create_widgets(self):
        customtkinter.CTkLabel(self.dialog, text="Source Folder:").pack(pady=10)
        self.source_folder_frame = customtkinter.CTkFrame(self.dialog)
        self.source_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.source_folder_entry = customtkinter.CTkEntry(self.source_folder_frame, textvariable=self.source_folder)
        self.source_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        customtkinter.CTkButton(self.source_folder_frame, text="Select Folder", command=self.select_source_folder).pack(side="right")

        customtkinter.CTkLabel(self.dialog, text="Destination Folder:").pack()
        self.destination_folder_frame = customtkinter.CTkFrame(self.dialog)
        self.destination_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.destination_folder_entry = customtkinter.CTkEntry(self.destination_folder_frame, textvariable=self.destination_folder)
        self.destination_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        customtkinter.CTkButton(self.destination_folder_frame, text="Select Folder", command=self.select_destination_folder).pack(side="right")

        customtkinter.CTkLabel(self.dialog, text="Filter Duplicates By:").pack(pady=(10, 5))

        duplicate_options = ["Title", "Album Name", "Artist", "Album Artist", "Title and Album", "Title and Artist", "Title and Album Artist"]
        self.duplicate_option = customtkinter.CTkComboBox(self.dialog, values=duplicate_options, state="readonly", width=176)
        self.duplicate_option.pack(anchor="center", padx=10)
        self.duplicate_option.set("Title and Album")

        self.duplicate_option.configure(command=self.alert_message_option)

        customtkinter.CTkButton(self.dialog, text="Filter Duplicates", command=self.filter_duplicates).pack(pady=(25, 10))

        self.feedback_text = customtkinter.CTkTextbox(self.dialog, wrap="word", corner_radius=7)
        self.feedback_text.pack(fill="both", padx=10, pady=5)
        self.feedback_text.configure(height=210, scrollbar_button_color="grey")

        customtkinter.CTkButton(self.dialog, text="Clear Message", command=self.clear_feedback).pack(anchor="e", padx=10, pady=(5, 15))

        customtkinter.CTkLabel(self.dialog, wraplength=500, justify="center", text="For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Arial", 11)).pack(pady=(15, 5))

        first_feedback_message = ""
        first_feedback_message += f"Finding duplicates by comparing metadata takes numerious steps depending on the total number of files used at once. So, you can use small batch at once for very fast performance or use giant batch for moderately fast performance.\n\nFilter Duplicates (this program):\n   - Filters music files by selecting different comparison options. It mainly uses the metadata of the file rather than the filename. You get to choose from the following options:\n          - Title\n          - Artist\n          - Album\n          - Album Artist\n          - Title and Artist\n          - Title and Album\n          - Title and Album Artist\n   - This script can handle a wide range of music file types, ensuring compatibility with popular music formats like .mp3, .flac, .wav, .aif, .m4a, and many more.\n\n\nFor more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n\n"
        self.feedback_text.insert("end", first_feedback_message)
        self.dialog.update_idletasks() 

    def alert_message_option(self, event):
        single_duplicate_option = self.duplicate_option.get()
        alert_options = ["Title", "Album Name", "Artist", "Album Artist"]
        alert_feedback_message = ""
        if single_duplicate_option in alert_options:
            alert_feedback_message += f"\nYou've chosen single tag! Think twice before choosing single tag while filtering duplicates.\n\nI always recommend using multiple tag options like:\n'Title and Album', 'Title and Artist', and/or 'Title and Album Artist'.\n\nUsing two tag options will keep you on a safer side while making comparision.\n\nNote: When you use larger batch, the program may seem overloaded. But, don't close the program, you'll get results as purposed. Don't worry! the program works as intended, just choose options wisely.\n\nFor more info visit:https://github.com/shivathapaa/GUI-for-Music-Manager"
            self.update_feedback(alert_feedback_message)
            self.throw_alert_message("Alert! Choose options wisely!!", "Think twice before choosing single tag while filtering duplicates.\nI recommend using multiple tag options.\nYou can still use single tag if you want.")
        else:
            alert_feedback_message += f"\n\nGreat! you've chosen multiple tag option.\n\nI always recommend using multiple tag options like:\n'Title and Album', 'Title and Artist', and/or 'Title and Album Artist'.\n\nUsing two tag options will keep you on a safer side while making comparision.\n\nNote: When you use larger batch, the program may seem overloaded. But, don't close the program, you'll get results as purposed. Don't worry! the program works as intended, just choose options wisely.\n\nFor more info visit:https://github.com/shivathapaa/GUI-for-Music-Manager\n"
            self.update_feedback(alert_feedback_message)

    def select_source_folder(self):
        folder = self.get_directory_dialog()
        self.source_folder.set(folder)
        self.source_folder_entry.delete(0, "end")
        self.source_folder_entry.insert(0, folder)

    def select_destination_folder(self):
        folder = self.get_directory_dialog()
        self.destination_folder.set(folder)
        self.destination_folder_entry.delete(0, "end")
        self.destination_folder_entry.insert(0, folder)

    def get_directory_dialog(self):
        top = customtkinter.CTkToplevel(self.dialog)
        top.withdraw()
        folder = filedialog.askdirectory(parent=top)
        top.destroy()
        return folder

    def clear_feedback(self):
        self.feedback_text.delete(1.0, "end")

    def filter_duplicates(self):
        source_folder = self.source_folder.get()
        destination_folder = self.destination_folder.get()
        duplicate_option = self.duplicate_option.get()

        if not source_folder or not destination_folder:
            self.throw_error_message("Error! Path not selected!!", "Please select both source and destination folders.")
            return

        if not os.path.exists(destination_folder):
            os.makedirs(destination_folder)

        feedback_message = ""
        found_music = False
        duplicates_found = False
        duplicate_file_names = []

        feedback_inserted = False
        feedback_message_start = f"\n\n----------------------------------------------------NEW START----------------------------------------------------\n\n"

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
                if file.endswith(('.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', '.m4a')):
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
                            self.feedback_text.insert("end", feedback_message_start)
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
                        self.feedback_text.see("end")
                        self.update_feedback(feedback_message)
                        feedback_message = ""
                    else:
                        duplicate_files[key] = file_path

        if not found_music:
            self.throw_info_message("Info! Folder empty!!", "Source folder is empty or there are no music files.")
            return

        if not duplicates_found:
            feedback_message += f"\nNo duplicates found based on {duplicate_option}.\n"
            duplicate_not_foundmsg = "There are no duplicates found based on '" + duplicate_option + "'."
            self.throw_info_message("Info! No duplicate found!!", duplicate_not_foundmsg)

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
                self.throw_success_message("Success! Process completed!!", last_success_message)
            else:
                self.throw_success_message("Success! Process Completed!!", last_success_message)
        
        # self.feedback_text.delete(1.0, "end")
        self.feedback_text.insert("end", feedback_message)
        self.feedback_text.see("end")

    def get_tag(self, file_path):
        try:
            tag = TinyTag.get(file_path)
            return tag
        except Exception as e:
            print(f"Error reading tags: {e}")
            return None

    def throw_info_message(self, title, message):
        CustomMessageBox(title, message, "info")

    def throw_error_message(self, title, message):
        CustomMessageBox(title, message, "error")

    def throw_alert_message(self, title, message):
        CustomMessageBox(title, message, "alert")

    def throw_success_message(self, title, message):
        CustomMessageBox(title, message, "success")

    def update_feedback(self, message):
        # self.feedback_text.delete(1.0, "end")
        self.feedback_text.insert("end", message)
        self.feedback_text.see("end")
        self.dialog.update_idletasks()  # update GUI immediately

    def run(self):
        self.dialog.mainloop()

if __name__ == "__main__":
    duplicate_music = DuplicateMusicFilter()
    duplicate_music.run()
