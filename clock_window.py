"""
Clock display window: black background, white text, 00:00:00 format.
Shows optional title, message, and image below the time. Updates from shared model
(timer is driven by the control panel so multiple clock windows stay in sync).
Supports wall-clock mode (show current time), fullscreen (F11), font size, and warning colours.
"""
import tkinter as tk
from datetime import datetime
from pathlib import Path
from typing import Optional

from PIL import Image, ImageTk

from model import AppModel

# Colours for countdown warning (only when not in wall-clock mode)
COLOUR_WHITE = "#ffffff"
COLOUR_AMBER = "#ed6c02"
COLOUR_RED = "#c62828"

# Max size for image under the clock (keep aspect ratio)
IMAGE_MAX_WIDTH = 500
IMAGE_MAX_HEIGHT = 280


def format_time(seconds: int) -> str:
    """Format seconds as HH:MM:SS."""
    s = max(0, seconds)
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    return f"{h:02d}:{m:02d}:{sec:02d}"


class ClockWindow:
    def __init__(
        self,
        model: AppModel,
        parent: Optional[tk.Tk] = None,
        *,
        window_title: Optional[str] = None,
    ) -> None:
        self.model = model
        if parent is not None:
            self.root = tk.Toplevel(parent)
        else:
            self.root = tk.Tk()
        self.root.title(window_title if window_title else "Aftelklok")
        self.root.configure(bg="black")
        self.root.option_add("*Background", "black")
        self.root.option_add("*Foreground", "white")

        # Title (e.g. "Scene 2")
        self.title_var = tk.StringVar(value=model.current_title)
        self.title_label = tk.Label(
            self.root,
            textvariable=self.title_var,
            font=("Segoe UI", 24),
            fg="white",
            bg="black",
        )
        self.title_label.pack(pady=(40, 10))

        # Time display (font size from model; content updated by _update_display)
        self.time_var = tk.StringVar(value=format_time(model.current_seconds))
        self.time_label = tk.Label(
            self.root,
            textvariable=self.time_var,
            font=("Consolas", model.clock_font_size),
            fg=COLOUR_WHITE,
            bg="black",
        )
        self.time_label.pack(pady=20)

        # Fullscreen: F11 toggle, Escape exit
        self.root.bind("<F11>", self._toggle_fullscreen)
        self.root.bind("<Escape>", self._leave_fullscreen)

        # Message line
        self.message_var = tk.StringVar(value=model.current_message)
        self.message_label = tk.Label(
            self.root,
            textvariable=self.message_var,
            font=("Segoe UI", 20),
            fg="white",
            bg="black",
        )
        self.message_label.pack(pady=10)

        # Image below message (optional)
        self._photo: Optional[ImageTk.PhotoImage] = None
        self.image_label = tk.Label(self.root, bg="black")
        self.image_label.pack(pady=(16, 20))

        model.add_listener(self._on_model_change)
        self._update_image()
        self._update_display()

    def _toggle_fullscreen(self, event: tk.Event) -> None:
        current = self.root.attributes("-fullscreen")
        self.root.attributes("-fullscreen", not current)

    def _leave_fullscreen(self, event: tk.Event) -> None:
        self.root.attributes("-fullscreen", False)

    def _update_display(self) -> None:
        """Update main time label every second: wall clock or countdown, and warning colour."""
        if self.model.show_wall_clock:
            self.time_var.set(datetime.now().strftime("%H:%M"))
            self.time_label.config(fg=COLOUR_WHITE)
        else:
            self.time_var.set(format_time(self.model.current_seconds))
            sec = self.model.current_seconds
            if sec <= self.model.critical_threshold_seconds:
                self.time_label.config(fg=COLOUR_RED)
            elif sec <= self.model.warning_threshold_seconds:
                self.time_label.config(fg=COLOUR_AMBER)
            else:
                self.time_label.config(fg=COLOUR_WHITE)
        self.time_label.config(font=("Consolas", self.model.clock_font_size))
        self.root.after(1000, self._update_display)

    def _on_model_change(self) -> None:
        self.title_var.set(self.model.current_title)
        self.message_var.set(self.model.current_message)
        self._update_image()
        # Time text/colour/font updated by _update_display; ensure font reflects model
        self.time_label.config(font=("Consolas", self.model.clock_font_size))

    def _update_image(self) -> None:
        path = self.model.current_image_path
        if not path or not Path(path).is_file():
            self.image_label.config(image="")
            self._photo = None
            return
        try:
            img = Image.open(path).convert("RGB")
            w, h = img.size
            if w > IMAGE_MAX_WIDTH or h > IMAGE_MAX_HEIGHT:
                ratio = min(IMAGE_MAX_WIDTH / w, IMAGE_MAX_HEIGHT / h)
                new_w, new_h = int(w * ratio), int(h * ratio)
                img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
            self._photo = ImageTk.PhotoImage(img)
            self.image_label.config(image=self._photo)
        except Exception:
            self.image_label.config(image="")
            self._photo = None


def create_clock_window(
    model: AppModel,
    parent: Optional[tk.Tk] = None,
    *,
    window_title: Optional[str] = None,
) -> ClockWindow:
    return ClockWindow(model, parent, window_title=window_title)
