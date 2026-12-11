"""Initial window size and UI scale, all in logical (DPI-independent) pixels."""

from __future__ import annotations

import os
import sys

# The layout is designed for a page of this logical size; it shrinks below it.
REF_PAGE_W, REF_PAGE_H = 580, 900
WINDOW_W, WINDOW_H = 600, 960
MIN_SCALE = 0.7


def _logical_work_area() -> tuple[float, float]:
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # report physical pixels…
            rect = wintypes.RECT()
            ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88) or 96  # LOGPIXELSX
            ctypes.windll.user32.ReleaseDC(0, hdc)
            factor = dpi / 96  # …then convert them to logical ones
            return (rect.right - rect.left) / factor, (rect.bottom - rect.top) / factor
        except (OSError, AttributeError):
            return 1280, 760
    if sys.platform == "darwin":
        try:
            import ctypes

            class CGSize(ctypes.Structure):
                _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]

            class CGRect(ctypes.Structure):
                _fields_ = [("origin", CGSize), ("size", CGSize)]

            cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            cg.CGMainDisplayID.restype = ctypes.c_uint32
            cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
            cg.CGDisplayBounds.restype = CGRect
            size = cg.CGDisplayBounds(cg.CGMainDisplayID()).size
            return size.width, size.height - 90  # menu bar and Dock
        except (OSError, AttributeError):
            return 1440, 810
    return 1280, 760


def initial_window_size() -> tuple[int, int]:
    _, height = _logical_work_area()
    factor = min(1.0, (height - 40) / WINDOW_H)
    return round(WINDOW_W * factor), round(WINDOW_H * factor)


def ui_scale(page_width: float, page_height: float) -> float:
    return max(MIN_SCALE, min(1.0, page_width / REF_PAGE_W, page_height / REF_PAGE_H))
