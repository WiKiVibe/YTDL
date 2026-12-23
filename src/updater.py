"""App self-update from GitHub Releases.

Windows portable builds can install in place: the release ZIP is downloaded
into <root>/_update, verified against GitHub's SHA-256 digest, unpacked, and
tools/apply_update.ps1 swaps the app folder after this process exits.
Everywhere else the release page is opened instead.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .core import get_json, version_tuple
from .media import Cancelled
from .paths import APP_ROOT, log
from .version import APP_VERSION, GITHUB_REPO

RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
DOWNLOAD_PREFIX = f"https://github.com/{GITHUB_REPO}/releases/download/"
ASSET_NAMES = {"win32": "YTDL-WIN.zip", "darwin": "YTDL-MAC.zip"}


@dataclass
class Release:
    version: str
    notes: str
    page_url: str
    asset_url: str = ""
    asset_size: int = 0
    asset_sha256: str = ""


def fetch_latest() -> Release:
    data = get_json(RELEASE_API, timeout=8)
    release = Release(
        version=str(data["tag_name"]).lstrip("vV"),
        notes=str(data.get("body") or ""),
        page_url=str(data.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases/latest"),
    )
    wanted = ASSET_NAMES.get(sys.platform)
    for asset in data.get("assets") or []:
        url = str(asset.get("browser_download_url") or "")
        if asset.get("name") == wanted and url.startswith(DOWNLOAD_PREFIX):
            release.asset_url = url
            release.asset_size = int(asset.get("size") or 0)
            release.asset_sha256 = str(asset.get("digest") or "").removeprefix("sha256:")
    return release


def is_newer(version: str, than: str = APP_VERSION) -> bool:
    return version_tuple(version) > version_tuple(than)


def portable_root() -> Path | None:
    """<root> of an unzipped YTDL-WIN.zip (<root>/app is APP_ROOT), else None."""
    root = APP_ROOT.parent
    if (
        sys.platform == "win32"
        and APP_ROOT.name == "app"
        and (APP_ROOT / "python" / "pythonw.exe").is_file()
        and (root / "02.RUN.bat").is_file()
    ):
        return root
    return None


def can_install(release: Release) -> bool:
    return bool(release.asset_url and release.asset_sha256 and portable_root())


def download(release: Release, on_progress: Callable[[int, int], None], cancel: threading.Event) -> Path:
    root = portable_root()
    assert root is not None
    work = root / "_update"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    archive = work / "update.zip"
    digest = hashlib.sha256()
    done, last_report = 0, 0.0
    request = urllib.request.Request(release.asset_url, headers={"User-Agent": f"YTDL/{APP_VERSION}"})
    with urllib.request.urlopen(request, timeout=30) as response, archive.open("wb") as file:
        total = int(response.headers.get("Content-Length") or release.asset_size)
        while chunk := response.read(256 * 1024):
            if cancel.is_set():
                raise Cancelled()
            file.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if time.monotonic() - last_report > 0.2:
                last_report = time.monotonic()
                on_progress(done, total)
    on_progress(done, total)
    if digest.hexdigest() != release.asset_sha256:
        raise RuntimeError("SHA-256 mismatch")

    with zipfile.ZipFile(archive) as zf:
        zf.extractall(work)
    archive.unlink()
    if not (work / "YTDL" / "app" / "main.py").is_file():
        raise RuntimeError("unexpected update package layout")
    return work


def discard_download() -> None:
    root = portable_root()
    if root:
        shutil.rmtree(root / "_update", ignore_errors=True)


def launch_installer() -> None:
    """Start the swap script detached; the caller must exit right after."""
    root = portable_root()
    assert root is not None
    # Run a copy from %TEMP%: the original lives in the folder being replaced.
    script = Path(tempfile.gettempdir()) / "YTDL-apply-update.ps1"
    shutil.copy2(APP_ROOT / "tools" / "apply_update.ps1", script)
    command = [
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
        "-ProcessId", str(os.getpid()), "-Root", str(root),
    ]
    # CREATE_NO_WINDOW, not DETACHED_PROCESS: powershell.exe without a console never runs the script.
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    # run.vbs starts YTDL inside app\, and Windows won't rename a folder that is a process's working directory.
    cwd = script.parent
    try:
        # Leave the launcher's job object, which may kill every child when YTDL exits.
        subprocess.Popen(command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, cwd=cwd, close_fds=True)  # type: ignore[attr-defined]
    except OSError:  # the job forbids breakaway
        subprocess.Popen(command, creationflags=flags, cwd=cwd, close_fds=True)
    log.info("update installer started for %s", root)
