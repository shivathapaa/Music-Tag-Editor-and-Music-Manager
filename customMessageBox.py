import customtkinter as ctk
import winsound
import threading
import os
from PIL import Image, ImageTk

class CustomMessageBox:
    def __init__(self, root, title, message, icon_type):
        self.title = title
        self.message = message
        self.icon_type = icon_type

        self.custom_messagebox_window = ctk.CTkToplevel(root)
        self.custom_messagebox_window.title(title)
        geometry_string = "400x200"
        self.custom_messagebox_window.geometry(geometry_string)

        self.custom_messagebox_window.update_idletasks()
        x = (self.custom_messagebox_window.winfo_screenwidth() // 2) - (self.custom_messagebox_window.winfo_width() // 2)
        y = (self.custom_messagebox_window.winfo_screenheight() // 2) - (self.custom_messagebox_window.winfo_height() // 2)
        self.custom_messagebox_window.geometry("+%d+%d" % (x, y))
        self.custom_messagebox_window.resizable(False, False)

        self.play_sound(icon_type)
        icon_image, color_text = self.load_icon(icon_type)

        image_path_with_extension = icon_image + ".ico"
        icon_path_bitmap = icon_image + "bit.ico"
        if os.path.exists(icon_path_bitmap):
            self.custom_messagebox_window.after(250, lambda: self.custom_messagebox_window.iconbitmap(icon_path_bitmap))

        same_row = ctk.CTkFrame(self.custom_messagebox_window)
        same_row.pack(fill="x", padx=10, pady=(15, 10))

        try:
            if os.path.exists(image_path_with_extension):
                pil_image = Image.open(image_path_with_extension)
                my_image = ctk.CTkImage(light_image=pil_image, dark_image=pil_image, size=(70, 70))

                image_label = ctk.CTkLabel(same_row, image=my_image, text="")
                image_label.pack(side="left", padx=(15, 5), pady=(15, 15))
        except Exception as e:
            print("Error: " + str(e))

        self.message_label = ctk.CTkLabel(same_row, text=message, wraplength=250, font=("Arial", 13), justify="left", text_color=color_text)
        self.message_label.pack(side="left", padx=5, pady=(15, 15), expand=True)

        ok_button = ctk.CTkButton(self.custom_messagebox_window, text="OK", command=self.on_close)
        ok_button.pack(pady=(20, 10))

        self.custom_messagebox_window.grab_set()
        self.custom_messagebox_window.focus_set()


    def play_sound(self, sound_type):
        sound_file = {
            "error": "SystemIcon", "info": "SystemAsterisk", "alert": "SystemExclamation", "success": "SystemAsterisk",}.get(sound_type, "SystemAsterisk")

        sound_thread = threading.Thread(target=lambda: winsound.PlaySound(sound_file, winsound.SND_ALIAS))
        sound_thread.start()


    def load_icon(self, icon_type):
        icon_file = {
            "error": ("icons/error", "#FF5733"), "info": ("icons/info", "#3366FF"), "alert": ("icons/alert", "#FFD700"), "success": ("icons/success", "#00FF00"),}.get(icon_type, ("icons/info", "#CCCCCC"))

        half_path_img = icon_file[0]
        color_of_text = icon_file[1]

        return half_path_img, color_of_text
        
        
    def on_close(self):
        self.custom_messagebox_window.destroy()
