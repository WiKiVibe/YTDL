"""YTDL entry point for every platform (run.vbs, run.command and the macOS app)."""

from __future__ import annotations

import sys
from pathlib import Path

# Embedded Windows Python does not add the script folder to sys.path.
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from src.paths import LOG_PATH, log, migrate_legacy_data, setup_logging  # noqa: E402  (stdlib only)

setup_logging()
migrate_legacy_data()
log.info("YTDL starting: python=%s frozen=%s", sys.version.split()[0], getattr(sys, "frozen", False))


def _fatal(error: BaseException) -> None:
    """Startup failed before any window exists: log it and tell the user."""
    log.critical("startup failed", exc_info=error)
    message = f"YTDL could not start:\n\n{error}\n\nLog: {LOG_PATH}"
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "YTDL", 0x10)
    else:
        print(message, file=sys.stderr)
    sys.exit(1)


def _use_private_macos_flet_cache() -> None:
    """Keep the packaged macOS client separate from Flet's shared cache."""
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return
    try:
        import flet_desktop
        import flet_desktop.version

        cache_dir = Path.home() / ".flet" / "client" / f"ytdl-desktop-1.0.1-flet-{flet_desktop.version.version}"
        setattr(flet_desktop, "__get_client_storage_dir", lambda: cache_dir)
    except Exception:
        log.exception("private Flet client cache setup failed")


if __name__ == "__main__":
    _use_private_macos_flet_cache()
    try:
        import flet as ft

        from src.app import main
    except Exception as exc:
        _fatal(exc)
    ft.run(main, name="YTDL")
