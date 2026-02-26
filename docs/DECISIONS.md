# Aftelklok – Design & implementation decisions

This document records what the app does and why certain choices were made, so future prompts and maintainers have a single source of truth.

---

## 1. Overview

- **What it is**: A two-window Python app for a **countdown clock** shown on a podium screen (for actors) and a **control panel** to operate it.
- **Clock**: Displays time as `00:00:00`, black background, white text. Optional title (e.g. scene name) and message line. Can show countdown or, in “wall-clock” mode, current time (e.g. 22:52). Configurable font size; visual warning colours when countdown is low. Fullscreen via F11.
- **Control panel**: Tabbed window with (1) Klok: start/pause/stop, add/subtract time, font size and warning thresholds; (2) Berichten: send text, message presets (user-defined, saved), import/export presets; (3) Tijdblokken: queue, import/export, auto-saved to disk; (4) Weergave: wall-clock mode toggle; (5) Webweergave: local server for phone/tablet.
- **Same machine**: Both windows run in one process on one computer; the clock window can be moved to a second display (e.g. projector).

---

## 2. Architecture

- **Single process**: One Python process; no network or separate processes.
- **Shared model**: All state lives in `AppModel` in `model.py`. The clock window and control panel both read from and (panel only) write to this model. Listeners are used to refresh the UI when the model changes.
- **Timer**: No background threads. The clock uses Tk’s `after(1000, tick)` to decrement every second when state is “running”. This avoids race conditions and keeps everything on the main thread.

---

## 3. GUI framework

- **Tkinter** is used. Reasons:
  - Part of the Python standard library; no extra dependencies.
  - Sufficient for two windows (one `Tk`, one `Toplevel`), tabs, buttons, listbox, file dialogs.
  - Works on Windows (and other platforms) without extra setup.

---

## 4. Clock behaviour

- **Countdown**: Time goes from the set value down to 0. “Add time” increases remaining time; “Subtract time” decreases it. Add/subtract work in any state (running, paused, stopped).
- **Format**: `HH:MM:SS` (e.g. `00:05:30`). Display is plain: black background, white text, no extra styling.
- **Title**: One line above the time (e.g. “Scene 2”), set when playing a queue block or manually. Shown whenever non-empty.
- **Message**: One line below the time for operator messages to the stage. Sent from the Messages tab; persists until cleared with “Wissen” (Clear). No auto-hide timer.
- **At zero**: When the countdown reaches 0 while playing from the queue, the next block in the queue is loaded automatically (same title, new duration) and the clock keeps running. When there is no next block, the clock stops at 0 and leaves queue mode.
- **Window**: Normal window by default; **F11** toggles fullscreen, **Escape** exits fullscreen. Clock can be moved to the podium screen.
- **Wall-clock mode**: In the Weergave tab, “Toon klok als uurwerk” switches the main display from countdown to current time (HH:MM), updated every second. Setting is saved and restored on startup.
- **Font size**: Configurable in the Klok tab (e.g. 48, 72, 96, 120). Saved in settings.
- **Visual warnings**: When showing countdown (not wall-clock), the time colour can change: amber below the “warning” threshold (default 60 s), red below the “critical” threshold (default 30 s). Thresholds are configurable in the Klok tab and saved.

---

## 5. Time queue

- **Structure**: Each block has `title` (string) and `duration_seconds` (int). Order in the list is playback order.
- **Play queue**: “Wachtrij afspelen” loads the first block into the clock (title + time), sets state to running, and sets the current queue index to 0. When that block hits 0, the model’s `advance_to_next_queue_block()` loads the next block and continues; when the last block finishes, the clock stops and queue index is cleared.
- **Import**: Load from a JSON file. **Replaces** the current queue (does not append). File format: array of objects with `title` and `duration_seconds`. Example:
  ```json
  [
    { "title": "Scene 1", "duration_seconds": 600 },
    { "title": "Break", "duration_seconds": 300 }
  ]
  ```
- **Export**: Save the current queue to a JSON file in the same format.
- **Auto-save**: The queue is automatically saved to app data whenever it changes (add, remove, move, import). On startup, the saved queue is loaded if present. Manual Import/Export still use a file dialog for user-chosen files.

---

## 6. Messages

- **Send**: Text entered in the Messages tab is sent to the model; the clock window shows it in the message line.
- **Clear**: “Wissen” clears the message in the model and in the text field. Message stays on the clock until cleared (no auto-hide).
- **Presets**: User-defined presets (label, message, optional display duration). Stored on disk in app data; “Beheer presets” to add/edit/remove; “Presets importeren…” / “Presets exporteren…” for backup or sharing (JSON).

---

## 7. Persistence and config location

- **App data directory**: On Windows, `%APPDATA%\Aftelklok`; on Linux/macOS, `~/.config/Aftelklok`. Created automatically.
- **Files**: `presets.json` (message presets), `queue.json` (time block queue), `settings.json` (font size, warning/critical thresholds, show_wall_clock). All JSON, UTF-8.

---

## 8. File layout

| File | Purpose |
|------|--------|
| `main.py` | Entry point: creates `AppModel`, loads settings and applies to model, creates control panel and clock, then `mainloop()`. |
| `model.py` | Shared state: `AppModel`, `ClockState`, `TimeBlock`; display settings (font size, thresholds, show_wall_clock); timer and queue logic. |
| `clock_window.py` | Clock UI: time (countdown or wall clock), title, message, image; font size and warning colours; fullscreen (F11/Escape). |
| `control_panel.py` | Tabbed panel: Klok, Berichten (with presets), Tijdblokken, Weergave, Webweergave; loads/saves queue and settings. |
| `persistence.py` | App data dir; load/save presets, queue, settings (JSON). |
| `web_server.py` | Local HTTP server: clock page with wall-clock mode, font size, and warning colours. |
| `docs/DECISIONS.md` | This file. |
| `README.md` | How to run the app and pointer to this doc. |
| `requirements.txt` | Pillow for images; Tkinter is stdlib. |

---

## 9. Future extensions

- New behaviour and its rationale should be documented in this file (new sections or bullets under the relevant section above).
- Possible later additions (to be decided): sound at zero, queue append on import option, etc.
