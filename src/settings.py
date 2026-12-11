from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields

from .paths import USER_DATA_DIR, downloads_dir, log

SETTINGS_PATH = USER_DATA_DIR / "settings.json"
LANGUAGES = ("auto", "zh", "en")
_RENAMED_KEYS = {"prefer_nvenc": "prefer_gpu"}  # v1.0.3 and older


@dataclass
class Settings:
    output_dir: str = ""
    language: str = "auto"
    open_folder_when_done: bool = False
    delete_temp_source: bool = True
    prefer_gpu: bool = True
    skipped_version: str = ""
    last_run_version: str = ""


def load_settings() -> Settings:
    settings = Settings()
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as exc:
        log.warning("settings unreadable, using defaults: %s", exc)
        data = {}
    known = {f.name for f in fields(Settings)}
    for key, value in data.items():
        key = _RENAMED_KEYS.get(key, key)
        if key in known and isinstance(value, type(getattr(settings, key))):
            setattr(settings, key, value)
    if settings.language not in LANGUAGES:
        settings.language = "auto"
    if not settings.output_dir:
        settings.output_dir = str(downloads_dir())
    return settings


def save_settings(settings: Settings) -> None:
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        log.warning("could not save settings: %s", exc)
