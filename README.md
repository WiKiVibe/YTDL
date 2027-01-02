# YTDL

Desktop GUI for [yt-dlp](https://github.com/yt-dlp/yt-dlp). Paste a YouTube, TikTok, Douyin, Instagram or Facebook URL (or a YouTube playlist), choose video/audio options, and download.
以 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 為核心的桌面圖形介面。貼上 YouTube、TikTok、抖音、Instagram 或 Facebook 網址（也支援 YouTube 播放清單），選擇影音格式後即可下載。

No sign-in is needed, so only public videos can be downloaded. Private, restricted or age-limited posts are not supported.
不需要登入，因此只能下載公開影片；私人、限定觀眾或有年齡限制的貼文無法下載。

Optional channel-owner CC subtitles are supported. YouTube auto-generated captions are never downloaded by this option.
可選擇下載頻道主提供的 CC 字幕；此選項不會下載 YouTube 自動產生的字幕。

> Please only download content you have the right to save or use. You are responsible for how you use this software.
> 請只下載您有權儲存或使用的內容。您必須自行負責本軟體的使用方式。

---

## Download for Windows
## Windows 下載方式

1. Open [Releases](https://github.com/WiKiVibe/YTDL/releases) and download **YTDL-WIN.zip**.<br>
   開啟 [Releases](https://github.com/WiKiVibe/YTDL/releases)，下載 **YTDL-WIN.zip**。
2. Unzip the entire folder. Do not run files directly inside the ZIP preview window.<br>
   完整解壓縮資料夾，請勿直接在 ZIP 預覽視窗內執行檔案。
3. Run `01.Install.bat` once to create a desktop shortcut.<br>
   第一次使用時執行一次 `01.Install.bat`，建立桌面捷徑。
4. Later, launch YTDL from the desktop shortcut or `02.RUN.bat`.<br>
   之後可從桌面捷徑或 `02.RUN.bat` 啟動 YTDL。

**Requirements:** Windows 10/11 (64-bit). The Release ZIP includes its own Python runtime.
**系統需求：** Windows 10/11（64 位元）。Release ZIP 已包含獨立的 Python 執行環境。

---

## Download for macOS Apple Silicon
## macOS Apple Silicon 下載方式

1. Open [Releases](https://github.com/WiKiVibe/YTDL/releases) and download **YTDL-MAC.zip**.<br>
   開啟 [Releases](https://github.com/WiKiVibe/YTDL/releases)，下載 **YTDL-MAC.zip**。
2. Unzip it and move `YTDL.app` to Applications.<br>
   解壓縮後，將 `YTDL.app` 移到「應用程式」資料夾。
3. On first launch, Control-click `YTDL.app`, choose **Open**, and confirm **Open**.<br>
   第一次啟動時，按住 Control 點擊 `YTDL.app`，選擇「打開」，再確認「打開」。

The current macOS build is ad-hoc signed but not Apple-notarized.
目前 macOS 版本採用臨時簽署，尚未通過 Apple 公證。

Advanced source-build and troubleshooting instructions are available in [`README-macOS.md`](README-macOS.md).
進階的原始碼建置與疑難排解說明請參閱 [`README-macOS.md`](README-macOS.md)。

---

## Features
## 功能

- Video downloads: AUTO / 4K / HD, with optional H.264 or AV1.<br>
  影片下載：AUTO／4K／HD，可選擇 H.264 或 AV1。
- AUTO saves the best source quality as is, without conversion (MP4 or MKV, depending on the source). Choose 4K + H.264 to convert.<br>
  AUTO 直接儲存來源最佳畫質，不轉檔（依來源為 MP4 或 MKV）；需要轉檔時請選 4K＋H.264。
- Audio downloads: WAV / MP3 / AAC.<br>
  音訊下載：WAV／MP3／AAC。
- Optional uploader/official CC subtitles in SRT format, without YouTube auto-captions.<br>
  可選擇下載上傳者／官方提供的 SRT CC 字幕，不含 YouTube 自動字幕。
- In-app updates: when a new version is released, YTDL asks whether to update. On Windows it downloads, verifies and installs the update for you; settings are kept.<br>
  程式內更新：有新版本時會詢問是否更新。Windows 版會自動下載、驗證並安裝，設定會保留。
- yt-dlp keeps itself up to date from its official GitHub release (SHA-256 verified).<br>
  下載核心 yt-dlp 會自動從官方 GitHub Release 更新（SHA-256 驗證）。
- Settings and logs live in `%LOCALAPPDATA%\YTDL` (macOS: `~/Library/Application Support/YTDL`). Use **複製記錄** after a failed download to report problems.<br>
  設定與記錄檔存放在 `%LOCALAPPDATA%\YTDL`（macOS：`~/Library/Application Support/YTDL`）。下載失敗時可按「複製記錄」回報問題。

> Users of v1.0.5 or older need to download the ZIP manually once; in-app updates work from v1.0.6 on.<br>
> v1.0.5 以前的版本需要手動下載一次新版 ZIP；v1.0.6 起即可在程式內直接更新。

---

## Support this project
## 贊助這個專案

If YTDL saves you time, you can support WiKiVibe through the Sponsor button near the top-right area of this repository.
如果 YTDL 幫你節省了時間，可以使用本儲存庫右上方附近的 Sponsor 按鈕贊助 WiKiVibe。

You can also scan the QR code or open the [WiKiVibe support page](https://portaly.cc/WiKiVibe).
也可以掃描下方 QR Code，或直接開啟 [WiKiVibe 贊助頁面](https://portaly.cc/WiKiVibe)。

[![Support WiKiVibe QR code](pic/portaly_wikivibe.png)](https://portaly.cc/WiKiVibe)

---

## Run from source
## 從原始碼執行

Windows: install Python 3.10 or newer (the release ZIP ships 3.14), clone this repository, then:
Windows：安裝 Python 3.10 以上（Release ZIP 內建 3.14），複製本儲存庫後執行：

```powershell
py -m pip install -r requirements.txt
.\tools\install_deno.ps1
py main.py
```

macOS: see [`README-macOS.md`](README-macOS.md) for the supported Python versions.
macOS：支援的 Python 版本請參閱 [`README-macOS.md`](README-macOS.md)。

```sh
# macOS
chmod +x install.command run.command
./install.command
./run.command
```

---

## License
## 授權

YTDL is released under the MIT License. See [`LICENSE`](LICENSE).
YTDL 採用 MIT 授權，詳情請參閱 [`LICENSE`](LICENSE)。

Third-party components such as yt-dlp, Flet, imageio-ffmpeg, FFmpeg, and Deno retain their own licenses.
yt-dlp、Flet、imageio-ffmpeg、FFmpeg 與 Deno 等第三方元件，仍適用各自的授權條款。

---

## Disclaimer
## 免責聲明

This software is provided as-is. Website changes may temporarily break extractors or downloads.
本軟體依現況提供。網站改版可能暫時導致解析或下載功能失效。

The authors are not responsible for misuse or violations of platform terms by end users.
作者不對使用者的不當使用或違反平台服務條款之行為負責。
