"""
Control panel: tabbed window for clock control, messages, and time queue.
Uses custom ttk styles for a modern look (no default Windows chrome).
"""
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

from typing import Optional

from clock_window import create_clock_window
from model import AppModel, ClockState, TimeBlock
from persistence import load_presets, load_queue, load_settings, save_presets, save_queue, save_settings
from web_server import ClockWebServer

# Theme: dark panel to complement the black clock window
BG_DARK = "#2d2d2d"
BG_MID = "#3d3d3d"
BG_BUTTON = "#4a4a4a"
BG_BUTTON_HOVER = "#5a5a5a"
BG_ENTRY = "#383838"
FG_LIGHT = "#e8e8e8"
FG_MUTED = "#a0a0a0"
ACCENT_START = "#2e7d32"   # green
ACCENT_PAUSE = "#ed6c02"  # orange
ACCENT_STOP = "#c62828"   # red
ACCENT_PRIMARY = "#1976d2"  # blue for primary actions
BORDER = "#555555"
FONT_UI = ("Segoe UI", 10)
FONT_UI_BOLD = ("Segoe UI", 10, "bold")
FONT_MONO = ("Consolas", 11)
TAB_PADDING = 12
BTN_PADDING_X = 12
BTN_PADDING_Y = 6
BTN_SPACING = 6


def format_time(seconds: int) -> str:
    s = max(0, seconds)
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    return f"{h:02d}:{m:02d}:{sec:02d}"


def parse_time(s: str) -> int:
    """Parse MM:SS or HH:MM:SS or plain seconds to total seconds. Returns 0 on error."""
    s = s.strip()
    if not s:
        return 0
    parts = s.split(":")
    try:
        if len(parts) == 1:
            return int(parts[0])
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    except ValueError:
        pass
    return 0


class ControlPanel:
    def __init__(self, model: AppModel) -> None:
        self.model = model
        self.root = tk.Tk()
        self.root.title("Aftelklok – Bedieningspaneel")
        self.root.minsize(500, 350)
        self.root.geometry("650x400")
        self.root.configure(bg=BG_DARK)

        self._setup_styles()

        # Scrollable container for the notebook (so small screens can scroll)
        container = ttk.Frame(self.root)
        container.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        canvas = tk.Canvas(
            container,
            bg=BG_DARK,
            highlightthickness=0,
        )
        scrollbar = ttk.Scrollbar(container)
        notebook_frame = ttk.Frame(canvas)
        self._canvas_window_id = canvas.create_window((0, 0), window=notebook_frame, anchor="nw")
        self.notebook = ttk.Notebook(notebook_frame)
        self.notebook.pack(side=tk.TOP, fill=tk.X)

        def _update_scrollbar_visibility() -> None:
            """Toon scrollbar alleen als de content hoger is dan het zichtbare gebied."""
            canvas.update_idletasks()
            bbox = canvas.bbox("all")
            if bbox is None:
                return
            content_height = bbox[3] - bbox[1]
            canvas_height = canvas.winfo_height()
            if content_height > canvas_height:
                scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
            else:
                scrollbar.pack_forget()

        def _on_frame_configure(event: tk.Event) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))
            _update_scrollbar_visibility()

        def _on_canvas_configure(event: tk.Event) -> None:
            canvas.itemconfig(self._canvas_window_id, width=event.width)
            _update_scrollbar_visibility()

        notebook_frame.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        def _scroll_mousewheel(event: tk.Event) -> None:
            bbox = canvas.bbox("all")
            if bbox is None:
                return
            content_height = bbox[3] - bbox[1]
            if content_height <= canvas.winfo_height():
                return  # Geen scrollen als alles past
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _bind_mousewheel(_: tk.Event) -> None:
            canvas.bind_all("<MouseWheel>", _scroll_mousewheel)

        def _unbind_mousewheel(_: tk.Event) -> None:
            canvas.unbind_all("<MouseWheel>")

        canvas.bind("<Enter>", _bind_mousewheel)
        canvas.bind("<Leave>", _unbind_mousewheel)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.configure(command=canvas.yview)
        _update_scrollbar_visibility()

        self.web_server = ClockWebServer(model)
        self.presets = load_presets()
        self._build_clock_tab()
        self._build_messages_tab()
        self._build_queue_tab()
        self._build_weergave_tab()
        self._build_web_tab()

        # Load saved queue if any
        queue_data = load_queue()
        if queue_data:
            blocks = [TimeBlock.from_dict(d) for d in queue_data]
            self.model.set_queue(blocks)
        self._last_saved_queue_json = self._queue_to_json()
        self._refresh_queue_list()  # toon opgeslagen queue direct bij openen
        model.add_listener(self._on_model_change)
        model.add_listener(self._save_queue_on_model_change)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_clock_timer()

    def _setup_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")

        # Frame (tabs content)
        style.configure(
            "TFrame",
            background=BG_DARK,
        )

        # Labels
        style.configure(
            "TLabel",
            background=BG_DARK,
            foreground=FG_LIGHT,
            font=FONT_UI,
            padding=(0, 4),
        )

        # Buttons: default dark style (consistent padding)
        style.configure(
            "TButton",
            background=BG_BUTTON,
            foreground=FG_LIGHT,
            font=FONT_UI,
            padding=(BTN_PADDING_X, BTN_PADDING_Y),
            borderwidth=0,
        )
        style.map("TButton", background=[("active", BG_BUTTON_HOVER), ("pressed", BG_MID)])

        # Primary action buttons (Start = green, Pause = orange, Stop = red)
        style.configure(
            "Start.TButton",
            background=ACCENT_START,
            foreground="white",
            font=FONT_UI_BOLD,
            padding=(BTN_PADDING_X, BTN_PADDING_Y),
        )
        style.map("Start.TButton", background=[("active", "#388e3c"), ("pressed", "#1b5e20")])

        style.configure(
            "Pause.TButton",
            background=ACCENT_PAUSE,
            foreground="white",
            font=FONT_UI,
            padding=(BTN_PADDING_X, BTN_PADDING_Y),
        )
        style.map("Pause.TButton", background=[("active", "#f57c00"), ("pressed", "#e65100")])

        style.configure(
            "Stop.TButton",
            background=ACCENT_STOP,
            foreground="white",
            font=FONT_UI,
            padding=(BTN_PADDING_X, BTN_PADDING_Y),
        )
        style.map("Stop.TButton", background=[("active", "#d32f2f"), ("pressed", "#b71c1c")])

        # Entry
        style.configure(
            "TEntry",
            fieldbackground=BG_ENTRY,
            foreground=FG_LIGHT,
            insertcolor=FG_LIGHT,
            padding=(8, 6),
            borderwidth=1,
        )

        # Combobox (dropdown) – same look as Entry
        style.configure(
            "TCombobox",
            fieldbackground=BG_ENTRY,
            background=BG_MID,
            foreground=FG_LIGHT,
            arrowcolor=FG_LIGHT,
            padding=(8, 6),
            borderwidth=0,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG_ENTRY)],
            background=[("readonly", BG_MID)],
            foreground=[("readonly", FG_LIGHT)],
        )

        # Notebook (tabs)
        style.configure(
            "TNotebook",
            background=BG_DARK,
        )
        style.configure(
            "TNotebook.Tab",
            background=BG_MID,
            foreground=FG_LIGHT,
            font=FONT_UI,
            padding=(14, 8),
        )
        style.map("TNotebook.Tab", background=[("selected", BG_DARK)], expand=[("selected", [1, 1, 1, 0])])
        style.configure("TNotebook.Tab", borderwidth=0)
        style.configure("TNotebook", tabmargins=[2, 4, 2, 0])

        # Scrollbar (match dark theme)
        style.configure(
            "TScrollbar",
            background=BG_MID,
            troughcolor=BG_DARK,
            borderwidth=0,
            arrowsize=0,
        )
        style.map("TScrollbar", background=[("active", BG_BUTTON)])

        # Checkbutton (donkere stijl, bijv. "Toon klok als uurwerk")
        style.configure(
            "TCheckbutton",
            background=BG_DARK,
            foreground=FG_LIGHT,
            font=FONT_UI,
            padding=(0, 4),
        )
        style.map(
            "TCheckbutton",
            background=[("active", BG_DARK)],
            foreground=[("active", FG_LIGHT)],
            indicatorcolor=[("selected", ACCENT_PRIMARY), ("!selected", BG_ENTRY)],
        )

    def _build_clock_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="Klok")
        content = ttk.Frame(tab, padding=TAB_PADDING)
        content.pack(anchor=tk.NW, fill=tk.X, expand=False)

        # Title for the clock (shown on the podium)
        ttk.Label(content, text="Titel van de klok:").grid(row=0, column=0, sticky=tk.W, pady=(0, 4))
        self.title_entry = ttk.Entry(content, width=40)
        self.title_entry.grid(row=1, column=0, columnspan=4, sticky=tk.EW, pady=(0, 4))
        self.title_entry.insert(0, self.model.current_title)
        ttk.Button(content, text="Toepassen", command=self._send_title).grid(row=1, column=4, padx=(BTN_SPACING, 0))
        content.columnconfigure(0, weight=1)

        # Current time display
        ttk.Label(content, text="Huidige tijd:").grid(row=2, column=0, sticky=tk.W, pady=(0, 4))
        self.clock_display_var = tk.StringVar(value=format_time(self.model.current_seconds))
        self.clock_display_label = ttk.Label(
            content, textvariable=self.clock_display_var,
            font=("Consolas", 18, "bold"),
        )
        self.clock_display_label.grid(row=3, column=0, columnspan=4, sticky=tk.W, pady=(0, 20))

        # Start / Pauze / Stop – accent-colored buttons; Preview naast Stop
        btn_frame = ttk.Frame(content)
        btn_frame.grid(row=4, column=0, columnspan=4, pady=(0, 20))
        ttk.Button(btn_frame, text="Start", command=self._start, style="Start.TButton").pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_frame, text="Pauze", command=self._pause, style="Pause.TButton").pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_frame, text="Stop", command=self._stop, style="Stop.TButton").pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_frame, text="Preview", command=self._open_preview_clock).pack(side=tk.LEFT)

        # Add time
        ttk.Label(content, text="Tijd toevoegen:").grid(row=5, column=0, sticky=tk.W, pady=(12, 4))
        add_frame = ttk.Frame(content)
        add_frame.grid(row=6, column=0, columnspan=4, sticky=tk.W, pady=(0, 12))
        ttk.Button(add_frame, text="+1 min", command=lambda: self.model.add_seconds(60)).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(add_frame, text="+5 min", command=lambda: self.model.add_seconds(300)).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(add_frame, text="+10 min", command=lambda: self.model.add_seconds(600)).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        self.add_entry = ttk.Entry(add_frame, width=10)
        self.add_entry.pack(side=tk.LEFT, padx=(BTN_SPACING * 2, BTN_SPACING))
        self.add_entry.insert(0, "MM:SS")
        ttk.Button(add_frame, text="Toevoegen", command=self._add_time).pack(side=tk.LEFT)

        # Subtract time
        ttk.Label(content, text="Tijd aftrekken:").grid(row=7, column=0, sticky=tk.W, pady=(12, 4))
        sub_frame = ttk.Frame(content)
        sub_frame.grid(row=8, column=0, columnspan=4, sticky=tk.W, pady=(0, 12))
        ttk.Button(sub_frame, text="-1 min", command=lambda: self.model.subtract_seconds(60)).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(sub_frame, text="-5 min", command=lambda: self.model.subtract_seconds(300)).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(sub_frame, text="-10 min", command=lambda: self.model.subtract_seconds(600)).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        self.sub_entry = ttk.Entry(sub_frame, width=10)
        self.sub_entry.pack(side=tk.LEFT, padx=(BTN_SPACING * 2, BTN_SPACING))
        self.sub_entry.insert(0, "MM:SS")
        ttk.Button(sub_frame, text="Aftrekken", command=self._subtract_time).pack(side=tk.LEFT)

        # Set time directly (optional)
        ttk.Label(content, text="Tijd instellen (MM:SS of HH:MM:SS):").grid(row=9, column=0, sticky=tk.W, pady=(20, 4))
        set_frame = ttk.Frame(content)
        set_frame.grid(row=10, column=0, columnspan=4, sticky=tk.W)
        self.set_entry = ttk.Entry(set_frame, width=12)
        self.set_entry.pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(set_frame, text="Instellen", command=self._set_time).pack(side=tk.LEFT)

        # Lettergrootte klok
        ttk.Label(content, text="Lettergrootte klok:").grid(row=11, column=0, sticky=tk.W, pady=(20, 4))
        self.font_size_var = tk.StringVar(value=str(self.model.clock_font_size))
        font_combo = ttk.Combobox(
            content,
            textvariable=self.font_size_var,
            values=("48", "72", "96", "120"),
            state="readonly",
            width=6,
        )
        font_combo.grid(row=12, column=0, sticky=tk.W, pady=(0, 4))
        font_combo.bind("<<ComboboxSelected>>", self._on_font_size_change)

        # Waarschuwing / Kritiek thresholds (invoerveld + knop naast elkaar per rij)
        ttk.Label(content, text="Waarschuwing onder (seconden of MM:SS):").grid(row=13, column=0, sticky=tk.W, pady=(12, 4))
        warn_row = ttk.Frame(content)
        warn_row.grid(row=14, column=0, sticky=tk.W, pady=(0, 4))
        self.warning_threshold_entry = ttk.Entry(warn_row, width=10)
        self.warning_threshold_entry.pack(side=tk.LEFT)
        self.warning_threshold_entry.insert(0, str(self.model.warning_threshold_seconds))
        ttk.Button(warn_row, text="Toepassen", command=self._apply_warning_threshold).pack(side=tk.LEFT, padx=(BTN_SPACING, 0))

        ttk.Label(content, text="Kritiek onder (seconden of MM:SS):").grid(row=15, column=0, sticky=tk.W, pady=(12, 4))
        crit_row = ttk.Frame(content)
        crit_row.grid(row=16, column=0, sticky=tk.W, pady=(0, 4))
        self.critical_threshold_entry = ttk.Entry(crit_row, width=10)
        self.critical_threshold_entry.pack(side=tk.LEFT)
        self.critical_threshold_entry.insert(0, str(self.model.critical_threshold_seconds))
        ttk.Button(crit_row, text="Toepassen", command=self._apply_critical_threshold).pack(side=tk.LEFT, padx=(BTN_SPACING, 0))

    def _start_clock_timer(self) -> None:
        """Run the 1-second timer so all clock windows stay in sync (single source of ticks)."""
        reached_zero = self.model.tick()
        if reached_zero:
            self.model.advance_to_next_queue_block()
        self.model.tick_display_durations()
        self.root.after(1000, self._start_clock_timer)

    def _open_preview_clock(self) -> None:
        """Spawn a second clock window with the same data (preview for backstage)."""
        create_clock_window(
            self.model,
            parent=self.root,
            window_title="Aftelklok – Preview",
        )

    def _build_messages_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="Berichten")
        content = ttk.Frame(tab, padding=TAB_PADDING)
        content.pack(anchor=tk.NW, fill=tk.X, expand=False)

        ttk.Label(content, text="Bericht voor op het podium:").grid(row=0, column=0, sticky=tk.W, pady=(0, 6))
        self.message_entry = ttk.Entry(content, width=50)
        self.message_entry.grid(row=1, column=0, sticky=tk.EW, pady=(0, 6))
        content.columnconfigure(0, weight=1)

        ttk.Label(content, text="Toon gedurende:").grid(row=2, column=0, sticky=tk.W, pady=(0, 4))
        self.display_duration_var = tk.StringVar(value="Blijft staan")
        self.display_duration_combo = ttk.Combobox(
            content,
            textvariable=self.display_duration_var,
            values=("Blijft staan", "5 seconden", "10 seconden", "15 seconden", "30 seconden", "1 minuut", "2 minuten"),
            state="readonly",
            width=18,
        )
        self.display_duration_combo.grid(row=3, column=0, sticky=tk.W, pady=(0, 12))

        btn_frame = ttk.Frame(content)
        btn_frame.grid(row=4, column=0, sticky=tk.W)
        ttk.Button(btn_frame, text="Verstuur naar klok", command=self._send_message).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_frame, text="Wissen", command=self._clear_message).pack(side=tk.LEFT)

        ttk.Label(content, text="Presets:").grid(row=5, column=0, sticky=tk.W, pady=(20, 4))
        self.presets_frame = ttk.Frame(content)
        self.presets_frame.grid(row=6, column=0, sticky=tk.W, pady=(0, 6))
        self._refresh_preset_buttons()
        preset_btn_row = ttk.Frame(content)
        preset_btn_row.grid(row=7, column=0, sticky=tk.W)
        ttk.Button(preset_btn_row, text="Beheer presets", command=self._manage_presets_dialog).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(preset_btn_row, text="Presets importeren...", command=self._presets_import).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(preset_btn_row, text="Presets exporteren...", command=self._presets_export).pack(side=tk.LEFT)

        ttk.Label(content, text="Foto onder de tijd:").grid(row=8, column=0, sticky=tk.W, pady=(20, 6))
        photo_btn_frame = ttk.Frame(content)
        photo_btn_frame.grid(row=9, column=0, sticky=tk.W)
        ttk.Button(photo_btn_frame, text="Foto kiezen...", command=self._choose_photo).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(photo_btn_frame, text="Foto verwijderen", command=self._clear_photo).pack(side=tk.LEFT)

    def _build_queue_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="Tijdblokken")
        content = ttk.Frame(tab, padding=TAB_PADDING)
        content.pack(anchor=tk.NW, fill=tk.X, expand=False)

        # Listbox with scrollbar (max 20 regels hoog, volledige breedte)
        list_frame = ttk.Frame(content)
        list_frame.grid(row=0, column=0, columnspan=3, sticky=tk.EW, pady=(0, 8))
        content.columnconfigure(0, weight=1)

        self.queue_listbox = tk.Listbox(
            list_frame,
            height=20,
            width=100,
            font=FONT_MONO,
            bg=BG_ENTRY,
            fg=FG_LIGHT,
            selectbackground=ACCENT_PRIMARY,
            selectforeground="white",
            borderwidth=0,
            highlightthickness=0,
            activestyle="none",
        )
        scrollbar = ttk.Scrollbar(list_frame)
        self.queue_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.queue_listbox.config(yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.queue_listbox.yview)

        # Buttons: Add, Remove, Up, Down, Load selected, Play queue
        btn_row = ttk.Frame(content)
        btn_row.grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=8)
        ttk.Button(btn_row, text="Blok toevoegen", command=self._queue_add).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Verwijderen", command=self._queue_remove).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Omhoog", command=self._queue_move_up).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Omlaag", command=self._queue_move_down).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Geselecteerd inladen", command=self._queue_load_selected).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Wachtrij afspelen", command=self._play_queue, style="Start.TButton").pack(side=tk.LEFT)

        # Import / Export
        io_row = ttk.Frame(content)
        io_row.grid(row=2, column=0, columnspan=2, sticky=tk.W, pady=12)
        ttk.Button(io_row, text="Importeren...", command=self._queue_import).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(io_row, text="Exporteren...", command=self._queue_export).pack(side=tk.LEFT)

        self._refresh_queue_list()

    def _build_weergave_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="Weergave")
        content = ttk.Frame(tab, padding=TAB_PADDING)
        content.pack(anchor=tk.NW, fill=tk.X, expand=False)

        self.wall_clock_var = tk.BooleanVar(value=self.model.show_wall_clock)
        wall_cb = ttk.Checkbutton(
            content,
            text="Toon klok als uurwerk (huidige tijd, bijv. 22:52)",
            variable=self.wall_clock_var,
            command=self._on_wall_clock_toggle,
        )
        wall_cb.grid(row=0, column=0, sticky=tk.W, pady=(0, 12))

    def _on_wall_clock_toggle(self) -> None:
        self.model.set_show_wall_clock(self.wall_clock_var.get())
        save_settings({
            "clock_font_size": self.model.clock_font_size,
            "warning_threshold_seconds": self.model.warning_threshold_seconds,
            "critical_threshold_seconds": self.model.critical_threshold_seconds,
            "show_wall_clock": self.model.show_wall_clock,
        })

    def _build_web_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="Webweergave")
        content = ttk.Frame(tab, padding=TAB_PADDING)
        content.pack(anchor=tk.NW, fill=tk.X, expand=False)

        ttk.Label(
            content,
            text="Toon de klok op je telefoon of tablet (zelfde WiFi). Start de server en open de onderstaande URL.",
            wraplength=400,
        ).grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 12))

        ttk.Label(content, text="Poort:").grid(row=1, column=0, sticky=tk.W, pady=(0, 4))
        self.web_port_var = tk.StringVar(value="8080")
        self.web_port_entry = ttk.Entry(content, textvariable=self.web_port_var, width=8)
        self.web_port_entry.grid(row=2, column=0, sticky=tk.W, pady=(0, 12))

        self.web_start_stop_btn = ttk.Button(content, text="Start server", command=self._web_toggle_server)
        self.web_start_stop_btn.grid(row=3, column=0, columnspan=2, sticky=tk.W, pady=(0, 12))

        ttk.Label(content, text="URL (op telefoon of tablet):").grid(row=4, column=0, sticky=tk.W, pady=(0, 4))
        self.web_url_var = tk.StringVar(value="")
        self.web_url_entry = ttk.Entry(content, textvariable=self.web_url_var, width=45)
        self.web_url_entry.grid(row=5, column=0, sticky=tk.EW, pady=(0, 4))
        content.columnconfigure(0, weight=1)
        self.web_copy_btn = ttk.Button(content, text="Kopieer URL", command=self._web_copy_url, state=tk.DISABLED)
        self.web_copy_btn.grid(row=5, column=1, padx=(BTN_SPACING, 0), pady=(0, 4))

        self.web_status_var = tk.StringVar(value="Server gestopt")
        ttk.Label(content, textvariable=self.web_status_var).grid(row=6, column=0, columnspan=2, sticky=tk.W, pady=(12, 0))

    def _web_toggle_server(self) -> None:
        if self.web_server.is_running():
            self.web_server.stop()
            self.web_url_var.set("")
            self.web_status_var.set("Server gestopt")
            self.web_start_stop_btn.configure(text="Start server")
            self.web_copy_btn.configure(state=tk.DISABLED)
            self.web_port_entry.configure(state="normal")
        else:
            try:
                port = int(self.web_port_var.get().strip() or "8080")
            except ValueError:
                port = 8080
            if port <= 0 or port > 65535:
                port = 8080
            if not self.web_server.start(port):
                messagebox.showerror(
                    "Server starten mislukt",
                    f"Kon niet binden op poort {port}. Mogelijk in gebruik of geen rechten.",
                    parent=self.root,
                )
                return
            self.web_port_var.set(str(port))
            self.web_url_var.set(ClockWebServer.get_local_url(port))
            self.web_status_var.set(f"Server draait op poort {port}")
            self.web_start_stop_btn.configure(text="Stop server")
            self.web_copy_btn.configure(state=tk.NORMAL)
            self.web_port_entry.configure(state="readonly")

    def _web_copy_url(self) -> None:
        url = self.web_url_var.get()
        if url:
            self.root.clipboard_clear()
            self.root.clipboard_append(url)

    def _queue_to_json(self) -> str:
        """Serialized queue for change detection (so we only save when queue changed)."""
        return json.dumps([b.to_dict() for b in self.model.queue], sort_keys=True, ensure_ascii=False)

    def _save_queue_on_model_change(self) -> None:
        """Listener: persist queue only when queue content actually changed."""
        current = self._queue_to_json()
        if current == self._last_saved_queue_json:
            return
        try:
            save_queue(self.model.queue)
            self._last_saved_queue_json = current
        except Exception:
            pass  # avoid breaking the app; queue will save on next change

    def _on_model_change(self) -> None:
        self.clock_display_var.set(format_time(self.model.current_seconds))
        # Keep title entry in sync when model title changes (e.g. from queue)
        current = self.title_entry.get().strip()
        if current != self.model.current_title:
            self.title_entry.delete(0, tk.END)
            self.title_entry.insert(0, self.model.current_title)
        self.wall_clock_var.set(self.model.show_wall_clock)
        self._refresh_queue_list()

    def _start(self) -> None:
        self.model.set_clock_state(ClockState.RUNNING)

    def _pause(self) -> None:
        self.model.set_clock_state(ClockState.PAUSED)

    def _stop(self) -> None:
        self.model.set_clock_state(ClockState.STOPPED)

    def _add_time(self) -> None:
        val = parse_time(self.add_entry.get())
        if val > 0:
            self.model.add_seconds(val)

    def _subtract_time(self) -> None:
        val = parse_time(self.sub_entry.get())
        if val > 0:
            self.model.subtract_seconds(val)

    def _set_time(self) -> None:
        val = parse_time(self.set_entry.get())
        self.model.set_current_seconds(val)

    def _on_font_size_change(self, event: tk.Event) -> None:
        try:
            size = int(self.font_size_var.get())
            self.model.set_clock_font_size(size)
            save_settings({
                "clock_font_size": self.model.clock_font_size,
                "warning_threshold_seconds": self.model.warning_threshold_seconds,
                "critical_threshold_seconds": self.model.critical_threshold_seconds,
                "show_wall_clock": self.model.show_wall_clock,
            })
        except ValueError:
            pass

    def _apply_warning_threshold(self) -> None:
        val = parse_time(self.warning_threshold_entry.get())
        if val >= 0:
            self.model.set_warning_threshold_seconds(val)
            save_settings({
                "clock_font_size": self.model.clock_font_size,
                "warning_threshold_seconds": self.model.warning_threshold_seconds,
                "critical_threshold_seconds": self.model.critical_threshold_seconds,
                "show_wall_clock": self.model.show_wall_clock,
            })

    def _apply_critical_threshold(self) -> None:
        val = parse_time(self.critical_threshold_entry.get())
        if val >= 0:
            self.model.set_critical_threshold_seconds(val)
            save_settings({
                "clock_font_size": self.model.clock_font_size,
                "warning_threshold_seconds": self.model.warning_threshold_seconds,
                "critical_threshold_seconds": self.model.critical_threshold_seconds,
                "show_wall_clock": self.model.show_wall_clock,
            })

    def _send_title(self) -> None:
        title = self.title_entry.get().strip()
        self.model.set_current_title(title)

    def _get_display_duration_seconds(self) -> Optional[int]:
        val = self.display_duration_var.get().strip()
        if not val or val == "Blijft staan":
            return None
        if val == "5 seconden":
            return 5
        if val == "10 seconden":
            return 10
        if val == "15 seconden":
            return 15
        if val == "30 seconden":
            return 30
        if val == "1 minuut":
            return 60
        if val == "2 minuten":
            return 120
        return None

    def _send_message(self) -> None:
        msg = self.message_entry.get().strip()
        self.model.set_current_message(msg, duration_seconds=self._get_display_duration_seconds())

    def _clear_message(self) -> None:
        self.model.set_current_message("")
        self.message_entry.delete(0, tk.END)

    def _choose_photo(self) -> None:
        path = filedialog.askopenfilename(
            title="Foto voor op de klok",
            filetypes=[
                ("Afbeeldingen", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"),
                ("Alle bestanden", "*.*"),
            ],
            parent=self.root,
        )
        if path:
            self.model.set_current_image_path(path, duration_seconds=self._get_display_duration_seconds())

    def _clear_photo(self) -> None:
        self.model.set_current_image_path(None)

    def _refresh_preset_buttons(self) -> None:
        for w in self.presets_frame.winfo_children():
            w.destroy()
        for p in self.presets:
            label = p.get("label", "?")
            msg = p.get("message", "")
            dur = p.get("duration_seconds")
            btn = ttk.Button(
                self.presets_frame,
                text=label,
                command=lambda m=msg, d=dur: self.model.set_current_message(m, d),
            )
            btn.pack(side=tk.LEFT, padx=(0, BTN_SPACING), pady=2)

    def _manage_presets_dialog(self) -> None:
        dlg = tk.Toplevel(self.root)
        dlg.title("Beheer presets")
        dlg.transient(self.root)
        dlg.grab_set()
        list_frame = ttk.Frame(dlg, padding=TAB_PADDING)
        list_frame.pack(fill=tk.BOTH, expand=True)
        lb = tk.Listbox(list_frame, height=10, width=50, font=FONT_MONO, bg=BG_ENTRY, fg=FG_LIGHT)
        lb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        lb.config(yscrollcommand=scrollbar.set)
        scrollbar.config(command=lb.yview)

        def refresh_list() -> None:
            lb.delete(0, tk.END)
            for p in self.presets:
                lb.insert(tk.END, f"{p.get('label', '?')} – {p.get('message', '')}")

        refresh_list()

        duration_options = ("Blijft staan", "5 seconden", "10 seconden", "15 seconden", "30 seconden", "1 minuut", "2 minuten")

        def duration_to_seconds(s: str) -> Optional[int]:
            if not s or s == "Blijft staan":
                return None
            if s == "5 seconden": return 5
            if s == "10 seconden": return 10
            if s == "15 seconden": return 15
            if s == "30 seconden": return 30
            if s == "1 minuut": return 60
            if s == "2 minuten": return 120
            return None

        def add_preset() -> None:
            title = simpledialog.askstring("Preset toevoegen", "Label (knoptekst):", parent=dlg)
            if title is None:
                return
            title = title.strip() or "Nieuw"
            msg = simpledialog.askstring("Preset toevoegen", "Bericht:", parent=dlg)
            if msg is None:
                return
            dur_dialog = tk.Toplevel(dlg)
            dur_dialog.title("Toon gedurende")
            dur_var = tk.StringVar(value="Blijft staan")
            ttk.Label(dur_dialog, text="Toon gedurende:").pack(anchor=tk.W, padx=10, pady=5)
            cb = ttk.Combobox(dur_dialog, textvariable=dur_var, values=duration_options, state="readonly", width=18)
            cb.pack(anchor=tk.W, padx=10, pady=5)
            def ok() -> None:
                dur_dialog.destroy()
                self.presets.append({"label": title, "message": msg, "duration_seconds": duration_to_seconds(dur_var.get())})
                save_presets(self.presets)
                refresh_list()
                self._refresh_preset_buttons()
            ttk.Button(dur_dialog, text="OK", command=ok).pack(pady=10)
            dur_dialog.transient(dlg)
            dur_dialog.grab_set()
            dur_dialog.wait_window()
            dur_dialog.destroy()

        def edit_preset() -> None:
            sel = lb.curselection()
            if not sel:
                messagebox.showinfo("Geen selectie", "Selecteer een preset om te bewerken.", parent=dlg)
                return
            idx = int(sel[0])
            p = self.presets[idx]
            title = simpledialog.askstring("Preset bewerken", "Label (knoptekst):", initialvalue=p.get("label", ""), parent=dlg)
            if title is None:
                return
            title = title.strip() or "Nieuw"
            msg = simpledialog.askstring("Preset bewerken", "Bericht:", initialvalue=p.get("message", ""), parent=dlg)
            if msg is None:
                return
            current_dur = p.get("duration_seconds")
            current_dur_str = "Blijft staan"
            if current_dur == 5: current_dur_str = "5 seconden"
            elif current_dur == 10: current_dur_str = "10 seconden"
            elif current_dur == 15: current_dur_str = "15 seconden"
            elif current_dur == 30: current_dur_str = "30 seconden"
            elif current_dur == 60: current_dur_str = "1 minuut"
            elif current_dur == 120: current_dur_str = "2 minuten"
            dur_dialog = tk.Toplevel(dlg)
            dur_dialog.title("Toon gedurende")
            dur_var = tk.StringVar(value=current_dur_str)
            ttk.Label(dur_dialog, text="Toon gedurende:").pack(anchor=tk.W, padx=10, pady=5)
            ttk.Combobox(dur_dialog, textvariable=dur_var, values=duration_options, state="readonly", width=18).pack(anchor=tk.W, padx=10, pady=5)
            def ok() -> None:
                dur_dialog.destroy()
                self.presets[idx] = {"label": title, "message": msg, "duration_seconds": duration_to_seconds(dur_var.get())}
                save_presets(self.presets)
                refresh_list()
                self._refresh_preset_buttons()
            ttk.Button(dur_dialog, text="OK", command=ok).pack(pady=10)
            dur_dialog.transient(dlg)
            dur_dialog.grab_set()
            dur_dialog.wait_window()
            dur_dialog.destroy()

        def remove_preset() -> None:
            sel = lb.curselection()
            if not sel:
                messagebox.showinfo("Geen selectie", "Selecteer een preset om te verwijderen.", parent=dlg)
                return
            idx = int(sel[0])
            del self.presets[idx]
            save_presets(self.presets)
            refresh_list()
            self._refresh_preset_buttons()

        btn_row = ttk.Frame(dlg, padding=TAB_PADDING)
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="Toevoegen", command=add_preset).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Bewerken", command=edit_preset).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Verwijderen", command=remove_preset).pack(side=tk.LEFT, padx=(0, BTN_SPACING))
        ttk.Button(btn_row, text="Sluiten", command=dlg.destroy).pack(side=tk.RIGHT)

    def _presets_import(self) -> None:
        path = filedialog.askopenfilename(
            title="Presets importeren",
            filetypes=[("JSON-bestanden", "*.json"), ("Alle bestanden", "*.*")],
            parent=self.root,
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            presets = data if isinstance(data, list) else []
            self.presets = presets
            save_presets(self.presets)
            self._refresh_preset_buttons()
            messagebox.showinfo("Geïmporteerd", f"{len(presets)} presets geïmporteerd.", parent=self.root)
        except Exception as e:
            messagebox.showerror("Fout", f"Importeren mislukt: {e}", parent=self.root)

    def _presets_export(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Presets exporteren",
            defaultextension=".json",
            filetypes=[("JSON-bestanden", "*.json"), ("Alle bestanden", "*.*")],
            parent=self.root,
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.presets, f, indent=2, ensure_ascii=False)
            messagebox.showinfo("Geëxporteerd", "Presets opgeslagen.", parent=self.root)
        except Exception as e:
            messagebox.showerror("Fout", f"Exporteren mislukt: {e}", parent=self.root)

    def _refresh_queue_list(self) -> None:
        self.queue_listbox.delete(0, tk.END)
        for i, block in enumerate(self.model.queue):
            text = f"{block.title}  –  {format_time(block.duration_seconds)}"
            self.queue_listbox.insert(tk.END, text)
        # Keep selection in sync if playing from queue
        if 0 <= self.model.current_block_index < self.queue_listbox.size():
            self.queue_listbox.selection_clear(0, tk.END)
            self.queue_listbox.selection_set(self.model.current_block_index)
            self.queue_listbox.see(self.model.current_block_index)

    def _queue_load_selected(self) -> None:
        """Laad het geselecteerde queue-blok op de klok (titel + tijd)."""
        sel = self.queue_listbox.curselection()
        if not sel:
            messagebox.showinfo("Geen selectie", "Selecteer eerst een blok om in te laden.", parent=self.root)
            return
        idx = int(sel[0])
        if idx < 0 or idx >= len(self.model.queue):
            return
        block = self.model.queue[idx]
        self.model.set_current_title(block.title)
        self.model.set_current_seconds(block.duration_seconds)
        self.model.set_current_block_index(idx)

    def _queue_add(self) -> None:
        title = simpledialog.askstring("Blok toevoegen", "Titel van het blok:", parent=self.root)
        if title is None:
            return
        title = title.strip() or "Nieuw blok"
        dur_str = simpledialog.askstring("Blok toevoegen", "Duur (MM:SS of seconden):", parent=self.root)
        if dur_str is None:
            return
        dur = parse_time(dur_str)
        if dur <= 0:
            messagebox.showwarning("Ongeldige duur", "Voer een geldige duur in (bijv. 5:00 of 300).", parent=self.root)
            return
        new_blocks = self.model.queue + [TimeBlock(title=title, duration_seconds=dur)]
        self.model.set_queue(new_blocks)

    def _queue_remove(self) -> None:
        sel = self.queue_listbox.curselection()
        if not sel:
            messagebox.showinfo("Geen selectie", "Selecteer eerst een blok om te verwijderen.", parent=self.root)
            return
        idx = int(sel[0])
        new_blocks = [b for i, b in enumerate(self.model.queue) if i != idx]
        self.model.set_queue(new_blocks)
        if self.model.current_block_index == idx:
            self.model.set_current_block_index(-1)
        elif self.model.current_block_index > idx:
            self.model.set_current_block_index(self.model.current_block_index - 1)

    def _queue_move_up(self) -> None:
        sel = self.queue_listbox.curselection()
        if not sel or sel[0] == 0:
            return
        idx = int(sel[0])
        blocks = list(self.model.queue)
        blocks[idx], blocks[idx - 1] = blocks[idx - 1], blocks[idx]
        self.model.set_queue(blocks)
        if self.model.current_block_index == idx:
            self.model.set_current_block_index(idx - 1)
        elif self.model.current_block_index == idx - 1:
            self.model.set_current_block_index(idx)
        self.queue_listbox.selection_clear(0, tk.END)
        self.queue_listbox.selection_set(idx - 1)

    def _queue_move_down(self) -> None:
        sel = self.queue_listbox.curselection()
        if not sel or sel[0] >= self.queue_listbox.size() - 1:
            return
        idx = int(sel[0])
        blocks = list(self.model.queue)
        blocks[idx], blocks[idx + 1] = blocks[idx + 1], blocks[idx]
        self.model.set_queue(blocks)
        if self.model.current_block_index == idx:
            self.model.set_current_block_index(idx + 1)
        elif self.model.current_block_index == idx + 1:
            self.model.set_current_block_index(idx)
        self.queue_listbox.selection_clear(0, tk.END)
        self.queue_listbox.selection_set(idx + 1)

    def _play_queue(self) -> None:
        if not self.model.queue:
            messagebox.showinfo("Lege wachtrij", "Voeg eerst blokken toe aan de wachtrij.", parent=self.root)
            return
        first = self.model.queue[0]
        self.model.set_current_title(first.title)
        self.model.set_current_seconds(first.duration_seconds)
        self.model.set_current_block_index(0)
        self.model.set_clock_state(ClockState.RUNNING)

    def _queue_import(self) -> None:
        path = filedialog.askopenfilename(
            title="Wachtrij importeren",
            filetypes=[("JSON-bestanden", "*.json"), ("Alle bestanden", "*.*")],
            parent=self.root,
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            blocks = [TimeBlock.from_dict(d) for d in data]
            # Replace current queue (documented in DECISIONS.md)
            self.model.set_queue(blocks)
            messagebox.showinfo("Geïmporteerd", f"{len(blocks)} blokken geïmporteerd.", parent=self.root)
        except Exception as e:
            messagebox.showerror("Fout", f"Importeren mislukt: {e}", parent=self.root)

    def _queue_export(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Wachtrij exporteren",
            defaultextension=".json",
            filetypes=[("JSON-bestanden", "*.json"), ("Alle bestanden", "*.*")],
            parent=self.root,
        )
        if not path:
            return
        try:
            data = [b.to_dict() for b in self.model.queue]
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            messagebox.showinfo("Geëxporteerd", "Wachtrij opgeslagen.", parent=self.root)
        except Exception as e:
            messagebox.showerror("Fout", f"Exporteren mislukt: {e}", parent=self.root)

    def _on_close(self) -> None:
        if self.web_server.is_running():
            self.web_server.stop()
        self.root.quit()
        self.root.destroy()


def create_control_panel(model: AppModel) -> ControlPanel:
    return ControlPanel(model)
