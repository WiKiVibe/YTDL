"""UI language. Source strings are Traditional Chinese; EN maps them to English."""

from __future__ import annotations

import locale
import os
import subprocess
import sys
from typing import Any

EN = {
    # downloads
    "YouTube 要求登入驗證，請稍後再試或換個網路。": "YouTube asked for sign-in verification. Try again later or on another network.",
    "這部影片沒有公開，可能是私人、限定觀眾或已下架。": "This video is not public. It may be private, restricted or removed.",
    "這部影片沒有聲音，無法轉成音訊檔。": "This video has no sound, so it can't be saved as audio.",
    "抖音沒有提供這部影片（{reason}）": "Douyin does not provide this video ({reason})",
    "這是抖音圖文作品，不是影片": "This Douyin post is a photo set, not a video",
    "下載失敗：{error}": "Download failed: {error}",
    "下載中 {index}/{total}：{title}": "Downloading {index}/{total}: {title}",
    "完成：{total} 個項目": "Items completed: {total}",
    "下載已停止。": "Download stopped.",
    "串流完成，準備下一段…": "Stream complete. Preparing the next part...",
    "視訊": "Video",
    "音訊": "Audio",
    "{prefix}已下載 {downloaded}": "{prefix}Downloaded {downloaded}",
    "後處理": "Post-processing",
    "{name} 處理中...": "{name} in progress...",
    "下載完成，但找不到要轉碼的原始檔。": "Download finished, but the source file for transcoding was not found.",
    "正在轉碼成 4K H.264 MP4...": "Transcoding to 4K H.264 MP4...",
    "轉碼準備中…": "Preparing transcoding...",
    "轉碼中 {percent:5.1f}%": "Transcoding {percent:5.1f}%",
    # startup and updates
    "正在準備核心...": "Preparing download engine...",
    "正在更新核心...": "Updating download engine...",
    "就緒": "Ready",
    "必要元件載入失敗：{message}": "Required components failed to load: {message}",
    "已更新到 v{version}": "Updated to v{version}",
    "無法檢查更新，請確認網路連線。": "Couldn't check for updates. Check your network connection.",
    "已是最新版本": "You're up to date",
    "檢查中…": "Checking...",
    "有新版本 v{version}": "Version {version} is available",
    "目前版本 v{version}": "Current version {version}",
    "略過此版本": "Skip this version",
    "稍後": "Later",
    "立即更新": "Update now",
    "前往下載": "Open download page",
    "更新到 v{version}": "Updating to {version}",
    "正在下載更新…": "Downloading update...",
    "正在下載更新… {done} / {total}": "Downloading update... {done} / {total}",
    "即將關閉並重新啟動 YTDL…": "YTDL will close and restart...",
    "取消": "Cancel",
    "更新沒有完成": "Update not completed",
    "可以改到下載頁手動更新。（{error}）": "You can update manually from the download page. ({error})",
    "關閉": "Close",
    # shell
    "設定": "Settings",
    "返回": "Back",
    "WiKiVibe 官網": "WiKiVibe website",
    "支持 WiKiVibe": "Support WiKiVibe",
    "無法開啟：{message}": "Couldn't open: {message}",
    "請稍候一下": "Just a moment",
    # step 1
    "YouTube、TikTok、抖音、IG、FB 網址": "YouTube, TikTok, Douyin, IG or FB URL",
    "請先貼上網址": "Paste a URL first.",
    "核心正在準備，請稍候": "The download engine is still preparing. Please wait.",
    "正在分析網址...": "Analyzing URL...",
    "剪貼簿沒有可貼上的文字": "The clipboard does not contain text to paste.",
    "貼上": "Paste",
    "送出": "Continue",
    "正在分析：{url}": "Analyzing: {url}",
    "沒有找到可下載的影片：{detail}": "No downloadable videos found: {detail}",
    "網址不是有效的下載連結": "The URL is not a valid download link.",
    "分析完成：{count} 個項目": "Items found: {count}",
    # step 2
    "請至少選一個項目": "Select at least one item.",
    "選擇要下載的項目": "Select items to download",
    "偵測到播放清單或多個項目，先勾選你要的影片。": "Multiple videos detected. Select what you want to download.",
    "全部選取": "Select all",
    "全部取消": "Deselect all",
    "下一步": "Next",
    "影像 + 聲音": "Video + audio",
    "下載影片，保留最佳可用音訊。": "Download video with best available audio.",
    "只有聲音": "Audio only",
    "輸出 WAV、MP3 或 AAC。": "Export as WAV, MP3, or AAC.",
    # step 3
    "下載頻道主 CC 字幕（不含 YouTube 自動字幕）": "Creator-provided captions only (no auto-generated captions)",
    "懶人首選：4K 最佳畫質轉 H.264、音訊 320k AAC，輸出 MP4。": "Recommended: best available 4K quality, converted to H.264 with 320 kbps AAC in MP4.",
    "【AV1】畫質、壓縮效率高，舊設備可能無法播放。": "AV1 offers excellent quality at smaller file sizes, but may not play on older devices.",
    "【H.264】1080P，速度與大小較平衡。": "H.264 at 1080p balances speed and file size.",
    "相容性最好。": "Best compatibility.",
    "壓縮效率高。": "High compression efficiency.",
    "選擇畫質": "Video quality",
    "一般直接選 AUTO；需要指定 4K 或 HD 時再切換。": "Use AUTO for most downloads; choose 4K or HD only when needed.",
    "進階編碼選項": "Advanced codec options",
    "開始下載": "Start download",
    "不壓縮容器，檔案最大；來源仍受 YouTube 音源限制。": "Uncompressed audio with the largest file size. Quality is still limited by YouTube's source audio.",
    "相容性最好，強制目標 320k。": "Best compatibility. Targets 320 kbps.",
    "輸出為常見 m4a/AAC，強制目標 320k。": "Standard M4A/AAC output. Targets 320 kbps.",
    "選擇聲音格式": "Audio format",
    "MP3 與 AAC 會用 320k 目標輸出。": "MP3 and AAC target 320 kbps.",
    "開始轉檔": "Start conversion",
    # settings
    "儲存位置": "Output location",
    "選擇儲存資料夾": "Choose output folder",
    "目前環境無法選擇資料夾：{message}": "Unable to choose a folder in this environment: {message}",
    "選擇資料夾": "Choose folder",
    "改回下載資料夾": "Reset to Downloads",
    "一般": "General",
    "語言": "Language",
    "自動": "Auto",
    "下載與轉檔": "Downloads and conversion",
    "完成後自動開啟資料夾": "Open folder when finished",
    "轉檔後刪除原始暫存檔": "Delete temporary source after conversion",
    "優先使用 GPU 硬體加速": "Prefer GPU hardware acceleration",
    "支援 NVIDIA、Intel、AMD，不支援時自動改用 CPU": "NVIDIA, Intel and AMD supported; falls back to CPU",
    "支援 Apple VideoToolbox，不支援時自動改用 CPU": "Uses Apple VideoToolbox; falls back to CPU",
    "關於": "About",
    "檢查更新": "Check for updates",
    # progress
    "核心尚未準備完成": "The download engine is not ready yet.",
    "沒有可下載的項目": "There are no downloadable items.",
    "準備中...": "Preparing...",
    "停止": "Stop",
    "正在停止...": "Stopping...",
    "完成": "Done",
    "已完成，點中間的播放鍵可直接開啟檔案。": "Done. Click the play button to open the file.",
    "開啟檔案": "Open file",
    "開資料夾": "Open folder",
    "可以複製記錄回報問題，或再試一次。": "Copy the log to report the problem, or try again.",
    "複製記錄": "Copy log",
    "已複製記錄": "Log copied",
    "回到首頁": "Home",
}

_english = False


def tr(text: str, **values: Any) -> str:
    template = EN.get(text, text) if _english else text
    return template.format(**values) if values else template


def _system_is_chinese() -> bool:
    candidates = [os.environ.get(key, "") for key in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")]
    candidates.append(locale.getlocale()[0] or "")
    if os.name == "nt":
        import ctypes

        buffer = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buffer, len(buffer)):
            candidates.append(buffer.value)
    elif sys.platform == "darwin":
        try:
            result = subprocess.run(["defaults", "read", "-g", "AppleLocale"], capture_output=True, text=True, timeout=2)
            candidates.append(result.stdout)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return any(c.strip().lower().replace("_", "-").startswith("zh") for c in candidates)


def set_language(preference: str) -> None:
    """preference: "zh", "en" or "auto" (follow the system)."""
    global _english
    _english = preference == "en" or (preference != "zh" and not _system_is_chinese())
