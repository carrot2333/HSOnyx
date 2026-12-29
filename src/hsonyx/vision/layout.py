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
    # Measured on the real deck-select screen: Slot #1 centre ≈(0.215,0.275),
    # the blue circular 開始 Play button centre ≈(0.745,0.825).
    DECK_PLAY_BTN = (0.745, 0.825)
    DECK_PLAY_BTN_ROI = NormRect(0.70, 0.78, 0.79, 0.87)
    DECK_SELECT_BANNER_ROI = NormRect(0.14, 0.08, 0.56, 0.18)

    # --- Match / Queuing ---
    QUEUING_CANCEL_ROI = NormRect(0.43, 0.74, 0.57, 0.84)
    # "尋找對手" banner at the top of the queue screen (measured
    # x≈0.39-0.61, y≈0.155-0.20); the grey Cancel button label OCRs poorly.
    QUEUING_BANNER_ROI = NormRect(0.38, 0.14, 0.62, 0.22)
    # Saturated red queue reels at screen centre (fast colour pre-check
    # before spending OCR calls on the queue screen).
    QUEUE_RED_ROI = NormRect(0.38, 0.25, 0.62, 0.68)

    # --- Mulligan ---
    MULLIGAN_CONFIRM_BTN = (0.50, 0.80)
    MULLIGAN_CONFIRM_ROI = NormRect(0.42, 0.74, 0.58, 0.85)
    MULLIGAN_BANNER_ROI = NormRect(0.33, 0.10, 0.67, 0.24)

    # --- Game Over ---
    GAME_OVER_CENTER_ROI = NormRect(0.32, 0.24, 0.68, 0.56)
    # Tight crop around the victory/defeat banner text (much faster OCR
    # than the full center ROI; the banner word is huge and centred).
    GAME_OVER_TEXT_ROI = NormRect(0.38, 0.31, 0.62, 0.47)
    # Defeat banner word (落敗！) sits lower, y≈0.55-0.62 — below the tight ROI.
    GAME_OVER_DEFEAT_ROI = NormRect(0.36, 0.50, 0.64, 0.68)
    # Rank ribbon on the post-game shield screen (白金 8 / 黃金 / 鑽石…).
    GAME_OVER_RANK_ROI = NormRect(0.36, 0.68, 0.64, 0.81)
    # Combined defeat-banner + rank-ribbon crop: ONE OCR call covers both.
    GAME_OVER_BANNER_ROI = NormRect(0.36, 0.50, 0.64, 0.81)
    GAME_OVER_DISMISS_POS = (0.50, 0.86)
    # Post-game "Click to continue" prompt at the bottom centre (the
    # greyed-out board screen before the victory/defeat banner). Without
    # this the detector returns UNKNOWN here and the bot waits forever
    # instead of dismissing the screen and requeueing.
    GAME_OVER_CONTINUE_ROI = NormRect(0.35, 0.88, 0.65, 0.96)

    # --- Choose One / Discover ---
    CHOOSE_BANNER_ROI = NormRect(0.34, 0.14, 0.66, 0.27)
    CHOOSE_3_POSITIONS: tuple[tuple[float, float], ...] = (
        (0.32, 0.50),
        (0.50, 0.50),
        (0.68, 0.50),
    )

    # --- In-Game Board ---
    # Measured on the real client (1512x949): the End Turn button sits at
    # the right edge, roughly x 0.805-0.895, y 0.425-0.495 — the old ROI
    # (0.765-0.865) only overlapped its left sliver, diluting the colour
    # ratios below the player-turn thresholds.
    END_TURN_BTN = (0.85, 0.46)
    END_TURN_BTN_ROI = NormRect(0.805, 0.42, 0.90, 0.50)
    END_TURN_BTN_TEXT_ROI = NormRect(0.815, 0.43, 0.895, 0.49)

    # Mana counter (e.g. "3/3") bottom-right of friendly hand
    MANA_ROI = NormRect(0.64, 0.80, 0.715, 0.87)

    # Heroes & Hero Power
    FRIENDLY_HERO_POS = (0.50, 0.78)
    FRIENDLY_HERO_HP_ROI = NormRect(0.525, 0.805, 0.565, 0.865)
    FRIENDLY_WEAPON_ROI = NormRect(0.385, 0.735, 0.445, 0.845)
    # Measured hero-power icon centre ≈(0.605, 0.73); the old 0.78 was
    # below the icon (on the board frame) and clicks missed it.
    HERO_POWER_POS = (0.605, 0.73)
    HERO_POWER_COST_ROI = NormRect(0.582, 0.708, 0.618, 0.755)
    HERO_POWER_GLOW_ROI = NormRect(0.565, 0.72, 0.635, 0.84)

    ENEMY_HERO_POS = (0.50, 0.19)
    ENEMY_HERO_HP_ROI = NormRect(0.525, 0.205, 0.565, 0.265)

    # Neutral empty margin at upper-right (above deck stack, right of End Turn).
    # Previously (0.12, 0.50) whipped the cursor across the entire board to the
    # far left right after clicking End Turn (looking backwards to the user and
    # hovering the left-side action history sidebar).
    SAFE_PARK_POS = (0.94, 0.30)

    # Play-card drop point on friendly board center
    BOARD_DROP_POS = (0.50, 0.55)

    # Friendly deck pile: the vertical card-back stack at the right edge
    # (measured ~x 0.885-0.915, y 0.535-0.66 on the real client — NOT the
    # wooden decoration at bottom-right). Tradeable cards (Snake Oil) are
    # traded by dragging them onto this stack.
    FRIENDLY_DECK_POS = (0.90, 0.60)

    # Hover-preview anchors: hovering a hand card shows the enlarged card
    # in a fixed side anchor (right side measured; left mirrored), NOT
    # floating above the hovered card. Reading the whole anchor in one
    # OCR pass yields cost gem + title + effect text together.
    PREVIEW_ANCHOR_RIGHT = NormRect(0.72, 0.30, 0.92, 0.74)
    PREVIEW_ANCHOR_LEFT = NormRect(0.08, 0.30, 0.28, 0.74)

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
    # Low strip where only card bodies live (hero portrait/mana are above
    # it) — used to measure the hand fan's total span for counting cards.
    HAND_FAN_SCAN_ROI = NormRect(0.24, 0.92, 0.76, 0.995)
    HAND_CARD_Y = 0.925
    HAND_CARD_W = 0.09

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
    def hand_card_positions(
        cls,
        count: int,
        fan_left: float | None = None,
        fan_right: float | None = None,
    ) -> list[tuple[float, float]]:
        """Hover/play points for `count` cards fanned in hand.

        Cards overlap: each card's visible strip is between its own left
        edge and the next card's left edge. Points are the centres of
        those visible strips (last card: centre of its full face), so a
        hover/drag lands on the intended card instead of the neighbour
        drawn on top of it. Measured fan with 4 cards: centres at
        x≈0.367/0.440/0.522/0.605 (step≈0.079, card width≈0.09) — the old
        0.058*step formula was far too narrow. When the measured fan
        bounds are given, spacing is derived from them.
        """
        if count <= 0:
            return []
        if count == 1:
            cx = (fan_left + fan_right) / 2.0 if fan_left is not None and fan_right is not None else 0.485
            return [(round(cx, 4), cls.HAND_CARD_Y)]
        if fan_left is not None and fan_right is not None and fan_right - fan_left >= cls.HAND_CARD_W:
            step = (fan_right - fan_left - cls.HAND_CARD_W) / (count - 1)
            step = max(0.035, min(0.11, step))
            total = cls.HAND_CARD_W + step * (count - 1)
            left0 = (fan_left + fan_right) / 2.0 - total / 2.0
        else:
            step = min(0.079, 0.47 / (count - 1))
            total = cls.HAND_CARD_W + step * (count - 1)
            left0 = 0.485 - total / 2.0
        positions: list[tuple[float, float]] = []
        for i in range(count):
            left_edge = left0 + i * step
            if i < count - 1:
                x = left_edge + step / 2.0
            else:
                x = left_edge + cls.HAND_CARD_W / 2.0
            t = (i / (count - 1)) * 2.0 - 1.0  # -1..1
            y = cls.HAND_CARD_Y + 0.012 * (t * t)
            positions.append((round(x, 4), round(y, 4)))
        return positions

    @classmethod
    def mulligan_positions(cls, count: int = 3) -> list[tuple[float, float]]:
        """Normalized centers for opening mulligan cards (3 going first, 4 going second).

        Measured on the real client: 3-card centres x≈0.30/0.505/0.71,
        cards span y≈0.285-0.635 (centre 0.46), cost gem at the card's
        top-left, name plate at y≈0.415-0.455, effect text below it.
        """
        if count == 4:
            xs = (0.28, 0.427, 0.573, 0.72)
        else:
            xs = (0.30, 0.505, 0.71)
        return [(x, 0.46) for x in xs[:count]]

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
