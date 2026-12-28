"""Detect the current Hearthstone GamePhase using color heuristics + OCR keywords."""

from __future__ import annotations

import numpy as np

from hsonyx.models import GamePhase
from hsonyx.ocr.engine import OCREngine
from hsonyx.vision.layout import HearthstoneLayout

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]


def bgr_to_hsv_ocv(image: np.ndarray) -> np.ndarray:
    """Convert BGR uint8 image to OpenCV-scale HSV (H: 0..179, S: 0..255, V: 0..255)."""
    if cv2 is not None:
        return cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    bgr = image.astype(np.float32) / 255.0
    b, g, r = bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nz = delta > 1e-6
    mr = nz & (cmax == r)
    mg = nz & (cmax == g)
    mb = nz & (cmax == b)
    h[mr] = (60.0 * ((g[mr] - b[mr]) / delta[mr]) + 360.0) % 360.0
    h[mg] = (60.0 * ((b[mg] - r[mg]) / delta[mg]) + 120.0) % 360.0
    h[mb] = (60.0 * ((r[mb] - g[mb]) / delta[mb]) + 240.0) % 360.0

    s = np.zeros_like(cmax)
    nz_v = cmax > 1e-6
    s[nz_v] = delta[nz_v] / cmax[nz_v]

    out = np.empty_like(image, dtype=np.uint8)
    out[:, :, 0] = np.clip(h / 2.0, 0, 179).astype(np.uint8)
    out[:, :, 1] = np.clip(s * 255.0, 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(cmax * 255.0, 0, 255).astype(np.uint8)
    return out


def hsv_ratio(crop: np.ndarray, lower: tuple[int, int, int], upper: tuple[int, int, int]) -> float:
    """Fraction of pixels within an HSV color range."""
    if crop.size == 0:
        return 0.0
    hsv = bgr_to_hsv_ocv(crop)
    mask = (
        (hsv[:, :, 0] >= lower[0]) & (hsv[:, :, 0] <= upper[0])
        & (hsv[:, :, 1] >= lower[1]) & (hsv[:, :, 1] <= upper[1])
        & (hsv[:, :, 2] >= lower[2]) & (hsv[:, :, 2] <= upper[2])
    )
    return float(np.count_nonzero(mask)) / float(mask.size)


class PhaseDetector:
    """Classifies Hearthstone screen frames into GamePhase states."""

    def __init__(self, ocr: OCREngine) -> None:
        self.ocr = ocr

    def detect(self, frame: np.ndarray) -> GamePhase:
        if frame.size == 0:
            return GamePhase.UNKNOWN

        # 1. Check Game Over banner (Victory / Defeat / 勝利 / 戰敗 / 胜利 / 战败)
        go_crop = HearthstoneLayout.GAME_OVER_CENTER_ROI.crop(frame)
        go_text, _ = self.ocr.read_joined(go_crop, min_confidence=0.45)
        go_low = go_text.lower()
        if any(
            kw in go_low or kw in go_text
            for kw in ("victory", "defeat", "勝利", "戰敗", "胜利", "战败", "tie game", "平手")
        ):
            return GamePhase.GAME_OVER

        # 2. Check active match End Turn button color
        end_turn_crop = HearthstoneLayout.END_TURN_BTN_ROI.crop(frame)
        green_ratio = hsv_ratio(end_turn_crop, (35, 90, 90), (85, 255, 255))
        yellow_ratio = hsv_ratio(end_turn_crop, (16, 110, 130), (35, 255, 255))
        if green_ratio > 0.16 or yellow_ratio > 0.22:
            choose_text, _ = self.ocr.read_joined(HearthstoneLayout.CHOOSE_BANNER_ROI.crop(frame))
            if any(
                kw in choose_text.lower() or kw in choose_text
                for kw in ("choose one", "discover", "choose", "發現", "发现", "選擇", "选择")
            ):
                return GamePhase.CHOOSE_ONE
            return GamePhase.PLAYER_TURN

        # 3. Check Mulligan screen ("Confirm" / "確認" / "确认")
        mull_btn_crop = HearthstoneLayout.MULLIGAN_CONFIRM_ROI.crop(frame)
        mull_text, _ = self.ocr.read_joined(mull_btn_crop, min_confidence=0.4)
        mull_banner, _ = self.ocr.read_joined(HearthstoneLayout.MULLIGAN_BANNER_ROI.crop(frame), min_confidence=0.4)
        if any(
            kw in mull_text.lower() or kw in mull_text
            for kw in ("confirm", "確認", "确认")
        ) or any(
            kw in mull_banner.lower() or kw in mull_banner
            for kw in ("starting hand", "起始手牌", "手牌交換", "替换手牌")
        ):
            return GamePhase.MULLIGAN

        # 4. Check Queuing spinner ("Cancel" / "取消")
        cancel_text, _ = self.ocr.read_joined(HearthstoneLayout.QUEUING_CANCEL_ROI.crop(frame), min_confidence=0.4)
        if any(kw in cancel_text.lower() or kw in cancel_text for kw in ("cancel", "取消")):
            return GamePhase.QUEUING

        # 5. Check Deck Select screen (blue Play button bottom-right)
        play_crop = HearthstoneLayout.DECK_PLAY_BTN_ROI.crop(frame)
        blue_ratio = hsv_ratio(play_crop, (95, 90, 90), (130, 255, 255))
        play_text, _ = self.ocr.read_joined(play_crop, min_confidence=0.35)
        if (blue_ratio > 0.14) or any(
            kw in play_text.lower() or kw in play_text for kw in ("play", "開始", "开始", "對戰", "对战")
        ):
            menu_text, _ = self.ocr.read_joined(HearthstoneLayout.MAIN_MENU_HEADER_ROI.crop(frame), min_confidence=0.4)
            if any(
                kw in menu_text.lower() or kw in menu_text
                for kw in ("hearthstone", "爐石戰記", "炉石传说")
            ) and blue_ratio <= 0.14:
                return GamePhase.MAIN_MENU
            return GamePhase.DECK_SELECT

        # 6. Check main menu
        menu_text, _ = self.ocr.read_joined(HearthstoneLayout.MAIN_MENU_HEADER_ROI.crop(frame), min_confidence=0.4)
        if any(
            kw in menu_text.lower() or kw in menu_text
            for kw in ("hearthstone", "爐石戰記", "炉石传说", "battlegrounds")
        ):
            return GamePhase.MAIN_MENU

        # 7. Check enemy turn (muted/brown End Turn button visible on board)
        et_text, _ = self.ocr.read_joined(end_turn_crop, min_confidence=0.35)
        if any(
            kw in et_text.lower() or kw in et_text
            for kw in ("enemy turn", "敵方回合", "对手回合", "對手回合")
        ):
            return GamePhase.OPPONENT_TURN

        sat_mean = float(np.mean(bgr_to_hsv_ocv(end_turn_crop)[:, :, 1])) if end_turn_crop.size else 0.0
        if sat_mean > 35:
            return GamePhase.OPPONENT_TURN

        return GamePhase.UNKNOWN
