import os
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from ttkthemes import ThemedTk

class DeduplicateMusic:
    def __init__(self):
        self.dialog = ThemedTk(theme="breeze")
        self.dialog.title("Deduplicate Music")
        self.dialog.geometry("550x600")

        self.source_folder = tk.StringVar()
        self.destination_folder = tk.StringVar()
        self.duplicate_option = tk.StringVar()
        self.duplicate_option.set("Title")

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
        ttk.Combobox(duplicate_option_frame, textvariable=self.duplicate_option, values=duplicate_options).pack(fill="x", padx=10)

        ttk.Button(self.dialog, text="Filter Duplicates", command=self.filter_duplicates).pack(pady=(15, 20))

        self.feedback_text = tk.Text(self.dialog, wrap="word", height=8)
        self.feedback_text.pack(fill="both", padx=10, pady=5)

        clear_feedback_frame = tk.Frame(self.dialog)
        ttk.Button(clear_feedback_frame, text="Clear Message", command=self.clear_feedback).pack(padx=10, pady=(0, 30))
        clear_feedback_frame.pack(anchor="ne")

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

        counterZeroLvl = 0
        counterFirstLvl = 0
        counterSecondLvl = 0
        counterThirdLvl = 0
        counterFourthLvl = 0

        # dictionary to store file paths
        duplicate_files = {}

        for root, dirs, files in os.walk(source_folder):
            for file in files:
                if file.endswith(('.flac', '.wav', '.mp3', '.WAV', '.Flac', '.MP3', '.FLAC', '.aif', '.m4a')):
                    found_music = True
                    file_path = os.path.join(root, file)

                    if duplicate_option == "Title":
                        tag = self.get_tag(file_path)
                        key = tag.title if tag else file
                    elif duplicate_option == "Album Name":
                        tag = self.get_tag(file_path)
                        key = tag.album if tag else file
                    elif duplicate_option == "Artist":
                        tag = self.get_tag(file_path)
                        key = tag.artist if tag else "Unknown"
                    elif duplicate_option == "Album Artist":
                        tag = self.get_tag(file_path)
                        key = tag.albumartist if tag else "Unknown"
                    elif duplicate_option == "Title and Album":
                        tag = self.get_tag(file_path)
                        key = f"{tag.title} - {tag.album}" if tag else file
                    elif duplicate_option == "Title and Artist":
                        tag = self.get_tag(file_path)
                        key = f"{tag.title} - {tag.artist}" if tag else file
                    elif duplicate_option == "Title and Album Artist":
                        tag = self.get_tag(file_path)
                        key = f"{tag.title} - {tag.albumartist}" if tag else file
                    else:
                        key = file

                    if key in duplicate_files:
                        duplicates_found = True
                        duplicate_subfolder = os.path.join(destination_folder, "Duplicates", f"Duplicates by {duplicate_option}")
                        if not os.path.exists(duplicate_subfolder):
                            os.makedirs(duplicate_subfolder)
                        destination_path = os.path.join(duplicate_subfolder, file)
                        counterZeroLvl += 1

                        if os.path.exists(destination_path):
                            # If the duplicate already exists in the destination, move it to "Multiple Duplicates Found L1" subfolder
                            multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Lvl 1 Multiple Duplicates Found")
                            if not os.path.exists(multiple_duplicates_folder):
                                os.makedirs(multiple_duplicates_folder)
                            destination_path = os.path.join(multiple_duplicates_folder, file)
                            counterFirstLvl += 1
                            counterZeroLvl -= 1

                        if os.path.exists(destination_path):
                            # If the duplicate already exists in the destination, move it to "Multiple Duplicates Found L2" subfolder
                            lvl2multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Lvl 2 Multiple Duplicates Found")
                            if not os.path.exists(lvl2multiple_duplicates_folder):
                                os.makedirs(lvl2multiple_duplicates_folder)
                            destination_path = os.path.join(lvl2multiple_duplicates_folder, file)
                            counterSecondLvl += 1
                            counterFirstLvl -= 1

                        if os.path.exists(destination_path):
                            # If the duplicate already exists in the destination, move it to "Multiple Duplicates Found L2" subfolder
                            lvl3multiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Lvl 3 Multiple Duplicates Found")
                            if not os.path.exists(lvl3multiple_duplicates_folder):
                                os.makedirs(lvl3multiple_duplicates_folder)
                            destination_path = os.path.join(lvl3multiple_duplicates_folder, file)
                            counterThirdLvl += 1
                            counterSecondLvl -= 1

                        if os.path.exists(destination_path):
                            # If the duplicate already exists in the destination, move it to "Multiple Duplicates Found L2" subfolder
                            lv4lmultiple_duplicates_folder = os.path.join(destination_folder, "Duplicates", "Lvl 4 Multiple Duplicates Found")
                            if not os.path.exists(lv4lmultiple_duplicates_folder):
                                os.makedirs(lv4lmultiple_duplicates_folder)
                            destination_path = os.path.join(lv4lmultiple_duplicates_folder, file)
                            counterFourthLvl += 1
                            counterThirdLvl -= 1

                        shutil.move(file_path, destination_path)
                        feedback_message += f"Moved duplicate file: {file}\n"
                        self.update_feedback(feedback_message)
                    else:
                        duplicate_files[key] = file_path

        if not found_music:
            self.show_info_message("Info", "Source folder is empty or there are no music files.")
            return

        if not duplicates_found:
            feedback_message += f"No duplicates found based on {duplicate_option}.\n"


        feedback_message += f"\n\nFor 1 duplicate. Files moved:'{counterZeroLvl}'\n"
        if counterFirstLvl > 0:
            feedback_message += f"Found 2 duplicates. Files moved:'{counterFirstLvl}'\n"
            if counterSecondLvl > 0:
                feedback_message += f"Found 3 duplicates. Files moved:'{counterSecondLvl}'\n"
            if counterThirdLvl > 0:
                feedback_message += f"Found 4 duplicates. Files moved:'{counterThirdLvl}'\n"
            if counterFourthLvl > 0:
                    feedback_message += f"Found 5 duplicates. Files moved:'{counterFourthLvl}'\n"

        sum = counterZeroLvl + counterFirstLvl + counterSecondLvl + counterThirdLvl + counterFourthLvl
        feedback_message += f"\nTotal duplicate files moved:'{sum}'\n"
        
        
        self.feedback_text.delete(1.0, "end")
        self.feedback_text.insert("end", feedback_message)
        self.feedback_text.see("end")

    def get_tag(self, file_path):
        try:
            from tinytag import TinyTag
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
    deduplicate_music = DeduplicateMusic()
    deduplicate_music.run()
