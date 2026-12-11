"""Filesystem locations and logging. Stdlib only, so main.py can import it
before anything that might fail."""

from __future__ import annotations

import logging
import os
import shutil
import sys
from collections import deque
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _app_root() -> Path:
    # PyInstaller (macOS flet pack) unpacks data files under sys._MEIPASS.
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[1]


def _user_data_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "YTDL"
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "YTDL"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "ytdl"


APP_ROOT = _app_root()  # read-only program files (pic/, bin/, tools/)
USER_DATA_DIR = _user_data_dir()  # settings, logs, caches; survives app updates
LOG_PATH = USER_DATA_DIR / "ytdl.log"

log = logging.getLogger("ytdl")
_recent_lines: deque[str] = deque(maxlen=300)


def asset(name: str) -> Path:
    return APP_ROOT / "pic" / name


def downloads_dir() -> Path:
    if os.name == "nt":
        try:
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
            return Path(os.path.expandvars(str(value)))
        except OSError:
            pass
    return Path.home() / "Downloads"


class _RecentHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        _recent_lines.append(self.format(record))


def setup_logging() -> None:
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    try:
        USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
        log.addHandler(file_handler)
    except OSError:
        pass
    recent = _RecentHandler()
    recent.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%H:%M:%S"))
    log.addHandler(recent)


def recent_log() -> str:
    return "\n".join(_recent_lines)


def migrate_legacy_data() -> None:
    """Up to v1.0.3 the Windows build kept user files inside the program folder."""
    if os.name != "nt" or getattr(sys, "frozen", False):
        return
    for name in ("settings.json", "cookies.txt"):
        old, new = APP_ROOT / name, USER_DATA_DIR / name
        if old.is_file() and not new.exists():
            try:
                USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
                shutil.copy2(old, new)
                log.info("migrated %s to %s", name, USER_DATA_DIR)
            except OSError as exc:
                log.warning("could not migrate %s: %s", name, exc)
    (APP_ROOT / "startup.log").unlink(missing_ok=True)
