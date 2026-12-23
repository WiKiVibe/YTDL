"""The Flet user interface."""

from __future__ import annotations

import asyncio
import os
import queue
import subprocess
import sys
import threading
import webbrowser
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import flet as ft

from . import core, media, screen, updater
from .downloader import DownloadJob, JobOptions, VideoItem, analyze, format_bytes, parse_input_urls
from .i18n import set_language, tr
from .media import Cancelled
from .paths import LOG_PATH, asset, downloads_dir, log, recent_log
from .settings import load_settings, save_settings
from .version import APP_VERSION, SUPPORT_URL, WEBSITE_URL
from .widgets import (
    BG, BLUE, BOLD, DIALOG_BG, RED, SURFACE, SURFACE_SOFT, TEXT, TEXT_MUTED, TEXT_SOFT, BORDER, Kit, shadow,
)


@lru_cache(maxsize=None)
def _image(name: str) -> bytes | None:
    try:
        return asset(name).read_bytes()
    except OSError:
        log.warning("missing image %s", name)
        return None


class YtdlApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.settings = load_settings()
        set_language(self.settings.language)
        self.ui = Kit()

        self.yt_dlp: Any = None
        self.ffmpeg = ""
        self.url_draft = ""
        self.urls: list[str] = []
        self.items: list[VideoItem] = []
        self.mode, self.quality, self.codec, self.audio_format = "video", "AUTO", "AUTO", "MP3"
        self.subtitles = False
        self.advanced_open = False
        self.step = "url"
        self.loading = False  # a full-page spinner covers the current step
        self.history: list[str] = []
        self.status = tr("正在準備核心...")
        self.job: DownloadJob | None = None
        self.last_file: Path | None = None
        self.pending_release: updater.Release | None = None
        self.update_note = ""

        # Controls that background work updates in place.
        self.status_text: ft.Text | None = None
        self.update_note_text: ft.Text | None = None

        # Flet event handlers run on worker threads; every UI change is funnelled
        # through call_ui() so it lands on the event loop and is flushed together.
        self._loop_thread = threading.get_ident()
        self._calls: queue.SimpleQueue[tuple[Callable[..., Any], tuple[Any, ...]]] = queue.SimpleQueue()

        self._setup_page()
        page.run_task(self._pump)
        self._announce_new_version()
        self.render("url", push=False)
        page.run_thread(self._startup)

    # ------------------------------------------------------------ plumbing

    def _setup_page(self) -> None:
        page = self.page
        page.title = "YTDL"
        page.window.icon = str(asset("YTDL_LOGO.ico" if os.name == "nt" else "YTDL_LOGO.png"))
        width, height = screen.initial_window_size()
        page.window.width, page.window.height = width, height
        page.window.min_width, page.window.min_height = int(width * 0.6), int(height * 0.6)
        page.window.alignment = ft.Alignment.CENTER
        page.padding = 0
        page.bgcolor = BG
        page.theme_mode = ft.ThemeMode.DARK
        if sys.platform == "darwin":  # packaged macOS Flutter does not pick a CJK font by itself
            page.theme = page.dark_theme = ft.Theme(font_family="PingFang TC")
        page.on_resize = self._on_resize

    def call_ui(self, fn: Callable[..., Any], *args: Any) -> None:
        if threading.get_ident() == self._loop_thread:
            fn(*args)
            self._flush()
        else:
            self._calls.put((fn, args))

    async def _pump(self) -> None:
        self._loop_thread = threading.get_ident()
        while True:
            handled = False
            while True:
                try:
                    fn, args = self._calls.get_nowait()
                except queue.Empty:
                    break
                try:
                    fn(*args)
                except Exception:
                    log.exception("UI update failed")
                handled = True
            if handled:
                self._flush()
            await asyncio.sleep(0.05)

    def _flush(self) -> None:
        try:
            self.page.update()
        except Exception:
            log.exception("page update failed")

    def toast(self, text: str) -> None:
        self.call_ui(self.page.show_dialog, ft.SnackBar(ft.Text(text)))

    def set_status(self, text: str) -> None:
        self.call_ui(self._show_status, text)

    def _show_status(self, text: str) -> None:
        self.status = text
        if self.status_text:
            self.status_text.value = text

    def _page_size(self) -> tuple[float, float]:
        return (
            float(self.page.width or self.page.window.width or screen.WINDOW_W),
            float(self.page.height or self.page.window.height or screen.WINDOW_H),
        )

    def _on_resize(self, _event: Any) -> None:
        width, height = self._page_size()
        if width < 80 or height < 80:  # macOS reports 0x0 during the first layout
            return
        if self.loading or self.step == "progress":
            return
        if abs(screen.ui_scale(width, height) - self.ui.scale) >= 0.03:
            self.render(self.step, push=False)

    def _open(self, path: Path) -> None:
        try:
            if os.name == "nt":
                os.startfile(path)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        except OSError as exc:
            self.toast(tr("無法開啟：{message}", message=exc))

    # ------------------------------------------------------------ startup and updates

    def _announce_new_version(self) -> None:
        last = self.settings.last_run_version
        if last != APP_VERSION:
            if last and updater.is_newer(APP_VERSION, last):
                self.toast(tr("已更新到 v{version}", version=APP_VERSION))
            self.settings.last_run_version = APP_VERSION
            save_settings(self.settings)

    def _startup(self) -> None:
        self.set_status(tr("正在更新核心..."))
        try:
            core.update()
        except Exception as exc:
            log.warning("yt-dlp update skipped: %s", exc)
        try:
            self.yt_dlp = core.load()
            candidates = media.ffmpeg_candidates()
            if not candidates:
                raise RuntimeError("FFmpeg not found")
            self.ffmpeg = candidates[0]
            self.set_status(tr("就緒"))
        except Exception as exc:
            log.exception("required components failed to load")
            self.set_status(tr("必要元件載入失敗：{message}", message=exc))
        self._check_updates(manual=False)

    def _check_updates(self, manual: bool) -> None:
        try:
            release = updater.fetch_latest()
        except Exception as exc:
            log.warning("update check failed: %s", exc)
            if manual:
                self.call_ui(self._set_update_note, tr("無法檢查更新，請確認網路連線。"))
            return
        if not updater.is_newer(release.version):
            log.info("YTDL %s is up to date (latest %s)", APP_VERSION, release.version)
            if manual:
                self.call_ui(self._set_update_note, tr("已是最新版本"))
            return
        if not manual and (release.version == self.settings.skipped_version or not release.asset_url):
            return
        self.call_ui(self._offer_update, release)

    def _set_update_note(self, text: str) -> None:
        self.update_note = text
        if self.update_note_text:
            self.update_note_text.value = text

    def _offer_update(self, release: updater.Release) -> None:
        self._set_update_note(tr("有新版本 v{version}", version=release.version))
        if self.job is not None:
            self.pending_release = release  # don't interrupt a download
        else:
            self._show_update_dialog(release)

    def _show_update_dialog(self, release: updater.Release) -> None:
        install = updater.can_install(release)
        dialog = ft.AlertDialog(modal=True, bgcolor=DIALOG_BG, shape=ft.RoundedRectangleBorder(radius=16))

        def close(_event: Any = None) -> None:
            self.call_ui(self.page.pop_dialog)

        def skip(_event: Any) -> None:
            self.settings.skipped_version = release.version
            save_settings(self.settings)
            close()

        def accept(_event: Any) -> None:
            if install:
                self.call_ui(self._install_update, release, dialog)
            else:
                webbrowser.open_new_tab(release.page_url)
                close()

        heading = ft.TextStyle(size=15, weight=BOLD, color=TEXT)
        notes = ft.Markdown(
            release.notes, selectable=True, extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
            md_style_sheet=ft.MarkdownStyleSheet(
                h1_text_style=heading, h2_text_style=heading, h3_text_style=heading,
                p_text_style=ft.TextStyle(size=13, color=TEXT_SOFT),
                list_bullet_text_style=ft.TextStyle(size=13, color=TEXT_SOFT),
            ),
            on_tap_link=lambda e: webbrowser.open_new_tab(str(e.data)),
        )
        dialog.title = ft.Text(tr("有新版本 v{version}", version=release.version), size=18, weight=BOLD)
        dialog.content = ft.Column(
            [
                ft.Text(tr("目前版本 v{version}", version=APP_VERSION), size=13, color=TEXT_MUTED),
                ft.Container(ft.Column([notes], scroll=ft.ScrollMode.AUTO), height=240, width=420),
            ],
            tight=True, spacing=12,
        )
        dialog.actions = [
            ft.TextButton(tr("略過此版本"), on_click=skip, style=ft.ButtonStyle(color=TEXT_MUTED)),
            ft.TextButton(tr("稍後"), on_click=close, style=ft.ButtonStyle(color=TEXT_SOFT)),
            ft.FilledButton(
                tr("立即更新") if install else tr("前往下載"), on_click=accept,
                style=ft.ButtonStyle(bgcolor=RED, color=TEXT),
            ),
        ]
        self.page.show_dialog(dialog)

    def _install_update(self, release: updater.Release, dialog: ft.AlertDialog) -> None:
        cancel = threading.Event()
        bar = ft.ProgressBar(value=0, color=RED, bgcolor=SURFACE_SOFT)
        note = ft.Text(tr("正在下載更新…"), size=13, color=TEXT_SOFT)
        dialog.title = ft.Text(tr("更新到 v{version}", version=release.version), size=18, weight=BOLD)
        dialog.content = ft.Column([note, bar], tight=True, spacing=12, width=360)
        dialog.actions = [ft.TextButton(tr("取消"), on_click=lambda _e: cancel.set(), style=ft.ButtonStyle(color=TEXT_SOFT))]

        def show_progress(done: int, total: int) -> None:
            bar.value = done / total if total else None
            note.value = tr("正在下載更新… {done} / {total}", done=format_bytes(done), total=format_bytes(total))

        def work() -> None:
            try:
                updater.download(release, lambda done, total: self.call_ui(show_progress, done, total), cancel)
                self.call_ui(setattr, note, "value", tr("即將關閉並重新啟動 YTDL…"))
                updater.launch_installer()
                self.call_ui(self._quit)
            except Cancelled:
                updater.discard_download()
                self.call_ui(self.page.pop_dialog)
            except Exception as exc:
                log.exception("app update failed")
                updater.discard_download()
                self.call_ui(self._update_failed, release, dialog, exc)

        self.page.run_thread(work)

    def _update_failed(self, release: updater.Release, dialog: ft.AlertDialog, error: Exception) -> None:
        def open_page(_event: Any) -> None:
            webbrowser.open_new_tab(release.page_url)
            self.call_ui(self.page.pop_dialog)

        dialog.title = ft.Text(tr("更新沒有完成"), size=18, weight=BOLD)
        dialog.content = ft.Text(tr("可以改到下載頁手動更新。（{error}）", error=error), size=13, color=TEXT_SOFT, width=360)
        dialog.actions = [
            ft.TextButton(tr("關閉"), on_click=lambda _e: self.call_ui(self.page.pop_dialog), style=ft.ButtonStyle(color=TEXT_SOFT)),
            ft.FilledButton(tr("前往下載"), on_click=open_page, style=ft.ButtonStyle(bgcolor=RED, color=TEXT)),
        ]

    def _quit(self) -> None:
        # Close the window; force the exit if Flet does not end the process promptly.
        timer = threading.Timer(5, os._exit, args=(0,))
        timer.daemon = True
        timer.start()
        self.page.run_task(self.page.window.close)

    # ------------------------------------------------------------ rendering

    def render(self, step: str, push: bool = True) -> None:
        self.call_ui(self._render, step, push)

    def back(self, _event: Any = None) -> None:
        self.render(self.history.pop() if self.history else "url", push=False)

    def _render(self, step: str, push: bool) -> None:
        if push and step != self.step:
            self.history.append(self.step)
        self.step = step
        self.loading = False
        self.ui = Kit(screen.ui_scale(*self._page_size()))
        try:
            body = getattr(self, f"_page_{step}")()
            self.page.controls[:] = [self._shell(body)]
        except Exception as exc:
            log.exception("render %s failed", step)
            self.page.controls[:] = [
                ft.Container(
                    ft.Column(
                        [
                            ft.Text("YTDL", size=22, weight=BOLD, color=TEXT),
                            ft.Text(str(exc), color="#FFB4B4", selectable=True),
                            ft.Text(f"Log: {LOG_PATH}", size=12, color=TEXT_MUTED, selectable=True),
                        ],
                        spacing=12,
                    ),
                    padding=24,
                )
            ]

    def _render_loading(self, message: str) -> None:
        self.loading = True
        ui = self.ui
        self.page.controls[:] = [
            self._shell(
                ft.Column(
                    [
                        ft.ProgressRing(width=ui.sc(80), height=ui.sc(80), stroke_width=ui.sc(7), color=RED),
                        ui.text(message, 18, weight=BOLD, text_align=ft.TextAlign.CENTER),
                        ui.text(tr("請稍候一下"), 13, TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=ui.sc(14),
                    expand=True,
                )
            )
        ]

    def _shell(self, content: ft.Control) -> ft.Control:
        ui = self.ui
        footer = 12
        dot = ui.text("●", footer, RED)
        if self.step == "settings":
            self.status_text = None
            bubble = _image("Bubble-tea.png")
            bubble_icon: ft.Control = (
                ft.Image(src=bubble, width=ui.sc(20), height=ui.sc(20), fit=ft.BoxFit.CONTAIN)
                if bubble
                else ft.Icon(ft.Icons.FAVORITE, size=ui.sc(18), color=RED)
            )
            left: list[ft.Control] = [dot, ui.text(f"v{APP_VERSION}", footer, TEXT_MUTED)]
            right: list[ft.Control] = [
                ui.link(ui.text("By WiKiVibe", footer, TEXT_MUTED), WEBSITE_URL, tr("WiKiVibe 官網")),
                ui.link(bubble_icon, SUPPORT_URL, tr("支持 WiKiVibe")),
            ]
        else:
            self.status_text = ui.text(self.status, footer, TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)
            left = [dot, self.status_text]
            right = [
                ft.IconButton(
                    ft.Icons.SETTINGS, icon_color=TEXT_SOFT, icon_size=ui.sc(17), tooltip=tr("設定"),
                    visible=not self.loading and self.step != "progress", on_click=lambda _e: self.render("settings"),
                )
            ]
        bottom_bar = ft.Row(
            [
                ft.Row(left, spacing=ui.sc(6), expand=True),
                ft.Row(right, spacing=ui.sc(6), vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        can_back = self.step not in ("url", "progress")
        back = ft.IconButton(ft.Icons.ARROW_BACK, icon_color=TEXT_SOFT, icon_size=ui.sc(17), tooltip=tr("返回"), on_click=self.back)

        background = _image("BG.jpg")
        layers: list[ft.Control] = [
            ft.Image(src=background, fit=ft.BoxFit.COVER, expand=True) if background else ft.Container(bgcolor=BG, expand=True),
            ft.Container(bgcolor="0x18000000", expand=True),
            ft.Container(
                ft.Stack(
                    [
                        # Reserve room so centred content never collides with the corner buttons.
                        ft.Container(
                            content, alignment=ft.Alignment.CENTER,
                            left=0, right=0, top=ui.sc(48) if can_back else 0, bottom=ui.sc(44),
                        ),
                        ft.Container(back, left=0, top=0, visible=can_back),
                        ft.Container(bottom_bar, left=0, right=0, bottom=0),
                    ],
                    fit=ft.StackFit.EXPAND, expand=True,
                ),
                padding=ft.Padding.symmetric(horizontal=ui.sc(30), vertical=ui.sc(22)),
                expand=True,
            ),
        ]
        return ft.Stack(layers, fit=ft.StackFit.EXPAND, expand=True)

    def _centered(self, group: ft.Control) -> ft.Column:
        return ft.Column(
            [group], alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True,
        )

    # ------------------------------------------------------------ step 1: URL

    def _page_url(self) -> ft.Control:
        ui = self.ui
        field = ft.TextField(
            value=self.url_draft,
            hint_text="https://www.youtube.com/watch?v=...",
            hint_style=ft.TextStyle(color=TEXT_MUTED),
            text_size=ui.sc(13),
            color="0x80F9FAFB",
            border=ft.InputBorder.NONE,
            content_padding=0,
            dense=True,
            expand=True,
            autofocus=True,
            on_change=lambda e: setattr(self, "url_draft", e.control.value or ""),
        )

        def submit(_event: Any = None) -> None:
            urls = parse_input_urls(field.value or "")
            if not urls:
                self.toast(tr("請先貼上網址"))
            elif self.yt_dlp is None:
                self.toast(tr("核心正在準備，請稍候"))
            else:
                self.urls = urls
                self.call_ui(self._render_loading, tr("正在分析網址..."))
                self.page.run_thread(self._analyze, urls)

        async def paste(_event: Any) -> None:
            text = (await ft.Clipboard().get() or "").strip()
            if not text:
                self.toast(tr("剪貼簿沒有可貼上的文字"))
                return
            field.value = self.url_draft = text
            submit()

        field.on_submit = submit
        button = dict(width=108, height=36, size=13, pad=(8, 4))
        return self._centered(
            ft.Column(
                [
                    ui.text("STEP 1", 13, RED, weight=BOLD),
                    ft.Container(
                        ft.Row([field], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        width=ui.sc(280), height=ui.sc(46), bgcolor="0x28EAF2FF",
                        border=ft.Border.all(1, "0xB8FFFFFF"), border_radius=999,
                        padding=ft.Padding.symmetric(horizontal=ui.sc(12)), shadow=shadow(),
                    ),
                    ft.Row(
                        [
                            ui.secondary_button(tr("貼上"), ft.Icons.CONTENT_PASTE, paste, **button),
                            ui.primary_button(tr("送出"), submit, icon=ft.Icons.ARROW_FORWARD, **button),
                        ],
                        spacing=ui.sc(11), alignment=ft.MainAxisAlignment.CENTER,
                    ),
                ],
                spacing=ui.sc(14), horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )

    def _analyze(self, urls: list[str]) -> None:
        items: list[VideoItem] = []
        errors: list[str] = []
        for url in urls:
            self.set_status(tr("正在分析：{url}", url=url))
            try:
                items += analyze(self.yt_dlp, url)
            except Exception as exc:
                log.warning("analysis failed for %s: %s", url, exc)
                errors.append(" ".join(str(exc).split())[:140])
        if not items:
            # Analysis can fail where the download still works; keep plain links.
            items = [VideoItem(title=url, url=url) for url in urls if url.startswith(("http://", "https://"))]
        if not items:
            self.toast(tr("沒有找到可下載的影片：{detail}", detail=errors[0] if errors else tr("網址不是有效的下載連結")))
            self.set_status(tr("就緒"))
            self.render("url", push=False)
            return
        self.items = items
        self.set_status(tr("分析完成：{count} 個項目", count=len(items)))
        self.render("select_items" if len(items) > 1 else "mode", push=False)

    # ------------------------------------------------------------ step 2

    def _page_select_items(self) -> ft.Control:
        ui = self.ui
        width = min(ui.sc(520), self._page_size()[0] - ui.sc(60))
        rows: list[ft.Control] = []
        boxes: list[ft.Checkbox] = []

        def all_checked() -> bool:
            return all(item.checked for item in self.items)

        def toggle_all_label() -> str:
            return tr("全部取消") if all_checked() else tr("全部選取")

        def sync() -> None:
            for box, item in zip(boxes, self.items):
                box.value = item.checked
            toggle_all.content.value = toggle_all_label()

        def on_toggle_all(_event: Any) -> None:
            checked = not all_checked()
            for item in self.items:
                item.checked = checked
            self.call_ui(sync)

        toggle_all = ui.text_button(toggle_all_label(), None, on_toggle_all, color=TEXT_SOFT, size=12)

        for item in self.items:
            def toggle(e: Any, item: VideoItem = item) -> None:
                item.checked = bool(e.control.value)
                self.call_ui(sync)

            boxes.append(ft.Checkbox(value=item.checked, on_change=toggle))
            meta = "  ".join(part for part in (item.duration, item.uploader) if part)
            rows.append(
                ft.Container(
                    ft.Row(
                        [
                            boxes[-1],
                            ft.Column(
                                [ui.text(item.title, 14, weight=ft.FontWeight.W_600), ui.text(meta, 11, TEXT_MUTED)],
                                spacing=2, expand=True,
                            ),
                        ]
                    ),
                    bgcolor=SURFACE, border=ft.Border.all(1, BORDER), border_radius=ui.sc(18), padding=ui.sc(10),
                )
            )

        def next_step(_event: Any) -> None:
            if any(item.checked for item in self.items):
                self.render("mode")
            else:
                self.toast(tr("請至少選一個項目"))

        return ft.Column(
            [
                ui.heading("STEP 2", tr("選擇要下載的項目"), tr("偵測到播放清單或多個項目，先勾選你要的影片。")),
                ft.Column([toggle_all, ft.ListView(rows, spacing=ui.sc(8), expand=True)], spacing=ui.sc(4), expand=True),
                ui.primary_button(tr("下一步"), next_step, icon=ft.Icons.ARROW_FORWARD),
            ],
            width=width, spacing=ui.sc(14), horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _page_mode(self) -> ft.Control:
        ui = self.ui
        width = ui.sc(420)

        def choose(mode: str) -> Callable[[Any], None]:
            def handler(_event: Any) -> None:
                self.mode = mode
                self.render("video_options" if mode == "video" else "audio_options")

            return handler

        return self._centered(
            ft.Column(
                [
                    ui.heading("STEP 2", center=True),
                    ui.option_tile(tr("影像 + 聲音"), tr("下載影片，保留最佳可用音訊。"), ft.Icons.MOVIE,
                                   self.mode == "video", choose("video"), width),
                    ui.option_tile(tr("只有聲音"), tr("輸出 WAV、MP3 或 AAC。"), ft.Icons.MUSIC_NOTE,
                                   self.mode == "audio", choose("audio"), width),
                ],
                spacing=ui.sc(12), horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )

    # ------------------------------------------------------------ step 3

    def _subtitle_checkbox(self) -> ft.Checkbox:
        def toggle(e: Any) -> None:
            self.subtitles = bool(e.control.value)

        return ft.Checkbox(
            label=tr("下載頻道主 CC 字幕（不含 YouTube 自動字幕）"), value=self.subtitles, on_change=toggle,
            label_style=ft.TextStyle(size=self.ui.sc(14)),
        )

    def _start_button(self, label: str) -> ft.Control:
        return self.ui.primary_button(label, lambda _e: self.call_ui(self._begin_download), width=420)

    def _page_video_options(self) -> ft.Control:
        ui = self.ui
        width = ui.sc(420)
        qualities = {
            "AUTO": (tr("懶人首選：4K 最佳畫質轉 H.264、音訊 320k AAC，輸出 MP4。"), ft.Icons.PLAY_ARROW, ""),
            "4K": (tr("【AV1】畫質、壓縮效率高，舊設備可能無法播放。"), ft.Icons.HIGH_QUALITY, "4K"),
            "HD": (tr("【H.264】1080P，速度與大小較平衡。"), ft.Icons.HIGH_QUALITY, ""),
        }
        codecs = {"H264": ("H.264", tr("相容性最好。")), "AV1": ("AV1", tr("壓縮效率高。"))}

        def pick(attr: str, value: str) -> Callable[[Any], None]:
            def handler(_event: Any) -> None:
                setattr(self, attr, value)
                self.render("video_options", push=False)

            return handler

        def toggle_advanced(e: Any) -> None:
            self.advanced_open = bool(e.control.value)
            self.render("video_options", push=False)

        advanced_open = self.advanced_open or self.codec != "AUTO"
        controls: list[ft.Control] = [
            ui.heading("STEP 3", tr("選擇畫質"), tr("一般直接選 AUTO；需要指定 4K 或 HD 時再切換。")),
            *[
                ui.option_tile(name, subtitle, icon, self.quality == name, pick("quality", name), width, badge)
                for name, (subtitle, icon, badge) in qualities.items()
            ],
            ft.Divider(height=ui.sc(16), color=BORDER),
            ft.Checkbox(
                label=tr("進階編碼選項"), value=advanced_open, on_change=toggle_advanced,
                label_style=ft.TextStyle(size=ui.sc(14)),
            ),
        ]
        if advanced_open:
            controls += [
                ui.option_tile(title, subtitle, ft.Icons.TUNE, self.codec == key, pick("codec", key), width)
                for key, (title, subtitle) in codecs.items()
            ]
        controls += [self._subtitle_checkbox(), self._start_button(tr("開始下載"))]
        group = ft.Column(controls, width=width, spacing=ui.sc(10), horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        if advanced_open:  # tall: scroll so the start button stays reachable
            group.scroll = ft.ScrollMode.AUTO
            group.expand = True
            return group
        return self._centered(group)

    def _page_audio_options(self) -> ft.Control:
        ui = self.ui
        width = ui.sc(420)
        formats = {
            "WAV": tr("不壓縮容器，檔案最大；來源仍受 YouTube 音源限制。"),
            "MP3": tr("相容性最好，強制目標 320k。"),
            "AAC": tr("輸出為常見 m4a/AAC，強制目標 320k。"),
        }

        def pick(value: str) -> Callable[[Any], None]:
            def handler(_event: Any) -> None:
                self.audio_format = value
                self.render("audio_options", push=False)

            return handler

        return self._centered(
            ft.Column(
                [
                    ui.heading("STEP 3", tr("選擇聲音格式"), tr("MP3 與 AAC 會用 320k 目標輸出。")),
                    *[
                        ui.option_tile(name, subtitle, ft.Icons.GRAPHIC_EQ, self.audio_format == name, pick(name), width)
                        for name, subtitle in formats.items()
                    ],
                    self._subtitle_checkbox(),
                    self._start_button(tr("開始轉檔")),
                ],
                width=width, spacing=ui.sc(10), horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )

    # ------------------------------------------------------------ settings

    def _save(self, **changes: Any) -> None:
        for key, value in changes.items():
            setattr(self.settings, key, value)
        save_settings(self.settings)

    def _page_settings(self) -> ft.Control:
        ui = self.ui
        settings = self.settings

        async def choose_folder(_event: Any) -> None:
            try:
                selected = await ft.FilePicker().get_directory_path(
                    dialog_title=tr("選擇儲存資料夾"), initial_directory=settings.output_dir
                )
            except Exception as exc:
                self.toast(tr("目前環境無法選擇資料夾：{message}", message=exc))
                return
            if selected:
                self._save(output_dir=selected)
                self.render("settings", push=False)

        def reset_folder(_event: Any) -> None:
            self._save(output_dir=str(downloads_dir()))
            self.render("settings", push=False)

        def change_language(value: str) -> None:
            self._save(language=value)
            set_language(value)
            if self.yt_dlp is not None:
                self.status = tr("就緒")
            self.render("settings", push=False)

        def toggle(key: str) -> Callable[[Any], None]:
            return lambda e: self._save(**{key: bool(e.control.value)})

        def check_updates(_event: Any) -> None:
            self.call_ui(self._set_update_note, tr("檢查中…"))
            self.page.run_thread(self._check_updates, True)

        folder = ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.FOLDER_OUTLINED, size=ui.sc(16), color=TEXT_MUTED),
                            ui.text(settings.output_dir, 13, TEXT_SOFT, max_lines=1, tooltip=settings.output_dir,
                                    overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                        ],
                        spacing=ui.sc(8),
                    ),
                    ft.Row(
                        [
                            ui.secondary_button(tr("選擇資料夾"), ft.Icons.FOLDER_OPEN, choose_folder, size=13, pad=(14, 8)),
                            ui.text_button(tr("改回下載資料夾"), None, reset_folder, size=13),
                        ],
                        spacing=ui.sc(6), wrap=True,
                    ),
                ],
                spacing=ui.sc(10),
            ),
            padding=ft.Padding.symmetric(horizontal=ui.sc(16), vertical=ui.sc(12)),
        )
        gpu_hint = (
            tr("支援 Apple VideoToolbox，不支援時自動改用 CPU")
            if sys.platform == "darwin"
            else tr("支援 NVIDIA、Intel、AMD，不支援時自動改用 CPU")
        )
        self.update_note_text = ui.text(self.update_note, 12, TEXT_MUTED)
        languages = [("auto", tr("自動")), ("zh", "中文"), ("en", "English")]

        return ft.Column(
            [
                ui.heading("SETTINGS", tr("設定"), center=True),
                ui.section(tr("儲存位置"), folder),
                ui.section(tr("一般"), ui.setting_row(tr("語言"), ui.segmented(languages, settings.language, change_language))),
                ui.section(
                    tr("下載與轉檔"),
                    ui.setting_row(tr("完成後自動開啟資料夾"), ui.switch(settings.open_folder_when_done, toggle("open_folder_when_done"))),
                    ui.setting_row(tr("轉檔後刪除原始暫存檔"), ui.switch(settings.delete_temp_source, toggle("delete_temp_source"))),
                    ui.setting_row(tr("優先使用 GPU 硬體加速"), ui.switch(settings.prefer_gpu, toggle("prefer_gpu")), gpu_hint),
                ),
                ui.section(
                    tr("關於"),
                    ui.setting_row(
                        tr("目前版本 v{version}", version=APP_VERSION),
                        ui.secondary_button(tr("檢查更新"), ft.Icons.REFRESH, check_updates, size=13, pad=(14, 8)),
                        self.update_note_text,
                    ),
                ),
            ],
            width=ui.sc(420), spacing=ui.sc(14), scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

    # ------------------------------------------------------------ download progress

    def _begin_download(self) -> None:
        if self.yt_dlp is None:
            self.toast(tr("核心尚未準備完成"))
            return
        items = [item for item in self.items if item.checked] or [VideoItem(title=url, url=url) for url in self.urls]
        if not items:
            self.toast(tr("沒有可下載的項目"))
            return
        self.last_file = None
        self._render("progress", push=True)
        self.job = DownloadJob(
            self.yt_dlp, self.ffmpeg, self.settings, items,
            JobOptions(self.mode, self.quality, self.codec, self.audio_format, self.subtitles,
                       Path(self.settings.output_dir).expanduser()),
            on_status=lambda text: self.call_ui(self._job_status, text),
            on_progress=lambda percent, detail, stage: self.call_ui(self._job_progress, percent, detail, stage),
            on_done=lambda ok, message, path: self.call_ui(self._job_done, ok, message, path),
        )
        self.page.run_thread(self.job.run)

    def _page_progress(self) -> ft.Control:
        ui = self.ui
        size = ui.sc(142)
        self.ring = ft.ProgressRing(value=0, width=size, height=size, stroke_width=ui.sc(10), color=RED, bgcolor=SURFACE_SOFT)
        self.bar = ft.ProgressBar(value=0, height=ui.sc(8), color=RED, bgcolor=SURFACE_SOFT)
        self.percent = ui.text("0%", 34, weight=BOLD)
        self.center = ft.Container(self.percent, width=size, height=size, alignment=ft.Alignment.CENTER)
        self.job_status = ui.text(self.status, 14, weight=ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER,
                                  max_lines=4, overflow=ft.TextOverflow.ELLIPSIS)
        self.detail = ui.text(tr("準備中..."), 13, TEXT_MUTED, text_align=ft.TextAlign.CENTER)
        self.actions = ft.Container(ui.text_button(tr("停止"), ft.Icons.STOP, self._cancel_download))
        return self._centered(
            ft.Column(
                [
                    ft.Container(
                        ft.Stack([self.ring, self.center], width=size, height=size),
                        padding=ui.sc(24), bgcolor=SURFACE, border=ft.Border.all(1, BORDER), border_radius=999, shadow=shadow(),
                    ),
                    self.job_status,
                    self.detail,
                    ft.Container(self.bar, width=ui.sc(320)),
                    self.actions,
                ],
                spacing=ui.sc(14), horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )

    def _cancel_download(self, _event: Any) -> None:
        if self.job:
            self.job.cancel()
            self.call_ui(self._job_status, tr("正在停止..."))

    def _job_status(self, text: str) -> None:
        self._show_status(text)
        self.job_status.value = text

    def _job_progress(self, percent: float | None, detail: str, stage: str) -> None:
        color = BLUE if stage == "transcode" else RED
        self.ring.color = self.bar.color = color
        if percent is not None:
            self.ring.value = self.bar.value = percent / 100
            self.percent.value = f"{round(percent)}%"
        self.detail.value = detail

    def _job_done(self, ok: bool, message: str, path: Path | None) -> None:
        self.job = None
        self.last_file = path
        self._show_status(message)
        ui = self.ui
        if ok:
            self._job_progress(100, tr("已完成，點中間的播放鍵可直接開啟檔案。"), "download")
            self.job_status.value = tr("完成")
            self.center.content = ft.IconButton(
                ft.Icons.PLAY_CIRCLE_FILL, icon_color=RED, icon_size=ui.sc(72), tooltip=tr("開啟檔案"),
                on_click=lambda _e: self._open(self.last_file if self.last_file and self.last_file.exists()
                                               else Path(self.settings.output_dir)),
            )
            first = ui.text_button(tr("開資料夾"), ft.Icons.FOLDER_OPEN, lambda _e: self._open(Path(self.settings.output_dir)))
            if self.settings.open_folder_when_done:
                self._open(Path(self.settings.output_dir))
        else:
            self.job_status.value = message
            self.detail.value = tr("可以複製記錄回報問題，或再試一次。")

            async def copy_log(_event: Any) -> None:
                await ft.Clipboard().set(recent_log())
                self.toast(tr("已複製記錄"))

            first = ui.text_button(tr("複製記錄"), ft.Icons.CONTENT_COPY, copy_log)
        home = ui.text_button(tr("回到首頁"), ft.Icons.HOME, self._go_home)
        self.actions.content = ft.Row([first, home], alignment=ft.MainAxisAlignment.CENTER, spacing=8, wrap=True)
        if self.pending_release:
            release, self.pending_release = self.pending_release, None
            self._show_update_dialog(release)

    def _go_home(self, _event: Any) -> None:
        self.history.clear()
        if self.yt_dlp is not None:
            self.set_status(tr("就緒"))
        self.render("url", push=False)


def main(page: ft.Page) -> None:
    YtdlApp(page)
