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

        low_kw = title_keyword.lower()
        # Prefer windows on the current Space; fall back to all windows so a
        # fullscreen Hearthstone living on another Space is still found
        # (OnScreenOnly hides other-Space windows entirely).
        option_sets = (
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGWindowListOptionAll,
        )
        for options in option_sets:
            window_list = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []
            best: WindowBounds | None = None
            best_area = 0
            for win in window_list:
                owner = str(win.get("kCGWindowOwnerName", "") or "")
                name = str(win.get("kCGWindowName", "") or "")
                if low_kw not in owner.lower() and low_kw not in name.lower():
                    continue
                if int(win.get("kCGWindowLayer", 0) or 0) != 0:
                    continue
                bounds = win.get("kCGWindowBounds", {}) or {}
                w = int(bounds.get("Width", 0))
                h = int(bounds.get("Height", 0))
                if w >= 640 and h >= 400 and w * h > best_area:
                    best_area = w * h
                    best = WindowBounds(
                        left=int(bounds.get("X", 0)),
                        top=int(bounds.get("Y", 0)),
                        width=w,
                        height=h,
                        title=name or owner,
                        scale_factor=1.0,
                    )
            if best is not None:
                return best
    except Exception as exc:  # pragma: no cover
        logger.debug("Quartz window lookup unavailable on macOS: %s", exc)
    return None


def hearthstone_window_on_screen(title_keyword: str = "Hearthstone") -> bool | None:
    """True if a main Hearthstone window is on the CURRENT Space/screen
    (so a screen capture right now actually shows the game).

    On macOS fullscreen apps live on separate Spaces: when the user
    switches to another app/Space mid-game, window bounds still resolve
    (via the all-windows fallback) but captures grab the wrong Space's
    pixels — the bot then reads the chat/browser UI as UNKNOWN forever.
    Returns None when unknown (unsupported platform/Quartz unavailable);
    callers should treat None as visible and not refocus.
    """
    low_kw = title_keyword.lower()
    if sys.platform == "darwin":
        try:
            import Quartz

            options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
            window_list = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []
            for win in window_list:
                owner = str(win.get("kCGWindowOwnerName", "") or "")
                name = str(win.get("kCGWindowName", "") or "")
                if low_kw not in owner.lower() and low_kw not in name.lower():
                    continue
                if int(win.get("kCGWindowLayer", 0) or 0) != 0:
                    continue
                bounds = win.get("kCGWindowBounds", {}) or {}
                if int(bounds.get("Width", 0)) >= 640 and int(bounds.get("Height", 0)) >= 400:
                    return True
            return False
        except Exception as exc:  # pragma: no cover
            logger.debug("On-screen window check unavailable: %s", exc)
            return None
    if sys.platform == "win32":
        try:
            import pygetwindow as gw

            return any(
                low_kw in (w.title or "").lower() and not w.isMinimized
                and w.width >= 640 and w.height >= 400
                for w in gw.getAllWindows()
            )
        except Exception:  # pragma: no cover
            return None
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


def _activate_macos_app(title_keyword: str) -> bool:
    """Fast path: activate via AppKit (no osascript subprocess spawn)."""
    try:
        import Quartz
        from AppKit import NSRunningApplication

        low_kw = title_keyword.lower()
        options = Quartz.kCGWindowListOptionAll
        window_list = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []
        for win in window_list:
            owner = str(win.get("kCGWindowOwnerName", "") or "")
            name = str(win.get("kCGWindowName", "") or "")
            if low_kw not in owner.lower() and low_kw not in name.lower():
                continue
            pid = int(win.get("kCGWindowOwnerPID", 0) or 0)
            if pid <= 0:
                continue
            app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
            if app is not None:
                return bool(app.activateWithOptions_(0))
        return False
    except Exception as exc:  # pragma: no cover
        logger.debug("AppKit activate unavailable: %s", exc)
        return False


def focus_hearthstone_window(title_keyword: str = "Hearthstone") -> bool:
    """Bring the Hearthstone window to the foreground if supported."""
    if sys.platform == "darwin":
        if _activate_macos_app(title_keyword):
            return True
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


def macos_permission_hints() -> list[str]:
    """Return human-readable macOS permission warnings for the hosting app.

    Accessibility (synthetic mouse/keyboard) and Screen Recording are granted
    per hosting app (Terminal / IDE), not per Python binary. Without
    Accessibility, PyAutoGUI events are silently dropped by macOS.
    """
    if sys.platform != "darwin":
        return []
    hints: list[str] = []
    try:
        import ctypes

        app_services = ctypes.CDLL(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
        )
        app_services.AXIsProcessTrusted.restype = ctypes.c_bool
        if not app_services.AXIsProcessTrusted():
            hints.append(
                "macOS Accessibility is NOT trusted for the app hosting this process "
                "(Terminal / IDE terminal). Enable it under System Settings > Privacy & "
                "Security > Accessibility for that hosting app and/or this Python binary "
                f"({sys.executable}), then fully quit (Cmd+Q) and reopen the hosting app — "
                "without it, mouse clicks are silently ignored by macOS."
            )
    except Exception as exc:  # pragma: no cover
        logger.debug("Accessibility trust check unavailable: %s", exc)
    try:
        import Quartz

        preflight = getattr(Quartz, "CGPreflightScreenCaptureAccess", None)
        if preflight is not None and not preflight():
            hints.append(
                "macOS Screen Recording is NOT granted to the app hosting this process "
                "(Terminal / IDE terminal). Enable it under System Settings > Privacy & "
                "Security > Screen Recording for that app, then restart the app."
            )
    except Exception as exc:  # pragma: no cover
        logger.debug("Screen Recording preflight check unavailable: %s", exc)
    return hints
