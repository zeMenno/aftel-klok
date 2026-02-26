"""
Persistence for Aftelklok: app data directory, presets, queue, and settings.
Uses JSON and standard library only; no extra dependencies.
"""
import json
import os
from pathlib import Path
from typing import Any

from model import TimeBlock


def get_app_data_dir() -> Path:
    """Return the app data directory; create it if it does not exist."""
    if os.name == "nt":
        base = os.environ.get("APPDATA", Path.home())
        path = Path(base) / "Aftelklok"
    else:
        path = Path.home() / ".config" / "Aftelklok"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _presets_path() -> Path:
    return get_app_data_dir() / "presets.json"


def load_presets() -> list[dict[str, Any]]:
    """Load presets from disk. Returns empty list if file missing or invalid."""
    path = _presets_path()
    if not path.is_file():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def save_presets(presets: list[dict[str, Any]]) -> None:
    """Save presets to disk."""
    path = _presets_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(presets, f, indent=2, ensure_ascii=False)


def _queue_path() -> Path:
    return get_app_data_dir() / "queue.json"


def load_queue() -> list[dict[str, Any]]:
    """Load queue as list of dicts (for TimeBlock.from_dict). Returns empty list if missing/invalid."""
    path = _queue_path()
    if not path.is_file():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def save_queue(blocks: list[TimeBlock]) -> None:
    """Save queue to disk."""
    get_app_data_dir()  # ensure directory exists
    path = _queue_path()
    data = [b.to_dict() for b in blocks]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _settings_path() -> Path:
    return get_app_data_dir() / "settings.json"


_DEFAULT_SETTINGS = {
    "clock_font_size": 72,
    "warning_threshold_seconds": 60,
    "critical_threshold_seconds": 30,
    "show_wall_clock": False,
}


def load_settings() -> dict[str, Any]:
    """Load settings from disk. Missing keys get defaults."""
    path = _settings_path()
    out = dict(_DEFAULT_SETTINGS)
    if not path.is_file():
        return out
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k in _DEFAULT_SETTINGS:
                if k in data:
                    out[k] = data[k]
    except (json.JSONDecodeError, OSError):
        pass
    return out


def save_settings(settings: dict[str, Any]) -> None:
    """Save settings to disk (merge with current; only known keys are written)."""
    path = _settings_path()
    current = load_settings()
    for k in _DEFAULT_SETTINGS:
        if k in settings:
            current[k] = settings[k]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2)
