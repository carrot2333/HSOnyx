"""Cross-platform window management for Windows and macOS."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class WindowBounds:
    """Logical screen coordinates and dimensions for the target game window."""

    left: int
    top: int
    width: int
    height: int
    title: str = "Hearthstone"
    scale_factor: float = 1.0  # Retina / DPI multiplier

    @property
    def origin(self) -> tuple[int, int]:
        return (self.left, self.top)

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)


def enable_windows_dpi_awareness() -> None:
    """Ensure accurate physical/logical coordinate mapping on Windows High-DPI displays."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception as exc:  # pragma: no cover
            logger.debug("Could not enable Windows DPI awareness: %s", exc)


def find_hearthstone_window(title_keyword: str = "Hearthstone") -> WindowBounds | None:
    """Locate the Hearthstone client window bounds on macOS or Windows."""
    if sys.platform == "darwin":
        return _find_window_macos(title_keyword)
    if sys.platform == "win32":
        return _find_window_windows(title_keyword)
    return None


def _find_window_macos(title_keyword: str) -> WindowBounds | None:
    try:
        import Quartz

        options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        window_list = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID)
        low_kw = title_keyword.lower()
        for win in window_list:
            owner = str(win.get("kCGWindowOwnerName", "") or "")
            name = str(win.get("kCGWindowName", "") or "")
            if low_kw in owner.lower() or low_kw in name.lower():
                bounds = win.get("kCGWindowBounds", {})
                w = int(bounds.get("Width", 0))
                h = int(bounds.get("Height", 0))
                if w >= 640 and h >= 400:
                    return WindowBounds(
                        left=int(bounds.get("X", 0)),
                        top=int(bounds.get("Y", 0)),
                        width=w,
                        height=h,
                        title=name or owner,
                        scale_factor=1.0,
                    )
    except Exception as exc:  # pragma: no cover
        logger.debug("Quartz window lookup unavailable on macOS: %s", exc)
    return None


def _find_window_windows(title_keyword: str) -> WindowBounds | None:
    enable_windows_dpi_awareness()
    try:
        import pygetwindow as gw

        matches = [
            w for w in gw.getAllWindows() if title_keyword.lower() in (w.title or "").lower()
        ]
        for win in matches:
            if win.width >= 640 and win.height >= 400 and not win.isMinimized:
                return WindowBounds(
                    left=int(win.left),
                    top=int(win.top),
                    width=int(win.width),
                    height=int(win.height),
                    title=win.title,
                    scale_factor=1.0,
                )
    except Exception as exc:  # pragma: no cover
        logger.debug("pygetwindow lookup unavailable on Windows: %s", exc)
    return None


def focus_hearthstone_window(title_keyword: str = "Hearthstone") -> bool:
    """Bring the Hearthstone window to the foreground if supported."""
    if sys.platform == "darwin":
        try:
            import subprocess

            subprocess.run(
                ["osascript", "-e", f'tell application "{title_keyword}" to activate'],
                check=False,
                timeout=3,
                capture_output=True,
            )
            return True
        except Exception:  # pragma: no cover
            return False
    if sys.platform == "win32":
        try:
            import pygetwindow as gw

            for w in gw.getAllWindows():
                if title_keyword.lower() in (w.title or "").lower():
                    if w.isMinimized:
                        w.restore()
                    w.activate()
                    return True
        except Exception:  # pragma: no cover
            return False
    return False
