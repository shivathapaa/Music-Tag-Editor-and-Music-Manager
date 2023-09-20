import os
import shutil
import tkinter as tk
from tinytag import TinyTag
from tkinter import ttk, filedialog, messagebox
from ttkthemes import ThemedTk

class DuplicateMusicFilter:
    def __init__(self):
        self.dialog = ThemedTk(theme="breeze")
        self.dialog.title("Filter Duplicate Music")
        self.dialog.geometry("550x600")
        self.dialog.iconbitmap("images/icons/separate.ico")

        self.source_folder = tk.StringVar()
        self.destination_folder = tk.StringVar()
        self.duplicate_option = tk.StringVar()

        self.create_widgets()

    def create_widgets(self):
        tk.Label(self.dialog, text="Source Folder:").pack(pady=10)
        self.source_folder_frame = ttk.Frame(self.dialog)
        self.source_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.source_folder_entry = ttk.Entry(self.source_folder_frame, textvariable=self.source_folder)
        self.source_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(self.source_folder_frame, text="Select Folder", command=self.select_source_folder).pack(side="right")

        tk.Label(self.dialog, text="Destination Folder:").pack()
        self.destination_folder_frame = ttk.Frame(self.dialog)
        self.destination_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.destination_folder_entry = ttk.Entry(self.destination_folder_frame, textvariable=self.destination_folder)
        self.destination_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(self.destination_folder_frame, text="Select Folder", command=self.select_destination_folder).pack(side="right")

        tk.Label(self.dialog, text="Filter Duplicates By:").pack(pady=(10, 5))
        duplicate_option_frame = ttk.Frame(self.dialog)
        duplicate_option_frame.pack(fill="x", padx=10, pady=(0, 10))
        duplicate_options = ["Title", "Album Name", "Artist", "Album Artist", "Title and Album", "Title and Artist", "Title and Album Artist"]
        self.duplicate_option = ttk.Combobox(duplicate_option_frame, values=duplicate_options, width=18, state="readonly")
        self.duplicate_option.pack(fill="x", padx=10)
        self.duplicate_option.set("Title and Album")

        ttk.Button(self.dialog, text="Filter Duplicates", command=self.filter_duplicates).pack(pady=(15, 20))

        self.feedback_text = tk.Text(self.dialog, wrap="word", height=8)
        self.feedback_text.pack(fill="both", padx=10, pady=5)

        clear_feedback_frame = tk.Frame(self.dialog)
        ttk.Button(clear_feedback_frame, text="Clear Message", command=self.clear_feedback).pack(padx=10, pady=(0, 30))
        clear_feedback_frame.pack(anchor="ne")

        description_label_sec = tk.Label(self.dialog, wraplength=550, justify="center", text="Think twice before choosing single tag while filtering duplicates. I recommend using multiple tag options like: 'Title and Album', 'Title and Artist', and/or 'Title and Album Artist'.\n Using two tag options will be on a safer side.\nDon't worry, the program works as intended, just choose options wisely.\n For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Helvetica", 9))
        description_label_sec.pack(pady=2)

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
        top = tk.Toplevel(self.dialog)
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
            self.show_error_message("Error", "Please select both source and destination folders.")
            return

        if not os.path.exists(destination_folder):
            os.makedirs(destination_folder)

        feedback_message = ""
        found_music = False
        duplicates_found = False
        duplicate_file_names = []

        counterFirstLvl = 0
        counterSecondLvl = 0
        counterThirdLvl = 0
        counterFourthLvl = 0
        counterFifthLvl = 0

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
                        duplicate_subfolder = os.path.join(destination_folder, "Duplicates", f"Duplicates by {duplicate_option}")
                        if not os.path.exists(duplicate_subfolder):
                            os.makedirs(duplicate_subfolder)
                        
                        if key not in dup_lvl_one:
                            dup_lvl_one[key] = file_path
                            destination_path = os.path.join(duplicate_subfolder, file)
                            counterFirstLvl += 1
                        else:
                            if key not in dup_lvl_two:
                                dup_lvl_two[key] = file_path
                                lvl2_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Second Copy(2) of Duplicates Found")
                                if not os.path.exists(lvl2_multiple_duplicates_folder):
                                    os.makedirs(lvl2_multiple_duplicates_folder)
                                destination_path = os.path.join(lvl2_multiple_duplicates_folder, file)
                                counterSecondLvl += 1
                            else:
                                if key not in dup_lvl_three:
                                    dup_lvl_three[key] = file_path
                                    lvl3_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Third Copy(3) Duplicates Found")
                                    if not os.path.exists(lvl3_multiple_duplicates_folder):
                                        os.makedirs(lvl3_multiple_duplicates_folder)
                                    destination_path = os.path.join(lvl3_multiple_duplicates_folder, file)
                                    counterThirdLvl += 1
                                else:
                                    if key not in dup_lvl_four:
                                        dup_lvl_four[key] = file_path
                                        lvl4_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Fourth Copy(4) of Duplicates Found")
                                        if not os.path.exists(lvl4_multiple_duplicates_folder):
                                            os.makedirs(lvl4_multiple_duplicates_folder)
                                        destination_path = os.path.join(lvl4_multiple_duplicates_folder, file)
                                        counterFourthLvl += 1
                                    else:
                                        lvl4_multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Fourth Copy(4) of Duplicates Found")
                                        if not os.path.exists(lvl4_multiple_duplicates_folder):
                                            os.makedirs(lvl4_multiple_duplicates_folder)
                                        destination_path = os.path.join(lvl4_multiple_duplicates_folder, file)
                                        counterFifthLvl += 1
                                        duplicate_file_names.append(file)
                                                                
                        shutil.move(file_path, destination_path)
                        feedback_message += f"Moved duplicate file: {file}\n"
                        self.update_feedback(feedback_message)
                    else:
                        duplicate_files[key] = file_path

        if not found_music:
            self.show_info_message("Info", "Source folder is empty or there are no music files.")
            return

        if not duplicates_found:
            feedback_message += f"\nNo duplicates found based on {duplicate_option}.\n"

        if counterFifthLvl > 0:
            duplicate_file_names_str = ", ".join(duplicate_file_names)
            feedback_message += f"\nALERT! - More than four copies found! All four copies are Preserved! Last other copies are replaced in the 'Fourth Copy(4) of Duplicates Found' folder.\nReplaced Files: {duplicate_file_names_str}\n"
            feedback_message += f"\nMore than Four Copy(4) of Duplicates Found. Replaced files: {counterFifthLvl}\n"

        if counterFirstLvl > 0:
            feedback_message += f"\nDuplicates found! Files moved: {counterFirstLvl}\n"
            if counterSecondLvl > 0:
                feedback_message += f"Second Copy(2) of Duplicates Found. Files moved: {counterSecondLvl}\n"
            if counterThirdLvl > 0:
                feedback_message += f"Third Copy(3) of Duplicates Found. Files moved: {counterThirdLvl}\n"
            if counterFourthLvl > 0:
                feedback_message += f"Fourth Copy(4) of Duplicates Found. Files moved: {counterFourthLvl}\n"

        sum = counterFirstLvl + counterSecondLvl + counterThirdLvl + counterFourthLvl
        feedback_message += f"\nTotal duplicate files moved:  {sum}"
        if counterFifthLvl > 0:
            feedback_message += f"  +  {counterFifthLvl} (replaced)."
        
        self.feedback_text.delete(1.0, "end")
        self.feedback_text.insert("end", feedback_message)
        self.feedback_text.see("end")

    def get_tag(self, file_path):
        try:
            tag = TinyTag.get(file_path)
            return tag
        except Exception as e:
            print(f"Error reading tags: {e}")
            return None

    def show_info_message(self, title, message):
        messagebox.showinfo(title, message)

    def show_error_message(self, title, message):
        messagebox.showerror(title, message)

    def update_feedback(self, message):
        self.feedback_text.delete(1.0, "end")
        self.feedback_text.insert("end", message)
        self.feedback_text.see("end")
        self.dialog.update_idletasks()  # update GUI immediately

    def run(self):
        self.dialog.mainloop()

if __name__ == "__main__":
    duplicate_music = DuplicateMusicFilter()
    duplicate_music.run()
