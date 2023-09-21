import os
import shutil
import customtkinter
from customtkinter import filedialog
from customMessageBox import CustomMessageBox

class FilterMusic:
    def __init__(self):
        self.custom_extensions = []

        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")

        self.dialog = customtkinter.CTk()
        self.dialog.title("Filter Files")
        self.dialog.geometry("650x600")
        self.dialog.iconbitmap("icons/separate.ico")

        self.source_folder = customtkinter.StringVar()
        self.destination_folder = customtkinter.StringVar()

        self.create_widgets()


    def create_widgets(self):
        customtkinter.CTkLabel(self.dialog, text="Source Folder:").pack(pady=10)
        self.source_folder_frame = customtkinter.CTkFrame(self.dialog) 
        self.source_folder_frame.pack(fill="x", padx=10, pady=(0, 5))
        self.source_folder_entry = customtkinter.CTkEntry(self.source_folder_frame, textvariable=self.source_folder, state="disabled")
        self.source_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        customtkinter.CTkButton(self.source_folder_frame, text="Select Folder", command=self.select_source_folder).pack(side="right")

        customtkinter.CTkLabel(self.dialog, text="Destination Folder:").pack()
        self.destination_folder_frame = customtkinter.CTkFrame(self.dialog)
        self.destination_folder_frame.pack(fill="x", padx=10, pady=(0, 25))
        self.destination_folder_entry = customtkinter.CTkEntry(self.destination_folder_frame, textvariable=self.destination_folder, state="disabled") 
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


        customtkinter.CTkButton(self.dialog, text="Click to Filter Files", command=self.separate_music).pack(pady=(15, 20)) 

        self.feedback_text = customtkinter.CTkTextbox(self.dialog, wrap="word", corner_radius=7)
        self.feedback_text.pack(fill="both", padx=10, pady=5)
        self.feedback_text.configure(height=135, scrollbar_button_color="grey")

        self.clear_feedback_button = customtkinter.CTkButton(self.dialog, text="Clear Message", command=self.clear_feedback)
        self.clear_feedback_button.pack(anchor="ne", padx=(5, 10),pady=(5,10)) 
        
        self.description_label = customtkinter.CTkLabel(self.dialog, wraplength=550, justify="center", text="'Filter Files' button filters the selected extension files from other files present in source folder.", font=("Arial", 11))
        self.description_label.pack(pady=5)

        self.description_label = customtkinter.CTkLabel(self.dialog, wraplength=480, justify="center", text="By default, there is no extension selected.\nAdd extensions without period (.), and add single extension at a time, like, flac or png or mp4 etc.", font=("Arial", 12))
        self.description_label.pack(pady=(0, 5))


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
        # self.dialog.focus_force()


    def get_directory_dialog(self):
        folder = filedialog.askdirectory()
        return folder
    
    def add_custom_extension(self):
        extension = self.custom_extensions_entry.get().strip()
        if extension and extension not in self.custom_extensions:
            extension = "." + extension if not extension.startswith(".") else extension
            self.custom_extensions.append(extension)
            self.custom_extensions_entry.delete(0, "end")
            self.feedback_text.insert("end", "Added extension: \"" + extension + "\"\n") 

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
            self.show_error_message("Error", "Please select both source and destination folders.")
            return

        file_extensions = tuple(self.custom_extensions)

        if not os.path.exists(destination_folder):
            os.makedirs(destination_folder)

        feedback_message = ""
        found_music = False

        for root, dirs, files in os.walk(source_folder):
            for file in files:
                if file.endswith(file_extensions):
                    found_music = True
                    source_path = os.path.join(root, file)
                    destination_path = os.path.join(destination_folder, file)

                    if os.path.exists(destination_path):
                        file_already_exist += 1
                        feedback_message += f"Skipped file (already exists): {file}\n"
                    else:
                        shutil.move(source_path, destination_path)
                        feedback_message += f"Moved file: {file}\n"
                        counter += 1

                    self.feedback_text.insert("end", feedback_message)
                    self.feedback_text.see("end")
                    self.dialog.update()

        if not found_music:
            # print('\nNo such file found!')
            self.show_info_message("Info", "Source folder is empty,  Or,  there are no music files with the selected extenstions.")
            return

        feedback_message += "\nSelected files separated successfully.\n"
        feedback_message += f"Total files moved: '{counter}'.\n"
        feedback_message += f"No. of Skipped file (already exists): '{file_already_exist}'.\n"
        if file_already_exist > 0:
            feedback_message += f"\nIt filters file by the file name. So, if file already exists then I recommend to verify file metadata before deleting it."


        self.feedback_text.delete(1.0, "end")  # Clear message
        self.feedback_text.insert("end", feedback_message)  # Display message
        self.feedback_text.see("end")

    def show_info_message(self, title, message):
        top = customtkinter.CTkToplevel(self.dialog)
        top.withdraw()
        CustomMessageBox(top, title, message, "info")

    def show_error_message(self, title, message):
        top = customtkinter.CTkToplevel(self.dialog)
        top.withdraw()
        CustomMessageBox(top, title, message, "error")

    def clear_feedback(self):
        self.feedback_text.delete(1.0, "end")

    def run(self):
        self.dialog.mainloop()


if __name__ == "__main__":
    app = FilterMusic()
    app.run()