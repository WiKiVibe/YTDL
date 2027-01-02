"""URL analysis and the download / transcode job, independent of the UI."""

from __future__ import annotations

import os
import re
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import media
from .i18n import tr
from .media import Cancelled
from .paths import APP_ROOT, USER_DATA_DIR, log
from .settings import Settings

YTDLP_CACHE_DIR = USER_DATA_DIR / "cache" / "yt-dlp"
COOKIE_FILE = USER_DATA_DIR / "cookies.txt"  # optional, for advanced users
SUBTITLE_LANGS = ["zh-TW", "zh-Hant", "zh-Hans", "zh", "en", "en.*"]
# YouTube clients tried in order when one is hit by the "not a bot" check.
PLAYER_CLIENTS: tuple[str | None, ...] = (None, "tv", "web_safari", "mweb")


@dataclass
class VideoItem:
    title: str
    url: str
    uploader: str = ""
    duration: str = ""
    checked: bool = True


# ---------------------------------------------------------------- helpers

def parse_input_urls(text: str) -> list[str]:
    urls: list[str] = []
    for match in re.findall(r"https?://[^\s<>'\"]+", text or ""):
        url = match.rstrip(").,;，。）」』】")
        if url not in urls:
            urls.append(url)
    if urls:
        return urls
    # No scheme: let yt-dlp try each line (e.g. "youtu.be/..." or a bare video id).
    return list(dict.fromkeys(line.strip() for line in (text or "").splitlines() if line.strip()))


def format_duration(value: Any) -> str:
    try:
        seconds = int(float(value))
    except (TypeError, ValueError):
        return ""
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def format_bytes(value: float) -> str:
    size = float(value or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _entry_url(entry: dict[str, Any], fallback: str) -> str:
    url = entry.get("webpage_url") or entry.get("original_url") or entry.get("url") or fallback
    if isinstance(url, str) and re.fullmatch(r"[\w-]{11}", url):  # bare YouTube video id
        return f"https://www.youtube.com/watch?v={url}"
    return str(url)


def flatten_info(info: dict[str, Any], source_url: str) -> list[VideoItem]:
    entries = [entry for entry in info.get("entries") or [] if entry] or [info]
    return [
        VideoItem(
            title=str(entry.get("title") or entry.get("id") or source_url),
            url=_entry_url(entry, source_url),
            uploader=str(entry.get("uploader") or entry.get("channel") or ""),
            duration=format_duration(entry.get("duration")),
        )
        for entry in entries
    ]


def _is_bot_check(error: Exception) -> bool:
    text = str(error).lower()
    return "not a bot" in text or "sign in to confirm" in text or "--cookies" in text


def friendly_error(error: Exception) -> str:
    message = " ".join(str(error).split())
    if _is_bot_check(error) and "[youtube" in message:
        return tr("YouTube 要求登入驗證，請稍後再試或換個網路。")
    if _is_bot_check(error) or "available to everyone" in message:
        return tr("這部影片沒有公開，可能是私人、限定觀眾或已下架。")
    if "unable to obtain file audio codec" in message:
        return tr("這部影片沒有聲音，無法轉成音訊檔。")
    return tr("下載失敗：{error}", error=message[:180])


# ---------------------------------------------------------------- yt-dlp options

class _YtdlpLogger:
    def debug(self, msg: str) -> None:
        if not msg.startswith("[debug]"):
            log.info(msg)

    def info(self, msg: str) -> None:
        log.info(msg)

    def warning(self, msg: str) -> None:
        log.warning(msg)

    def error(self, msg: str) -> None:
        log.error(msg)


def _deno_path() -> str | None:
    bundled = APP_ROOT / "bin" / ("deno.exe" if os.name == "nt" else "deno")
    return str(bundled) if bundled.is_file() else shutil.which("deno")


def base_options() -> dict[str, Any]:
    YTDLP_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    options: dict[str, Any] = {
        "quiet": True,
        "noprogress": True,
        "logger": _YtdlpLogger(),
        "cachedir": str(YTDLP_CACHE_DIR),
        # Solves YouTube's JS challenges; yt-dlp fetches the solver script if needed.
        "remote_components": ["ejs:github"],
    }
    deno = _deno_path()
    if deno:
        options["js_runtimes"] = {"deno": {"path": deno}}
    else:
        log.warning("Deno not found; YouTube may ask for sign-in")
    if COOKIE_FILE.is_file():
        options["cookiefile"] = str(COOKIE_FILE)
    return options


def extract_info(yt_dlp: Any, options: dict[str, Any], url: str, *, download: bool) -> dict[str, Any]:
    from .douyin import DouyinShareIE  # needs the yt-dlp that core.load() selected

    error: Exception | None = None
    for client in PLAYER_CLIENTS:
        attempt = dict(options)
        if client:
            attempt["extractor_args"] = {"youtube": {"player_client": [client]}}
        try:
            with yt_dlp.YoutubeDL(attempt, auto_init=False) as ydl:
                ydl.add_info_extractor(DouyinShareIE())  # first match wins, so before the defaults
                ydl.add_default_info_extractors()
                return ydl.extract_info(url, download=download) or {}
        except Cancelled:
            raise
        except Exception as exc:
            if not _is_bot_check(exc) or "[youtube" not in str(exc):
                raise
            error = exc
            log.info("player_client=%s blocked by YouTube, trying the next one", client or "default")
    assert error is not None
    raise error


def analyze(yt_dlp: Any, url: str) -> list[VideoItem]:
    options = base_options() | {"skip_download": True, "extract_flat": "in_playlist"}
    return flatten_info(extract_info(yt_dlp, options, url, download=False), url)


def format_options(quality: str, codec: str) -> dict[str, Any]:
    vcodec = {"H264": "[vcodec~='^(avc1|h264)']", "AV1": "[vcodec^=av01]"}.get(codec)
    selector = "bestvideo*+bestaudio/best"
    if vcodec:
        selector = f"bestvideo*{vcodec}+bestaudio/best{vcodec}/best"
    options: dict[str, Any] = {"format": selector}
    # "res" is the shorter side, so vertical videos get the same quality as landscape ones.
    limit = {"4K": "res:2160", "HD": "res:1080"}.get(quality)
    if limit:
        options["format_sort"] = [limit]
    return options


def transcodes_to_h264(quality: str, codec: str) -> bool:
    """4K/H.264 is the only choice that downloads the best 4K source and transcodes it."""
    return (quality, codec) == ("4K", "H264")


def _output_path(info: dict[str, Any]) -> Path | None:
    for record in info.get("requested_downloads") or [info]:
        value = record.get("filepath") or record.get("_filename")
        if value and Path(value).is_file():
            return Path(value)
    return None


def _unique(path: Path) -> Path:
    candidate, counter = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{counter}{path.suffix}")
        counter += 1
    return candidate


# ---------------------------------------------------------------- job

@dataclass
class JobOptions:
    mode: str  # "video" | "audio"
    quality: str
    codec: str
    audio_format: str
    subtitles: bool
    output_dir: Path


class DownloadJob:
    """Runs in a worker thread. Reports through three callbacks:
    status(text), progress(percent | None, detail, stage), done(ok, message, file)."""

    def __init__(
        self,
        yt_dlp: Any,
        ffmpeg: str,
        settings: Settings,
        items: list[VideoItem],
        options: JobOptions,
        on_status: Callable[[str], None],
        on_progress: Callable[[float | None, str, str], None],
        on_done: Callable[[bool, str, Path | None], None],
    ) -> None:
        self.yt_dlp = yt_dlp
        self.ffmpeg = ffmpeg
        self.settings = settings
        self.items = items
        self.opts = options
        self.on_status = on_status
        self.on_progress = on_progress
        self.on_done = on_done
        self._cancel = threading.Event()
        self._index = 1
        self._duration: float | None = None
        self.last_file: Path | None = None

    def cancel(self) -> None:
        self._cancel.set()

    def _check_cancel(self) -> None:
        if self._cancel.is_set():
            raise Cancelled()

    def run(self) -> None:
        try:
            self.opts.output_dir.mkdir(parents=True, exist_ok=True)
            transcode = self.opts.mode == "video" and transcodes_to_h264(self.opts.quality, self.opts.codec)
            total = len(self.items)
            for index, item in enumerate(self.items, start=1):
                self._check_cancel()
                self._index = index
                self.on_status(tr("下載中 {index}/{total}：{title}", index=index, total=total, title=item.title))
                log.info("download %s (%s)", item.title, item.url)
                path = self._download(item, source_for_transcode=transcode)
                self.last_file = self._transcode(path) if transcode else path
                self.on_progress(index / total * 100, f"{index}/{total}", "download")
            self.on_done(True, tr("完成：{total} 個項目", total=total), self.last_file)
        except Cancelled:
            self.on_done(False, tr("下載已停止。"), None)
        except Exception as exc:
            log.exception("download failed")
            self.on_done(False, friendly_error(exc), None)

    # yt-dlp progress for one item; video items are weighted 90% video stream, 10% audio.
    def _progress_hook(self, data: dict[str, Any]) -> None:
        self._check_cancel()
        if data.get("status") == "finished":
            self.on_progress(None, tr("串流完成，準備下一段…"), "download")
            return
        if data.get("status") != "downloading":
            return
        fmt = data.get("info_dict") or {}
        has_video = fmt.get("vcodec") not in (None, "none")
        has_audio = fmt.get("acodec") not in (None, "none")
        if self.opts.mode == "audio" or (has_video and has_audio):
            low, high, label = 0.0, 1.0, ""
        elif has_video:
            low, high, label = 0.0, 0.9, tr("視訊") + " "
        elif has_audio:
            low, high, label = 0.9, 1.0, tr("音訊") + " "
        else:  # subtitles and other side files
            return
        done = data.get("downloaded_bytes") or 0
        size = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        if not size:
            self.on_progress(None, tr("{prefix}已下載 {downloaded}", prefix=label, downloaded=format_bytes(done)), "download")
            return
        fraction = min(1.0, done / size)
        overall = (self._index - 1 + low + (high - low) * fraction) / len(self.items) * 100
        detail = f"{label}{fraction * 100:5.1f}%  {format_bytes(done)} / {format_bytes(size)}"
        self.on_progress(overall, detail, "download")

    def _postprocessor_hook(self, data: dict[str, Any]) -> None:
        self._check_cancel()
        name = data.get("postprocessor") or tr("後處理")
        if data.get("status") == "started":
            self.on_status(tr("{name} 處理中...", name=name))

    def _download(self, item: VideoItem, *, source_for_transcode: bool) -> Path | None:
        opts = self.opts
        suffix = "_YTDL_source" if source_for_transcode else "_YTDL"
        options = base_options() | {
            "outtmpl": str(opts.output_dir / f"%(title).200s{suffix}.%(ext)s"),
            "windowsfilenames": True,
            "continuedl": True,
            "retries": 10,
            "fragment_retries": 10,
            "concurrent_fragment_downloads": 6,
            "noplaylist": True,
            "ffmpeg_location": self.ffmpeg,
            "progress_hooks": [self._progress_hook],
            "postprocessor_hooks": [self._postprocessor_hook],
        }
        postprocessors: list[dict[str, Any]] = []
        if opts.mode == "audio":
            # TikTok's separate "audio" track is the original song, not the sound of the video.
            options["format"] = "bestaudio[format_id!=audio]/best/bestaudio"
            extract: dict[str, Any] = {"key": "FFmpegExtractAudio", "preferredcodec": opts.audio_format.lower()}
            if opts.audio_format in ("MP3", "AAC"):
                extract["preferredquality"] = "320"
                options["postprocessor_args"] = ["-b:a", "320k"]
            postprocessors.append(extract)
        elif source_for_transcode:
            options |= format_options("4K", "AUTO")
            options["merge_output_format"] = "mkv"
        else:
            options |= format_options(opts.quality, opts.codec)
            if opts.codec == "H264":
                options["merge_output_format"] = "mp4"
            else:  # AUTO keeps the source codecs: MP4 when they fit in it, otherwise MKV
                options["merge_output_format"] = "mp4/mkv" if opts.quality == "AUTO" else "mkv"
        if opts.subtitles:
            log.info("downloading creator captions only (no auto-generated captions)")
            options |= {"writesubtitles": True, "writeautomaticsub": False, "subtitleslangs": SUBTITLE_LANGS}
            postprocessors.append({"key": "FFmpegSubtitlesConvertor", "format": "srt"})
        if postprocessors:
            options["postprocessors"] = postprocessors

        info = extract_info(self.yt_dlp, options, item.url, download=True)
        self._duration = float(info.get("duration") or 0) or None
        return _output_path(info)

    def _transcode(self, source: Path | None) -> Path:
        if source is None:
            raise RuntimeError(tr("下載完成，但找不到要轉碼的原始檔。"))
        output = _unique(source.with_name(source.stem.removesuffix("_source") + ".mp4"))
        self.on_status(tr("正在轉碼成 4K H.264 MP4..."))
        self.on_progress(0.0, tr("轉碼準備中…"), "transcode")

        def on_progress(percent: float) -> None:
            self.on_progress(percent, tr("轉碼中 {percent:5.1f}%", percent=percent), "transcode")

        plans, failure = media.gpu_plans(tuple(media.ffmpeg_candidates())) if self.settings.prefer_gpu else ([], "")
        for ffmpeg, label, args in plans:
            log.info("transcoding with %s", label)
            try:
                media.transcode_h264(ffmpeg, source, output, args, self._duration, on_progress, self._cancel.is_set)
                break
            except Cancelled:
                raise
            except Exception as exc:
                log.warning("%s failed, falling back: %s", label, exc)
                output.unlink(missing_ok=True)
        else:
            log.info("transcoding with CPU libx264%s", f" (GPU test failed: {failure})" if failure else "")
            media.transcode_h264(self.ffmpeg, source, output, media.CPU_H264_ARGS, self._duration, on_progress, self._cancel.is_set)

        log.info("output: %s", output)
        if self.settings.delete_temp_source:
            try:
                source.unlink()
            except OSError:
                log.warning("could not delete temporary source %s", source)
        return output
