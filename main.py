"""
Aftelklok – Podium countdown clock and control panel.
Run this file to start the app. Control panel is the main window; clock opens as second window.
"""
from clock_window import create_clock_window
from control_panel import create_control_panel
from model import AppModel
from persistence import load_settings


def main() -> None:
    model = AppModel()
    settings = load_settings()
    model.set_clock_font_size(settings["clock_font_size"])
    model.set_warning_threshold_seconds(settings["warning_threshold_seconds"])
    model.set_critical_threshold_seconds(settings["critical_threshold_seconds"])
    model.set_show_wall_clock(settings["show_wall_clock"])
    panel = create_control_panel(model)
    clock = create_clock_window(model, parent=panel.root)
    panel.root.mainloop()


if __name__ == "__main__":
    main()
