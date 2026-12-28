"""Resolution-independent normalized UI layout for Hearthstone (16:9 / 16:10)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class NormRect:
    """Normalized rectangle (x1, y1, x2, y2) in [0.0, 1.0] window coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    def to_pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        px1 = max(0, min(width, int(round(self.x1 * width))))
        py1 = max(0, min(height, int(round(self.y1 * height))))
        px2 = max(px1 + 1, min(width, int(round(self.x2 * width))))
        py2 = max(py1 + 1, min(height, int(round(self.y2 * height))))
        return (px1, py1, px2, py2)

    def crop(self, image: np.ndarray) -> np.ndarray:
        h, w = image.shape[:2]
        x1, y1, x2, y2 = self.to_pixels(w, h)
        return image[y1:y2, x1:x2]


class HearthstoneLayout:
    """Normalized anchor points and ROI regions for standard Hearthstone client screens."""

    # --- Navigation / Menu ---
    # First entry in the main menu ("Hearthstone" / "Traditional Hearthstone")
    MAIN_MENU_PLAY_BTN = (0.50, 0.33)
    MAIN_MENU_HEADER_ROI = NormRect(0.32, 0.14, 0.68, 0.25)

    # Deck select screen (3x3 deck grid on left side)
    # Deck Slot #1 (top-left FIRST slot — Shadow Priest MUST be placed here!)
    DECK_SLOTS: tuple[tuple[float, float], ...] = (
        (0.21, 0.27),  # Slot 1 (Shadow Priest)
        (0.35, 0.27),  # Slot 2
        (0.49, 0.27),  # Slot 3
        (0.21, 0.48),  # Slot 4
        (0.35, 0.48),  # Slot 5
        (0.49, 0.48),  # Slot 6
        (0.21, 0.69),  # Slot 7
        (0.35, 0.69),  # Slot 8
        (0.49, 0.69),  # Slot 9
    )
    DECK_PLAY_BTN = (0.74, 0.80)
    DECK_PLAY_BTN_ROI = NormRect(0.67, 0.74, 0.81, 0.86)
    DECK_SELECT_BANNER_ROI = NormRect(0.14, 0.08, 0.56, 0.18)

    # --- Match / Queuing ---
    QUEUING_CANCEL_ROI = NormRect(0.43, 0.74, 0.57, 0.84)

    # --- Mulligan ---
    MULLIGAN_CONFIRM_BTN = (0.50, 0.80)
    MULLIGAN_CONFIRM_ROI = NormRect(0.42, 0.74, 0.58, 0.85)
    MULLIGAN_BANNER_ROI = NormRect(0.33, 0.10, 0.67, 0.24)

    # --- Game Over ---
    GAME_OVER_CENTER_ROI = NormRect(0.32, 0.24, 0.68, 0.56)
    GAME_OVER_DISMISS_POS = (0.50, 0.86)

    # --- Choose One / Discover ---
    CHOOSE_BANNER_ROI = NormRect(0.34, 0.14, 0.66, 0.27)
    CHOOSE_3_POSITIONS: tuple[tuple[float, float], ...] = (
        (0.32, 0.50),
        (0.50, 0.50),
        (0.68, 0.50),
    )

    # --- In-Game Board ---
    END_TURN_BTN = (0.815, 0.46)
    END_TURN_BTN_ROI = NormRect(0.765, 0.415, 0.865, 0.505)

    # Mana counter (e.g. "3/3") bottom-right of friendly hand
    MANA_ROI = NormRect(0.64, 0.80, 0.715, 0.87)

    # Heroes & Hero Power
    FRIENDLY_HERO_POS = (0.50, 0.78)
    FRIENDLY_HERO_HP_ROI = NormRect(0.525, 0.805, 0.565, 0.865)
    FRIENDLY_WEAPON_ROI = NormRect(0.385, 0.735, 0.445, 0.845)
    HERO_POWER_POS = (0.60, 0.78)
    HERO_POWER_COST_ROI = NormRect(0.582, 0.708, 0.618, 0.755)
    HERO_POWER_GLOW_ROI = NormRect(0.565, 0.72, 0.635, 0.84)

    ENEMY_HERO_POS = (0.50, 0.19)
    ENEMY_HERO_HP_ROI = NormRect(0.525, 0.205, 0.565, 0.265)

    # Neutral area for canceling selection (right-click) or hovering away
    SAFE_PARK_POS = (0.12, 0.50)

    # Play-card drop point on friendly board center
    BOARD_DROP_POS = (0.50, 0.55)

    # Hover inspection preview ROI (when hovering a card in hand, Hearthstone zooms it up slightly above hand)
    HAND_HOVER_TITLE_OFFSET = (-0.085, -0.255, 0.085, -0.195)
    HAND_HOVER_TEXT_OFFSET = (-0.085, -0.185, 0.085, -0.070)
    HAND_HOVER_COST_OFFSET = (-0.095, -0.340, -0.050, -0.275)

    # Board band Y coordinates
    ENEMY_BOARD_Y = 0.39
    FRIENDLY_BOARD_Y = 0.56
    MAX_BOARD_SLOTS = 7
    BOARD_SLOT_SPACING = 0.088

    # Hand fan area
    HAND_SCAN_ROI = NormRect(0.22, 0.83, 0.74, 0.995)
    HAND_CARD_Y = 0.91

    @classmethod
    def deck_slot_pos(cls, slot_index: int = 1) -> tuple[float, float]:
        """1-indexed deck slot position (1..9). Slot 1 is top-left (Shadow Priest)."""
        clamped = max(1, min(len(cls.DECK_SLOTS), slot_index))
        return cls.DECK_SLOTS[clamped - 1]

    @classmethod
    def board_slot_positions(cls, count: int, is_friendly: bool) -> list[tuple[float, float]]:
        """Compute horizontal normalized centers for `count` entities on a side of the board."""
        if count <= 0:
            return []
        y = cls.FRIENDLY_BOARD_Y if is_friendly else cls.ENEMY_BOARD_Y
        total_w = (count - 1) * cls.BOARD_SLOT_SPACING
        start_x = 0.50 - total_w / 2.0
        return [(round(start_x + i * cls.BOARD_SLOT_SPACING, 4), y) for i in range(count)]

    @classmethod
    def hand_card_positions(cls, count: int) -> list[tuple[float, float]]:
        """Compute approximate normalized centers for `count` cards fanned in hand."""
        if count <= 0:
            return []
        if count == 1:
            return [(0.48, cls.HAND_CARD_Y)]
        # Fan narrows slightly as hand grows
        span = min(0.42, 0.058 * (count - 1))
        center_x = 0.485
        start_x = center_x - span / 2.0
        step = span / (count - 1)
        positions: list[tuple[float, float]] = []
        for i in range(count):
            t = (i / (count - 1)) * 2.0 - 1.0  # -1..1
            x = start_x + i * step
            # Slight downward arc at the edges of the hand
            y = cls.HAND_CARD_Y + 0.025 * (t * t)
            positions.append((round(x, 4), round(y, 4)))
        return positions

    @classmethod
    def mulligan_positions(cls, count: int = 3) -> list[tuple[float, float]]:
        """Normalized centers for opening mulligan cards (3 going first, 4 going second)."""
        if count == 4:
            xs = (0.28, 0.427, 0.573, 0.72)
        else:
            xs = (0.31, 0.50, 0.69)
        return [(x, 0.49) for x in xs[:count]]

    @classmethod
    def hover_rois(cls, card_pos: tuple[float, float]) -> dict[str, NormRect]:
        """Compute ROIs around a zoomed card preview when hovered at `card_pos`."""
        cx, cy = card_pos
        def _shift(offset: tuple[float, float, float, float]) -> NormRect:
            return NormRect(
                max(0.0, min(1.0, cx + offset[0])),
                max(0.0, min(1.0, cy + offset[1])),
                max(0.0, min(1.0, cx + offset[2])),
                max(0.0, min(1.0, cy + offset[3])),
            )
        return {
            "title": _shift(cls.HAND_HOVER_TITLE_OFFSET),
            "text": _shift(cls.HAND_HOVER_TEXT_OFFSET),
            "cost": _shift(cls.HAND_HOVER_COST_OFFSET),
        }

    @staticmethod
    def norm_to_screen(
        norm_pos: tuple[float, float],
        window_origin: tuple[int, int],
        window_size: tuple[int, int],
    ) -> tuple[int, int]:
        """Convert normalized (0..1, 0..1) coordinates to absolute logical screen coordinates."""
        ox, oy = window_origin
        w, h = window_size
        return (int(round(ox + norm_pos[0] * w)), int(round(oy + norm_pos[1] * h)))
