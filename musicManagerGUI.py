import os
import sys
# print(sys.path)
sys.path.append(os.path.join(os.path.dirname(__file__), 'venv\Lib\site-packages'))
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tinytag import TinyTag
import re
from ttkthemes import ThemedTk
from tkinter import Entry, Button

class FilterMusic:
    def __init__(self, parent):
        self.parent = parent
        self.custom_extensions = []
        self.dialog = tk.Toplevel(parent)

        self.dialog.title("Filter Music")
        self.dialog.geometry("550x550")

        self.dialog.transient(parent)



        self.source_folder = tk.StringVar()
        self.destination_folder = tk.StringVar()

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
        self.destination_folder_frame.pack(fill="x", padx=10, pady=(0, 25))
        self.destination_folder_entry = ttk.Entry(self.destination_folder_frame, textvariable=self.destination_folder) 
        self.destination_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(self.destination_folder_frame, text="Select Folder", command=self.select_destination_folder).pack(side="right")

        # Create a label, entry, and button for custom extensions
        custom_extensions_frame = ttk.Frame(self.dialog)
        custom_extensions_frame.pack(fill="x", padx=10, pady=(0, 5))

        tk.Label(custom_extensions_frame, text="Add extensions to filter:").pack(side="left")
        self.custom_extensions_entry = Entry(custom_extensions_frame, width=25)  # Set width to 5 characters
        self.custom_extensions_entry.pack(side="left", padx=5)
        ttk.Button(custom_extensions_frame, text="Add", command=self.add_custom_extension).pack(side="left", padx=5)

        # Add a "Delete" button
        ttk.Button(custom_extensions_frame, text="Delete", command=self.delete_custom_extensions).pack(side="left", padx=5)


        # Add a placeholder text
        self.custom_extensions_entry.insert(0, "Add from here (e.g., mp3)")

        # Bind a function to remove the placeholder when the entry is clicked
        self.custom_extensions_entry.bind("<FocusIn>", self.remove_placeholder)

        # Create a label to display selected extensions
        self.selected_extensions_label = tk.Label(self.dialog, text="", wraplength=420, font=("Helvetica", 9))
        self.selected_extensions_label.pack(padx=10, pady=(10, 5))


        ttk.Button(self.dialog, text="Click to Filter Music", command=self.separate_music).pack(pady=(15, 20)) 

        self.feedback_text = tk.Text(self.dialog, wrap="word", height=8)
        self.feedback_text.pack(fill="both", padx=10, pady=5)

        clear_feedback_frame = tk.Frame(self.dialog)
        self.clear_feedback_button = ttk.Button(clear_feedback_frame, text="Clear Message", command=self.clear_feedback)
        self.clear_feedback_button.pack(padx=10, pady=(0, 30))  
        clear_feedback_frame.pack(anchor="ne") 
        
        description_label = tk.Label(self.dialog, wraplength=400, justify="center", text="'Filter Music' button filters the selected extension files from other files present in source folder.", font=("Helvetica", 8))
        description_label.pack(pady=8)


    def select_source_folder(self):
        folder = filedialog.askdirectory()
        self.source_folder.set(folder)


    def select_destination_folder(self):
        folder = filedialog.askdirectory()
        self.destination_folder.set(folder)

    def remove_placeholder(self, event):
        # Remove the placeholder text when the entry is clicked
        if self.custom_extensions_entry.get() == "Add from here (e.g., mp3)":
            self.custom_extensions_entry.delete(0, "end")
            self.custom_extensions_entry.config(fg="black")  # Change text color to black
    
    def add_custom_extension(self):
        extension = self.custom_extensions_entry.get().strip()
        if extension and extension not in self.custom_extensions:
            # Append a period to the extension
            extension = "." + extension if not extension.startswith(".") else extension
            self.custom_extensions.append(extension)
            self.custom_extensions_entry.delete(0, "end")
            # messagebox.showinfo("Info", f"Added extension: {extension}")
            # self.feedback_text.delete(1.0, "end")  # Clear existing messages
            self.feedback_text.insert("end", "Added extension: \"" + extension + "\"\n") 


            # Update the selected extensions label
            self.update_selected_extensions_label()

    def update_selected_extensions_label(self):
        selected_extensions = ", ".join(self.custom_extensions)
        self.selected_extensions_label.config(text=f"Selected Extensions: {selected_extensions}")

    def delete_custom_extensions(self):
        self.custom_extensions = []  # Clear the list of custom extensions
        self.update_selected_extensions_label()  # Update the label to show that extensions have been cleared
        self.feedback_text.delete(1.0, "end")  # Clear existing messages
        self.feedback_text.insert("end", "All extensions have been deleted.\n")  # Insert the message


    def separate_music(self):
        source_folder = self.source_folder.get()
        destination_folder = self.destination_folder.get()

        if not source_folder or not destination_folder:
            messagebox.showerror("Error", "Please select both source and destination folders.")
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

                    if os.path.exists(source_path):
                        shutil.move(source_path, destination_path)
                        feedback_message += f"Moved file: {file}\n"
                    else:
                        feedback_message += f"Error: File not found: {file}\n"

        if not found_music:
            print('\nNo such file found!')
            messagebox.showinfo("Info", "Source folder is empty,  Or,  there are no music files with the selected extenstions.")
            return

        feedback_message += "\nSelected files separated successfully."

        self.feedback_text.delete(1.0, "end")  # Clear message
        self.feedback_text.insert("end", feedback_message)  # Display message


    def clear_feedback(self):
        self.feedback_text.delete(1.0, "end")



class MusicCollectionManagerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Music Manager")
        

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
        self.path_label.pack(pady=10)

        self.process_button = ttk.Button(self.root, text="Click to rename and manage!", command=self.process_music_collection)
        self.process_button.pack(pady=(10, 15))

        self.message_text = tk.Text(self.root, wrap="word", height=8)
        self.message_text.pack(fill="both", padx=10, pady=(0, 10))

        self.clear_messages_button = ttk.Button(self.root, text="Clear Messages", command=self.clear_messages)
        self.clear_messages_button.pack(padx=10, anchor="ne")

        self.separate_music_button = ttk.Button(self.root, text="Filter Music", command=self.show_separate_music_dialog)
        self.separate_music_button.pack(padx=15, pady=20, anchor="nw")

        description_label_sec = tk.Label(self.root, wraplength=450, justify="center", text="It renames the music file with the format: 'Title - Artist.ext'. If the artist information is missing, it renames the file as 'Title.ext'. \nFor e.g., Artist: John Doe, Title: Beautiful, and Song File Name: beautiful_song.mp3. \nRenamed File: Beautiful Song - John Doe.mp3", font=("Helvetica", 9))
        description_label_sec.pack(pady=5)

        description_label = tk.Label(self.root, wraplength=400, justify="center", text="*Click the 'Filter Music' button to filter the .flac files form other (like mp3). \next -> extension*", font=("Helvetica", 8))
        description_label.pack(pady=5)
        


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

        special_characters = r'[._()\[\]!@#$%^&*+=|;:"<>,\'?/\\-]+$'
        # For file name title error
        special_characters_rename = r'[\\/:*?<>"|]' 

        music_files = []
        empty_dirs = []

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

        for file_path in music_files:
            file = os.path.basename(file_path)

            try:
                tag = TinyTag.get(file_path)
            except Exception as e:
                print(f"Error: {str(e)} - {file_path}")
                message += f"\n\nError: {str(e)} - {file_path}\n"
                continue

            artist = tag.artist

            if artist:
                artists = [artist.strip() for artist in re.split(r'[,/]|(?:(?:ft|Ft|Feat|FEAT)\.?)|\&', artist)]
            else:
                artists = []

            artist_name = artists[0] if artists else None

            if tag.title is not None and tag.title.strip() != "":

                if artist_name:
                    artist_name = re.sub(special_characters, '', artist_name)
                    new_file_name = f"{tag.title} - {artist_name}{os.path.splitext(file)[1]}"
                else:
                    new_file_name = f"{tag.title}{os.path.splitext(file)[1]}"

                # Remove special characters which alters renaming
                new_file_name = re.sub(special_characters_rename, '', new_file_name)

            else:
                if artist_name:
                    artist_name = "Unknown Title"
                else:
                    artist_name = "Unknown"
                new_file_name = file

            artist_folder = os.path.join(self.renamed_music_folder, artist_name or "Unknown Artist")
            
            new_file_path = os.path.join(artist_folder, new_file_name)

            if os.path.exists(new_file_path):
                print(f"\nAlert: File '{new_file_name}' already exists in '{artist_folder}' and won't be moved.")

                message += f"Alert: File '{new_file_name}' already exists in '{artist_folder}' and won't be moved.\n\n"

            else:
                if not os.path.exists(artist_folder):
                    os.makedirs(artist_folder)
                shutil.move(file_path, new_file_path)

                print(f"\nMoved '{file}' to '{artist_folder}'." if tag.title else f"Moved '{file}' to '{artist_folder}'. (Title is unavailable)")
                
                message += f"Moved '{file}' to '{artist_folder}'.\n" if tag.title else f"\nMoved '{file}' to '{artist_folder}'. (Title is unavailable)\n\n"

        message += "\n\nIf source folder is not empty, please check the 'Type' of the file!"



        self.message_text.delete(1.0, "end")
        self.message_text.insert("end", message)

    def clear_messages(self):
        self.message_text.delete(1.0, "end")

    def show_separate_music_dialog(self):
        separate_dialog = FilterMusic(self.root)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    root = ThemedTk(theme="breeze") 
    root.geometry("600x630") 
    app = MusicCollectionManagerGUI(root)
    app.run()
