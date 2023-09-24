import os
import customtkinter
import winsound
import threading
from PIL import Image, ImageTk

class CustomMessageBox(customtkinter.CTkToplevel):
    def __init__(self, title, message, icon_type):
        super().__init__()
        customtkinter.set_appearance_mode("system")
        customtkinter.set_default_color_theme("dark-blue")

        self.wm_title(title)
        geometry_string = "400x200"
        self.geometry(geometry_string)

        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (self.winfo_width() // 2)
        y = (self.winfo_screenheight() // 2) - (self.winfo_height() // 2)
        self.geometry("+%d+%d" % (x, y))

        self.resizable(False, False)


        self.play_sound(icon_type)

        icon_image, color_text = self.load_icon(icon_type)

        image_type = icon_image + ".ico"

        image = customtkinter.CTkImage(Image.open(image_type), size=(70, 70))

        self.after(250, lambda: self.iconbitmap(icon_image + "bit.ico"))

        same_row = customtkinter.CTkFrame(self)
        same_row.pack(fill="x", padx=10, pady=(15, 10))

        try:
            label = customtkinter.CTkLabel(same_row, image=image, text="")
            label.pack(side="left", padx=(15, 5), pady=(15, 15))
        except Exception as e:
            print("Error: " + str(e))

        self.message_label = customtkinter.CTkLabel(same_row, text=message, wraplength=250, font=("Arial", 13), justify="left", text_color=color_text)
        self.message_label.pack(side="left", padx=5, pady=(15, 15), expand=True)

        ok_button = customtkinter.CTkButton(self, text="OK", command=self.close)
        ok_button.pack(pady=(20, 10))

        self.grab_set()
        self.focus_set()
        

    def play_sound(self, sound_type):
        sound_file = {
            "error": "SystemIcon",
            "info": "SystemAsterisk",
            "alert": "SystemExclamation",
            "success": "SystemAsterisk",
        }.get(sound_type, "SystemAsterisk")

        sound_thread = threading.Thread(target=lambda: winsound.PlaySound(sound_file, winsound.SND_ALIAS))
        sound_thread.start()

    def load_icon(self, icon_type):
        icon_file = {
            "error": ("icons/error", "#FF5733"),
            "alert": ("icons/alert", "#FFD700"),
            "info": ("icons/info", "#3366FF"),
            "success": ("icons/success", "#00FF00"),
        }.get(icon_type, ("icons/info", "#CCCCCC")) 

        half_path_img = icon_file[0]
        color_of_text = icon_file[1]
        return half_path_img, color_of_text

    def close(self):
        self.destroy()

if __name__ == "__main__":
    app = customtkinter.CTk()
    app.withdraw()
