"""Theme colours and reusable, scale-aware building blocks for the UI."""

from __future__ import annotations

import webbrowser
from typing import Any, Callable

import flet as ft

BG = "#140605"
DIALOG_BG = "#1F0C0A"
SURFACE = "0x12FFFFFF"
SURFACE_STRONG = "0x28EAF2FF"
SURFACE_SOFT = "0x0AFFFFFF"
BORDER = "0x76FFFFFF"
CARD_BORDER = "0x33FFFFFF"
DIVIDER = "0x1FFFFFFF"
TEXT = "#F9FAFB"
TEXT_SOFT = "#D4D4D8"
TEXT_MUTED = "#A1A1AA"
RED = "#F0524D"
RED_DARK = "#D73A36"
BLUE = "#60A5FA"
PILL = 999
BOLD = ft.FontWeight.BOLD

Handler = Callable[[Any], Any]


def shadow() -> ft.BoxShadow:
    return ft.BoxShadow(blur_radius=34, spread_radius=-8, color="0x66000000", offset=ft.Offset(0, 18))


class Kit:
    """Builders sized for one render; `scale` shrinks everything on small windows."""

    def __init__(self, scale: float = 1.0) -> None:
        self.scale = scale

    def sc(self, value: float) -> int:
        return max(1, round(value * self.scale))

    def text(self, value: str, size: float = 14, color: str = TEXT, **kwargs: Any) -> ft.Text:
        return ft.Text(value, size=self.sc(size), color=color, **kwargs)

    def heading(self, eyebrow: str, title: str = "", body: str = "", center: bool = False) -> ft.Column:
        controls = [self.text(eyebrow, 13, RED, weight=BOLD)]
        if title:
            controls.append(self.text(title, 22, weight=BOLD))
        if body:
            controls.append(self.text(body, 13, TEXT_MUTED))
        align = ft.CrossAxisAlignment.CENTER if center else ft.CrossAxisAlignment.START
        return ft.Column(controls, spacing=self.sc(5), horizontal_alignment=align)

    def _label(self, value: str, size: float) -> ft.Text:
        return ft.Text(value, size=self.sc(size), weight=BOLD, max_lines=1, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)

    def primary_button(
        self, value: str, on_click: Handler, width: float | None = None, height: float | None = None,
        size: float = 16, icon: Any = None, pad: tuple[float, float] = (24, 14),
    ) -> ft.FilledButton:
        return ft.FilledButton(
            content=self._label(value, size), icon=icon, on_click=on_click,
            width=self.sc(width) if width else None, height=self.sc(height) if height else None,
            style=ft.ButtonStyle(
                bgcolor=RED, color=TEXT, overlay_color=RED_DARK, shape=ft.RoundedRectangleBorder(radius=PILL),
                padding=ft.Padding.symmetric(horizontal=self.sc(pad[0]), vertical=self.sc(pad[1])),
            ),
        )

    def secondary_button(
        self, value: str, icon: Any, on_click: Handler, width: float | None = None, height: float | None = None,
        size: float = 16, pad: tuple[float, float] = (24, 14),
    ) -> ft.OutlinedButton:
        return ft.OutlinedButton(
            content=self._label(value, size), icon=icon, on_click=on_click,
            width=self.sc(width) if width else None, height=self.sc(height) if height else None,
            style=ft.ButtonStyle(
                bgcolor=SURFACE, color=TEXT, overlay_color=SURFACE_STRONG, shape=ft.RoundedRectangleBorder(radius=PILL),
                padding=ft.Padding.symmetric(horizontal=self.sc(pad[0]), vertical=self.sc(pad[1])),
            ),
        )

    def text_button(self, value: str, icon: Any, on_click: Handler, color: str = TEXT_MUTED, size: float = 14) -> ft.TextButton:
        return ft.TextButton(
            content=ft.Text(value, size=self.sc(size)), icon=icon, on_click=on_click,
            style=ft.ButtonStyle(
                color=color, shape=ft.RoundedRectangleBorder(radius=PILL),
                padding=ft.Padding.symmetric(horizontal=self.sc(16), vertical=self.sc(10)),
            ),
        )

    def option_tile(
        self, title: str, subtitle: str, icon: Any, selected: bool, on_click: Handler, width: float, badge: str = "",
    ) -> ft.Container:
        box = self.sc(38)
        leading: ft.Control = (
            self.text(badge, 12, TEXT if selected else TEXT_SOFT, weight=BOLD)
            if badge
            else ft.Icon(icon, color=TEXT if selected else TEXT_SOFT, size=self.sc(21))
        )
        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        leading, width=box, height=box, border_radius=PILL,
                        bgcolor=RED if selected else SURFACE_SOFT, alignment=ft.Alignment.CENTER,
                    ),
                    ft.Column(
                        [
                            self.text(title, 17, weight=BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                            self.text(subtitle, 12, TEXT_MUTED, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                        ],
                        spacing=self.sc(2), expand=True,
                    ),
                    ft.Icon(
                        ft.Icons.CHECK_CIRCLE if selected else ft.Icons.RADIO_BUTTON_UNCHECKED,
                        color=RED if selected else TEXT_MUTED, size=self.sc(20),
                    ),
                ],
                spacing=self.sc(10), vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=width, padding=self.sc(13), border_radius=PILL, ink=True, on_click=on_click,
            bgcolor=SURFACE_STRONG if selected else SURFACE,
            border=ft.Border.all(1.5, RED if selected else BORDER), shadow=shadow(),
        )

    # ------------------------------------------------------------ settings

    def section(self, title: str, *rows: ft.Control) -> ft.Column:
        separated: list[ft.Control] = []
        for row in rows:
            if separated:
                separated.append(ft.Container(height=1, bgcolor=DIVIDER))
            separated.append(row)
        card = ft.Container(
            ft.Column(separated, spacing=0), bgcolor=SURFACE, border=ft.Border.all(1, CARD_BORDER), border_radius=self.sc(14),
        )
        label = ft.Container(self.text(title, 12, TEXT_MUTED), padding=ft.Padding.only(left=self.sc(4)))
        return ft.Column([label, card], spacing=self.sc(6), horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def setting_row(self, title: str, trailing: ft.Control, hint: str | ft.Text = "") -> ft.Container:
        labels: list[ft.Control] = [self.text(title, 14, weight=ft.FontWeight.W_500)]
        if hint:
            labels.append(hint if isinstance(hint, ft.Text) else self.text(hint, 12, TEXT_MUTED))
        return ft.Container(
            ft.Row(
                [ft.Column(labels, spacing=self.sc(2), expand=True), trailing],
                spacing=self.sc(12), vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=self.sc(16), vertical=self.sc(12)),
        )

    def switch(self, value: bool, on_change: Handler) -> ft.Switch:
        return ft.Switch(
            value=value, on_change=on_change, scale=0.8 * self.scale,
            active_color=TEXT, active_track_color=RED,
            inactive_thumb_color=TEXT_MUTED, inactive_track_color="#3F3F46",
            track_outline_color={ft.ControlState.DEFAULT: ft.Colors.TRANSPARENT},
        )

    def segmented(self, options: list[tuple[str, str]], value: str, on_select: Callable[[str], None]) -> ft.Container:
        def segment(key: str, label: str) -> ft.Container:
            selected = key == value
            return ft.Container(
                self.text(label, 12, TEXT if selected else TEXT_SOFT),
                bgcolor=RED if selected else None, ink=True,
                padding=ft.Padding.symmetric(horizontal=self.sc(12), vertical=self.sc(5)),
                on_click=lambda _e: on_select(key),
            )

        return ft.Container(
            ft.Row([segment(key, label) for key, label in options], spacing=0, tight=True),
            border=ft.Border.all(1, CARD_BORDER), border_radius=PILL, clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )

    def link(self, content: ft.Control, url: str, tooltip: str) -> ft.Container:
        return ft.Container(
            content, tooltip=tooltip, border_radius=4, ink=True,
            padding=ft.Padding.symmetric(horizontal=self.sc(2), vertical=self.sc(2)),
            on_click=lambda _e: webbrowser.open_new_tab(url),
        )
