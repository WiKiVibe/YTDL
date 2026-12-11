"""FFmpeg discovery, GPU encoder probing and H.264 transcoding."""

from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from .paths import APP_ROOT, log

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# (label, ffmpeg video args) per hardware encoder.
GPU_ENCODERS: dict[str, tuple[str, list[str]]] = {
    "h264_nvenc": ("NVIDIA NVENC", [
        "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr",
        "-cq", "18", "-b:v", "0", "-pix_fmt", "yuv420p", "-profile:v", "high",
    ]),
    "h264_qsv": ("Intel Quick Sync", [
        "-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "20",
        "-pix_fmt", "nv12", "-profile:v", "high",
    ]),
    "h264_amf": ("AMD AMF", [
        "-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "18",
        "-qp_p", "18", "-pix_fmt", "yuv420p", "-profile:v", "high",
    ]),
    "h264_videotoolbox": ("Apple VideoToolbox", [
        "-c:v", "h264_videotoolbox", "-q:v", "65", "-pix_fmt", "yuv420p", "-profile:v", "high",
    ]),
}
CPU_H264_ARGS = ["-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-profile:v", "high"]


class Cancelled(Exception):
    pass


def ffmpeg_candidates() -> list[str]:
    """Usable FFmpeg binaries: project bin/, bundled imageio-ffmpeg, then PATH."""
    raw: list[str | Path | None] = [APP_ROOT / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")]
    try:
        import imageio_ffmpeg

        raw.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception as exc:  # imageio raises RuntimeError when its binary is missing
        log.warning("imageio-ffmpeg unavailable: %s", exc)
    raw.append(shutil.which("ffmpeg"))

    found: list[str] = []
    for item in raw:
        if item and Path(item).is_file():
            path = str(Path(item).resolve())
            if os.path.normcase(path) not in map(os.path.normcase, found):
                found.append(path)
    return found


def _gpu_encoder_order() -> list[str]:
    if sys.platform == "darwin":
        return ["h264_videotoolbox"]
    return ["h264_nvenc", "h264_qsv", "h264_amf"]


def _probe(ffmpeg: str, video_args: list[str]) -> str:
    """Encode one black frame; returns "" on success, else a short error."""
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
        "-i", "color=c=black:s=320x240:r=30", "-frames:v", "1", *video_args, "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=10, creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    if result.returncode == 0:
        return ""
    for line in (result.stderr or "").splitlines():
        line = re.sub(r"\[[^\]]+@\s*[0-9a-fA-Fx]+\]\s*", "", line).strip()
        if line and not line.startswith("Conversion failed"):
            return line[:160]
    return f"exit code {result.returncode}"


@functools.lru_cache(maxsize=4)
def gpu_plans(candidates: tuple[str, ...]) -> tuple[list[tuple[str, str, list[str]]], str]:
    """Working (ffmpeg, label, args) GPU plans in priority order, plus the first failure."""
    plans: list[tuple[str, str, list[str]]] = []
    first_failure = ""
    for encoder in _gpu_encoder_order():
        label, args = GPU_ENCODERS[encoder]
        for ffmpeg in candidates:
            error = _probe(ffmpeg, args)
            if not error:
                plans.append((ffmpeg, label, args))
                break
            first_failure = first_failure or f"{encoder}: {error}"
    return plans, first_failure


def progress_percent(line: str, duration: float | None) -> float | None:
    """Parse one line of `ffmpeg -progress` output."""
    if not duration or "=" not in line:
        return None
    key, value = line.split("=", 1)
    try:
        if key in ("out_time_us", "out_time_ms"):  # both are microseconds in modern ffmpeg
            seconds = int(value) / 1_000_000
        elif key == "out_time":
            hours, minutes, secs = value.strip().split(":")
            seconds = int(hours) * 3600 + int(minutes) * 60 + float(secs)
        else:
            return None
    except ValueError:
        return None
    return max(0.0, min(100.0, seconds / duration * 100))


def transcode_h264(
    ffmpeg: str,
    source: Path,
    output: Path,
    video_args: list[str],
    duration: float | None,
    on_progress: Callable[[float], None],
    is_cancelled: Callable[[], bool],
) -> None:
    command = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(source),
        "-map", "0:v:0", "-map", "0:a:0?", *video_args,
        "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart",
        "-progress", "pipe:1", "-nostats", str(output),
    ]
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
    )
    tail: list[str] = []
    try:
        assert process.stdout is not None
        for raw in process.stdout:
            if is_cancelled():
                raise Cancelled()
            line = raw.strip()
            percent = progress_percent(line, duration)
            if percent is not None:
                on_progress(percent)
            elif line and "=" not in line:
                tail = (tail + [line])[-8:]
        code = process.wait()
    finally:
        if process.poll() is None:
            process.kill()
    if code != 0:
        raise RuntimeError("\n".join(tail) or f"FFmpeg exit code {code}")
