# Aftelklok

Podium countdown clock with a separate control panel. The clock is shown on a second screen for actors; the control panel is used to start/pause/stop, add or subtract time, send messages, and run a time queue.

## Run the app

```bash
python main.py
```

Two windows open: the **control panel** (main window) and the **clock**. Move the clock window to the podium display. Closing the control panel exits the app.

## Requirements

- Python 3.10+ (for `list[TimeBlock]` etc.; can be relaxed if needed).
- No extra packages; the app uses only the standard library (Tkinter).

## Build naar .exe (Windows)

Om één losse `Aftelklok.exe` te maken die je dubbelklik kunt starten:

1. Installeer PyInstaller (eenmalig):
   ```bash
   pip install pyinstaller
   ```
2. Bouw de .exe:
   ```bash
   python -m PyInstaller --onefile --windowed --name Aftelklok main.py
   ```
3. De executable staat in `dist\Aftelklok.exe`. Die kun je kopiëren naar een map en daar starten (geen Python-installatie nodig op die machine).

`--onefile` = één bestand; `--windowed` = geen zwarte console-venster.

See [docs/DECISIONS.md](docs/DECISIONS.md) for design choices, behaviour details, and file layout.
