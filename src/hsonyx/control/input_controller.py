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
        time.sleep(0.20)  # let the hovered UI element register before pressing
        pag.mouseDown(ax, ay, button=button)
        time.sleep(0.20)
        pag.mouseUp(ax, ay, button=button)
        logger.debug("click(%s) -> (%d,%d)", norm_pos, ax, ay)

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
        # Card pickup in the Unity client needs a real press-and-hold
        # AND a slow drag: fast flings (0.25s across the screen) were
        # observed to never lift the card (coin/Flay drags left the card
        # in hand, repeatedly), while a controlled drag (hover pause,
        # press-and-hold, slow first third then faster to target) lifts
        # it reliably (verified live: "you must specify a target"
        # appeared on pickup).
        pag = self._pag()
        logger.info("drag (%d,%d) -> (%d,%d)", sx, sy, ex, ey)
        pag.moveTo(sx, sy, duration=self.cfg.move_duration_sec)
        time.sleep(0.15)
        pag.mouseDown(sx, sy, button="left")
        time.sleep(0.30)
        # Slow first third (card attaches to cursor), then faster to the
        # target — total move ~0.6s instead of two slow 0.5s segments
        # with a midpoint pause that felt like 5-6s hand-to-board drags.
        move_total = max(0.45, self.cfg.drag_duration_sec)
        near_x = sx + int((ex - sx) * 0.3)
        near_y = sy + int((ey - sy) * 0.3)
        pag.moveTo(near_x, near_y, duration=move_total * 0.5)
        pag.moveTo(ex, ey, duration=move_total * 0.5)
        time.sleep(0.12)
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
            # 3 cards going first vs 4 going second have different layouts;
            # always using the 4-card positions clicked into the gaps
            # between cards ("won't select cards"). Infer from indices.
            count = 4 if any(i >= 3 for i in action.replace_indices) else 3
            positions = HearthstoneLayout.mulligan_positions(count)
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

        if action.action_type == ActionType.TRADE_CARD:
            # Tradeable card: drag it onto your deck pile to swap it.
            if action.source_pos is not None and action.target_pos is not None:
                self.drag(action.source_pos, action.target_pos, bounds)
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
