"""Load user-editable application settings from the data directory."""

import json
from pathlib import Path


DEFAULT_SETTINGS = {"clear_statistics_code": "123456"}


def load_app_settings(path: Path) -> dict[str, str]:
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        stored = {}
    return {key: str(stored.get(key, default)) for key, default in DEFAULT_SETTINGS.items()}
