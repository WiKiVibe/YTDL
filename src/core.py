"""Keeps the yt-dlp download engine current without pip.

The bundled yt-dlp ages quickly and YouTube changes often, so on every start we
look at the latest official yt-dlp release. If it is newer than what we have,
its zipimport build (which also carries yt_dlp_ejs) is verified against the
SHA-256 digest GitHub publishes, unpacked into USER_DATA_DIR/core/<version>,
and put first on sys.path before yt_dlp is imported.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import io
import json
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path
from types import ModuleType

from .paths import USER_DATA_DIR, log
from .version import APP_VERSION

CORE_DIR = USER_DATA_DIR / "core"
RELEASE_API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
ASSET_NAME = "yt-dlp"
PACKAGES = ("yt_dlp", "yt_dlp_ejs")


def version_tuple(text: str) -> tuple[int, ...]:
    """'v1.2.3', '2026.12.06' and '2026.12.6' all compare correctly."""
    return tuple(int(part) for part in re.findall(r"\d+", text.split("-")[0])) or (0,)


def _bundled_version() -> tuple[int, ...]:
    try:
        return version_tuple(importlib.metadata.version("yt-dlp"))
    except importlib.metadata.PackageNotFoundError:
        return (0,)


def _installed() -> list[tuple[tuple[int, ...], Path]]:
    if not CORE_DIR.is_dir():
        return []
    found = [
        (version_tuple(path.name), path)
        for path in CORE_DIR.iterdir()
        if path.is_dir() and (path / "yt_dlp" / "__init__.py").is_file()
    ]
    return sorted(found, reverse=True)


def get_json(url: str, timeout: float) -> dict:
    request = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": f"YTDL/{APP_VERSION}"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def update() -> None:
    """Download the latest yt-dlp if it is newer than anything we have."""
    release = get_json(RELEASE_API, timeout=8)
    tag = str(release["tag_name"])
    installed = _installed()
    current = max([_bundled_version()] + [version for version, _ in installed])
    if version_tuple(tag) <= current:
        log.info("yt-dlp %s is current", tag)
        return

    asset = next((a for a in release["assets"] if a["name"] == ASSET_NAME), None)
    if asset is None:
        raise RuntimeError(f"yt-dlp {tag} has no {ASSET_NAME} asset")
    expected = str(asset.get("digest") or "").removeprefix("sha256:")
    if not expected:
        raise RuntimeError("yt-dlp release has no SHA-256 digest")
    with urllib.request.urlopen(asset["browser_download_url"], timeout=30) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("yt-dlp download failed SHA-256 verification")

    target = CORE_DIR / tag
    staging = CORE_DIR / f"{tag}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [name for name in archive.namelist() if name.split("/")[0] in PACKAGES]
        archive.extractall(staging, members)
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    log.info("yt-dlp updated to %s", tag)


def load() -> ModuleType:
    """Import the newest available yt-dlp and remove older downloaded copies."""
    installed = _installed()
    if installed and installed[0][0] > _bundled_version():
        sys.path.insert(0, str(installed[0][1]))
        keep = installed[0][1]
    else:
        keep = None
    for path in CORE_DIR.glob("*") if CORE_DIR.is_dir() else []:
        if path != keep:
            shutil.rmtree(path, ignore_errors=True)
    module = importlib.import_module("yt_dlp")
    version = importlib.import_module("yt_dlp.version").__version__
    log.info("yt-dlp %s loaded from %s", version, Path(module.__file__).parent)
    return module
