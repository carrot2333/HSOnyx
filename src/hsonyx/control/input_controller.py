"""Cross-platform mouse/keyboard controller using PyAutoGUI with safety & dry-run support."""

from __future__ import annotations

import logging
import time

from hsonyx.config import ControlConfig
from hsonyx.control.window import WindowBounds
from hsonyx.models import Action, ActionType
from hsonyx.vision.layout import HearthstoneLayout

logger = logging.getLogger(__name__)


class InputController:
    """Executes high-level Hearthstone Actions against the client window."""

    def __init__(self, config: ControlConfig) -> None:
        self.cfg = config
        self._pyautogui = None

    def _pag(self):
        if self._pyautogui is None:
            import pyautogui

            pyautogui.FAILSAFE = self.cfg.failsafe
            pyautogui.PAUSE = 0.05
            self._pyautogui = pyautogui
        return self._pyautogui

    def _to_abs(self, norm_pos: tuple[float, float], bounds: WindowBounds) -> tuple[int, int]:
        return HearthstoneLayout.norm_to_screen(norm_pos, bounds.origin, bounds.size)

    def move_to(self, norm_pos: tuple[float, float], bounds: WindowBounds) -> None:
        ax, ay = self._to_abs(norm_pos, bounds)
        if self.cfg.dry_run:
            logger.debug("[DRY-RUN] move_to(%s -> %d, %d)", norm_pos, ax, ay)
            return
        self._pag().moveTo(ax, ay, duration=self.cfg.move_duration_sec)

    def click(self, norm_pos: tuple[float, float], bounds: WindowBounds, button: str = "left") -> None:
        ax, ay = self._to_abs(norm_pos, bounds)
        if self.cfg.dry_run:
            logger.info("[DRY-RUN] click(%s, %s -> %d, %d)", button, norm_pos, ax, ay)
            return
        pag = self._pag()
        pag.moveTo(ax, ay, duration=self.cfg.move_duration_sec)
        pag.click(ax, ay, button=button)

    def drag(
        self,
        start_norm: tuple[float, float],
        end_norm: tuple[float, float],
        bounds: WindowBounds,
    ) -> None:
        sx, sy = self._to_abs(start_norm, bounds)
        ex, ey = self._to_abs(end_norm, bounds)
        if self.cfg.dry_run:
            logger.info("[DRY-RUN] drag(%s -> %s | %d,%d -> %d,%d)", start_norm, end_norm, sx, sy, ex, ey)
            return
        pag = self._pag()
        pag.moveTo(sx, sy, duration=self.cfg.move_duration_sec)
        pag.mouseDown(sx, sy, button="left")
        time.sleep(0.06)
        pag.moveTo(ex, ey, duration=self.cfg.drag_duration_sec)
        time.sleep(0.06)
        pag.mouseUp(ex, ey, button="left")

    def activate_location(
        self,
        location_norm: tuple[float, float],
        friendly_minion_norm: tuple[float, float],
        bounds: WindowBounds,
    ) -> None:
        """Activate a targeted Location (e.g. Cathedral of Atonement) on a friendly minion."""
        mode = self.cfg.location_activation_mode.lower().strip()
        if mode == "click_then_click":
            logger.info("Activating location (click->click): %s -> %s", location_norm, friendly_minion_norm)
            self.click(location_norm, bounds)
            time.sleep(0.18)
            self.click(friendly_minion_norm, bounds)
        else:
            logger.info("Activating location (drag onto friendly minion): %s -> %s", location_norm, friendly_minion_norm)
            self.drag(location_norm, friendly_minion_norm, bounds)

    def park_cursor(self, bounds: WindowBounds) -> None:
        """Move cursor to a neutral corner so card hover previews never obscure OCR."""
        if self.cfg.dry_run:
            return
        ax, ay = self._to_abs(HearthstoneLayout.SAFE_PARK_POS, bounds)
        self._pag().moveTo(ax, ay, duration=0.08)

    def cancel_selection(self, bounds: WindowBounds) -> None:
        if self.cfg.dry_run:
            return
        self.click(HearthstoneLayout.SAFE_PARK_POS, bounds, button="right")

    def execute(self, action: Action, bounds: WindowBounds) -> None:
        """Dispatch a high-level Action using the configured input method."""
        logger.info("Action [%s] %s | %s", action.action_type.value, action.card_name, action.reason)

        if action.action_type == ActionType.WAIT:
            return

        if action.action_type == ActionType.SELECT_DECK_AND_PLAY:
            if action.source_pos is not None:
                self.click(action.source_pos, bounds)
                time.sleep(0.35)
            if action.target_pos is not None:
                self.click(action.target_pos, bounds)
            time.sleep(self.cfg.action_delay_sec)
            return

        if action.action_type == ActionType.DISMISS_GAME_OVER:
            if action.target_pos is not None:
                self.click(action.target_pos, bounds)
            time.sleep(0.8)
            return

        if action.action_type == ActionType.MULLIGAN_REPLACE:
            positions = HearthstoneLayout.mulligan_positions(4)
            # Note: callers pass actual option coordinates if desired; click each flagged card
            for idx in action.replace_indices:
                if 0 <= idx < len(positions):
                    self.click(positions[idx], bounds)
                    time.sleep(0.18)
            if action.target_pos is not None:
                self.click(action.target_pos, bounds)
            time.sleep(self.cfg.action_delay_sec)
            return

        if action.action_type == ActionType.CHOOSE_OPTION:
            if action.target_pos is not None:
                self.click(action.target_pos, bounds)
            time.sleep(self.cfg.action_delay_sec)
            return

        if action.action_type == ActionType.ACTIVATE_LOCATION:
            if action.source_pos is not None and action.target_pos is not None:
                self.activate_location(action.source_pos, action.target_pos, bounds)
                self.park_cursor(bounds)
            time.sleep(self.cfg.action_delay_sec)
            return

        if action.action_type == ActionType.PLAY_CARD:
            if action.source_pos is not None and action.target_pos is not None:
                self.drag(action.source_pos, action.target_pos, bounds)
                self.park_cursor(bounds)
            time.sleep(self.cfg.action_delay_sec)
            return

        if action.action_type == ActionType.ATTACK:
            if action.source_pos is not None and action.target_pos is not None:
                self.drag(action.source_pos, action.target_pos, bounds)
                self.park_cursor(bounds)
            time.sleep(self.cfg.action_delay_sec)
            return

        if action.action_type == ActionType.HERO_POWER:
            if action.source_pos is not None and action.target_pos is not None:
                self.click(action.source_pos, bounds)
                time.sleep(0.18)
                self.click(action.target_pos, bounds)
                self.park_cursor(bounds)
            time.sleep(self.cfg.action_delay_sec)
            return

        if action.action_type == ActionType.END_TURN:
            if action.target_pos is not None:
                self.click(action.target_pos, bounds)
                self.park_cursor(bounds)
            time.sleep(self.cfg.action_delay_sec)
            return
