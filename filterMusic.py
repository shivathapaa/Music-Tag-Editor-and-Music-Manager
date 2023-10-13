import os
import shutil
import customtkinter
from customtkinter import filedialog
from customMessageBox import CustomMessageBox

class FilterMusic:
    def __init__(self):

        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")

        self.dialog = customtkinter.CTk()
        self.dialog.title("Filter Files")
        self.dialog.geometry("650x600")
        icon_path = "icons\separate.ico"
        if os.path.exists(icon_path):
            self.dialog.iconbitmap(icon_path)

        self.source_folder = customtkinter.StringVar()
        self.destination_folder = customtkinter.StringVar()

        self.custom_extensions = []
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
        self.destination_folder_frame.pack(fill="x", padx=10, pady=(0, 25))
        self.destination_folder_entry = customtkinter.CTkEntry(self.destination_folder_frame, textvariable=self.destination_folder) 
        self.destination_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        customtkinter.CTkButton(self.destination_folder_frame, text="Select Folder", command=self.select_destination_folder).pack(side="right")

        custom_extensions_frame = customtkinter.CTkFrame(self.dialog)
        custom_extensions_frame.pack(fill="x", padx=10, pady=(0, 5))

        customtkinter.CTkLabel(custom_extensions_frame, text="Add extensions to filter:").pack(side="left", padx=5)
        self.custom_extensions_entry = customtkinter.CTkEntry(custom_extensions_frame, width=25, placeholder_text="Add here (e.g., mp3, txt)")
        self.custom_extensions_entry.pack(side="left", fill="x", expand=True, padx=(5, 5))
        customtkinter.CTkButton(custom_extensions_frame, text="Add", command=self.add_custom_extension).pack(side="left", padx=5)

        customtkinter.CTkButton(custom_extensions_frame, text="Delete", command=self.delete_custom_extensions).pack(side="left", padx=5)

        self.selected_extensions_label = customtkinter.CTkLabel(self.dialog, text="", wraplength=420, font=("Arial", 9))
        self.selected_extensions_label.pack(padx=10, pady=(10, 5))


        customtkinter.CTkButton(self.dialog, text="Filter Files", command=self.separate_music).pack(pady=(15, 20)) 

        self.feedback_text = customtkinter.CTkTextbox(self.dialog, wrap="word", corner_radius=7)
        self.feedback_text.pack(fill="both", padx=10, pady=5)
        self.feedback_text.configure(height=135, scrollbar_button_color="grey")

        self.clear_feedback_button = customtkinter.CTkButton(self.dialog, text="Clear Message", command=self.clear_feedback)
        self.clear_feedback_button.pack(anchor="ne", padx=(5, 10),pady=(5,10)) 
        

        self.description_label = customtkinter.CTkLabel(self.dialog, wraplength=480, justify="center", text="By default, there is no extension selected.\nAdd single extension at a time, like, flac or png or mp4 etc. Extensions are case sensitive.", font=("Arial", 12))
        self.description_label.pack(pady=(5, 0))
        self.description_label = customtkinter.CTkLabel(self.dialog, wraplength=550, justify="center", text="For more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n", font=("Arial", 11))
        self.description_label.pack(pady=5)

        first_message_feedback = "This program filter the files of your selected file type (extension).\n\nFile filtering (this program):\n   - Quickly filters and separates specific file types (e.g., MP3, M4A, flac, aif, txt, bmp, docs, mp4, etc.) from your collection.\n   - Choose your own file type to filter. You can add custom file types (extensions) to the filter.\n   - Helps you keep your collection organized by separating different music file types.\n\n'Filter Files' button filters the selected extension files from other files present in source folder.\n\nFor more info visit:\nhttps://github.com/shivathapaa/GUI-for-Music-Manager\n"

        self.feedback_text.insert("end", first_message_feedback)
        self.dialog.update()


    def select_source_folder(self):
        folder = self.get_directory_dialog()
        self.source_folder.set(folder)
        self.source_folder_entry.delete(0, "end")
        self.source_folder_entry.insert(0, folder)
        # self.dialog.focus_force()


    def select_destination_folder(self):
        folder = self.get_directory_dialog()
        self.destination_folder.set(folder)
        self.destination_folder_entry.delete(0, "end")
        self.destination_folder_entry.insert(0, folder)
        self.dialog.focus_force()


    def get_directory_dialog(self):
        top = customtkinter.CTkToplevel(self.dialog)
        top.withdraw()
        folder = filedialog.askdirectory(parent=top)
        top.destroy()
        return folder
    
    def add_custom_extension(self):
        extension = self.custom_extensions_entry.get().strip()
        if extension and extension not in self.custom_extensions:
            extension = "." + extension if not extension.startswith(".") else extension
            self.custom_extensions.append(extension)
            self.custom_extensions_entry.delete(0, "end")
            self.feedback_text.insert("end", "\nAdded extension: \"" + extension + "\"\n") 
            self.feedback_text.see("end")

            self.update_selected_extensions_label()

    def update_selected_extensions_label(self):
        selected_extensions = ", ".join(self.custom_extensions)
        self.selected_extensions_label.configure(text=f"Selected Extensions: {selected_extensions}", font=("Arial", 12))

    def delete_custom_extensions(self):
        self.custom_extensions = []  
        self.update_selected_extensions_label() 
        self.feedback_text.delete(1.0, "end")
        self.feedback_text.insert("end", "All extensions have been deleted.\n")


    def separate_music(self):
        source_folder = self.source_folder.get()
        destination_folder = self.destination_folder.get()

        counter = 0
        file_already_exist = 0

        if not source_folder or not destination_folder:
            self.show_error_message("Error! Folders not selected!!", "Please select both source and destination folders.")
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
                        self.feedback_text.insert("end", feedback_message_start)
                        feedback_inserted = True

                    if os.path.exists(destination_path):
                        file_already_exist += 1
                        feedback_message = f"Skipped file (already exists): {file}\n"
                    else:
                        shutil.move(source_path, destination_path)
                        feedback_message = f"Moved file: {file}\n"
                        counter += 1

                    self.feedback_text.insert("end", feedback_message)
                    self.feedback_text.see("end")
                    # self.dialog.update()
                    feedback_message = ""

                elif file:
                    found_music = True
                    if moved_file_one:
                        file_exists_counter = True
                    elif not moved_file_one:
                        file_exists_counter = False


        if not self.custom_extensions:
            self.show_error_message("Error! File extenstion not added!", "You haven't added the file extension.\n\nYou can add any file type extension to filter like, mp3, flac, m4a, mp4, doc, txt, bmp, png, jpg, and may more.")
            return

        if not found_music and file_extensions:
            self.show_info_message("Info! Folder empty!!", "Source folder is empty.\n\nThere is no files in source folder.")
            return
        elif not file_exists_counter:
            if singleFile:
                self.show_alert_message("Alert! Selected .ext file not found!!", "There is no files with the selected extenstion.\n\nYou can try different file extension.")
                return

        feedback_message += "\nSelected files separated successfully.\n"
        feedback_message += f"Total files moved: '{counter}'.\n"
        feedback_message += f"No. of Skipped file (already exists): '{file_already_exist}'.\n"
        if file_already_exist > 0:
            feedback_message += f"\nIt filters file by the file name. So, if file already exists then I recommend to verify file metadata before deleting it."
        
        already_exist_message = "All files already exist in destination.\n\nNo. of Skipped file (already exists): " + str(file_already_exist)
        if file_already_exist > 0 and counter == 0:
            self.show_alert_message("Alert! All File exists!!", already_exist_message)
        
        if file_already_exist == 0 and counter > 0:
            onlysuccessmessage = "Selected files separated successfully.\n\nTotal files moved: " + str(counter) + "\nNo duplicates found."
            self.show_success_message("Success! Process Completed!!", onlysuccessmessage)

        if file_already_exist > 0 and counter > 0:
            successmessage = "Selected files separated successfully.\n\nTotal files moved: " + str(counter) + "\nNo. of Skipped file (already exists): " + str(file_already_exist)
            self.show_success_message("Success! Process completed!!", successmessage)

        # self.feedback_text.delete(1.0, "end")
        self.feedback_text.insert("end", feedback_message)  # Display message
        self.feedback_text.see("end")

    def show_info_message(self, title, message):
        CustomMessageBox(title, message, "info")

    def show_error_message(self, title, message):
        CustomMessageBox(title, message, "error")

    def show_alert_message(self, title, message):
        CustomMessageBox(title, message, "alert")

    def show_success_message(self, title, message):
        CustomMessageBox(title, message, "success")

    def clear_feedback(self):
        self.feedback_text.delete(1.0, "end")

    def run(self):
        self.dialog.mainloop()

if __name__ == "__main__":
    app = FilterMusic()
    app.run()