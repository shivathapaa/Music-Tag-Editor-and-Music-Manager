import os
import customtkinter
import winsound
import threading
from PIL import Image, ImageTk

class CustomMessageBox(customtkinter.CTkToplevel):

    def play_sound(self, sound_type):
        def play():
            if sound_type == "error":
                winsound.PlaySound("SystemHand", winsound.SND_ALIAS)
            elif sound_type == "info":
                winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS)
            elif sound_type == "alert":
                winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS)

        sound_thread = threading.Thread(target=play)
        sound_thread.start()

    def __init__(self, parent, title, message, icon_type):
        super().__init__(parent)

        file_path = os.path.dirname(os.path.realpath(__file__))

        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")
        self.title(title)
        self.geometry("400x190")

        self.iconbitmap(os.path.join(file_path, "icons/error.ico"))

        same_row = customtkinter.CTkFrame(self)
        same_row.pack(fill="x", padx=10, pady=(15, 10))

        if icon_type == "error":
            image = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/error.ico")), size=(70, 70))
            simage_big = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/error.ico")))
        elif icon_type == "alert":
            image = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/alert.ico")), size=(40, 40))
            simage_big = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/alert.ico")))
        elif icon_type == "info":
            image = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/info.ico")), size=(40, 40))
            simage_big = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/info.ico")))
        else:
            image = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/info.ico")), size=(40, 40))
            simage_big = customtkinter.CTkImage(Image.open(os.path.join(file_path, "icons/info.ico")))

        self.play_sound(icon_type)
        
        label = customtkinter.CTkLabel(same_row, image=image, text="")
        label.pack(side="left", padx=(25, 5), pady=(15, 15))
        
        self.message_label = customtkinter.CTkLabel(same_row, text=message, wraplength=260, font=("Arial", 13))
        self.message_label.pack(side="left", padx=5, pady=(15, 15), expand=True)
        
        ok_button = customtkinter.CTkButton(self, text="OK", command=self.destroy)
        ok_button.pack(pady=(20, 10))

if __name__ == "__main__":
    customfileMsg = customtkinter.CTk()
    customfileMsg.withdraw()