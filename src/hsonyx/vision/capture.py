"""Cross-platform screen capture powered by mss (with OpenCV-optional BGR conversion)."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from PIL import Image

from hsonyx.control.window import WindowBounds, find_hearthstone_window

logger = logging.getLogger(__name__)


class ScreenCapturer:
    """Captures the Hearthstone window (or primary monitor fallback) as a BGR numpy array."""

    def __init__(self, window_title: str = "Hearthstone") -> None:
        self.window_title = window_title
        self._mss = None
        self._warned_fallback = False

    def _ensure_mss(self):
        if self._mss is None:
            import mss

            self._mss = mss.mss()
        return self._mss

    def get_window_bounds(self) -> WindowBounds:
        bounds = find_hearthstone_window(self.window_title)
        if bounds is not None:
            return bounds
        sct = self._ensure_mss()
        mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
        if not self._warned_fallback:
            self._warned_fallback = True
            logger.warning(
                "Hearthstone window not found (is it running and focused?); "
                "using primary-monitor bounds — detection/clicks will be "
                "relative to the whole screen."
            )
        return WindowBounds(
            left=int(mon["left"]),
            top=int(mon["top"]),
            width=int(mon["width"]),
            height=int(mon["height"]),
            title="PrimaryMonitorFallback",
        )

    def grab(self, bounds: WindowBounds | None = None) -> tuple[np.ndarray, WindowBounds]:
        """Capture the target window and return (BGR image, WindowBounds)."""
        sct = self._ensure_mss()
        if bounds is None:
            bounds = self.get_window_bounds()
        region = {
            "left": bounds.left,
            "top": bounds.top,
            "width": bounds.width,
            "height": bounds.height,
        }
        raw = sct.grab(region)
        img = np.array(raw, dtype=np.uint8)
        # mss returns BGRA; drop alpha channel to obtain BGR
        return img[:, :, :3].copy(), bounds

    @staticmethod
    def save(image: np.ndarray, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        rgb = image[:, :, ::-1] if image.ndim == 3 else image
        Image.fromarray(rgb).save(str(out))
        return out
