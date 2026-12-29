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

    def _game_over_verdict(self, frame: np.ndarray) -> bool:
        go_text, _ = self.ocr.read_joined(
            HearthstoneLayout.GAME_OVER_TEXT_ROI.crop(frame), min_confidence=0.45
        )
        go_low = go_text.lower()
        return any(
            kw in go_low or kw in go_text
            for kw in ("victory", "defeat", "勝利", "戰敗", "胜利", "战败", "敗北", "败北", "tie game", "平手")
        )

    def _is_mulligan_screen(self, frame: np.ndarray) -> bool:
        """OCR the mulligan Confirm button + banner for opening-hand keywords.

        Real client (zh-TW): button text is 確定 (not 確認) and the banner
        reads 起手的手牌 / 保留或更換卡牌 — both missed by the old keywords.
        """
        mull_text, _ = self.ocr.read_joined(
            HearthstoneLayout.MULLIGAN_CONFIRM_ROI.crop(frame), min_confidence=0.4
        )
        mull_banner, _ = self.ocr.read_joined(
            HearthstoneLayout.MULLIGAN_BANNER_ROI.crop(frame), min_confidence=0.4
        )
        return any(
            kw in mull_text.lower() or kw in mull_text
            for kw in ("confirm", "確認", "确认", "確定", "确定")
        ) or any(
            kw in mull_banner.lower() or kw in mull_banner
            for kw in (
                "starting hand", "opening hand", "mulligan", "起手的手牌", "起手牌", "起始手牌",
                "保留或更換", "保留或更换", "手牌交換", "替换手牌",
            )
        )

    def _end_banner_verdict(self, frame: np.ndarray) -> bool:
        """One OCR over the combined defeat-banner + rank-ribbon crop.

        Covers the defeat screen (落敗！ at y≈0.55-0.62) and the rank
        shield screen (白金 ribbon at y≈0.68-0.81), whose 點擊以繼續
        prompt is often covered by a hover tooltip. Combining both into
        a single OCR call keeps continue-screen dismissal to ~2 calls.
        """
        text, _ = self.ocr.read_joined(
            HearthstoneLayout.GAME_OVER_BANNER_ROI.crop(frame), min_confidence=0.4
        )
        low = text.lower()
        return any(
            kw in low or kw in text
            for kw in (
                "defeat", "落敗", "落败", "敗北", "败北", "战败", "戰敗",
                "白金", "黃金", "黄金", "鑽石", "钻石", "傳說", "传说",
                "青銅", "青铜", "白銀", "白银",
                "platinum", "diamond", "legend", "bronze", "silver", "gold",
            )
        )

    def _player_turn_or_choose(self, frame: np.ndarray) -> GamePhase:
        choose_text, _ = self.ocr.read_joined(HearthstoneLayout.CHOOSE_BANNER_ROI.crop(frame))
        if any(
            kw in choose_text.lower() or kw in choose_text
            for kw in ("choose one", "discover", "choose", "發現", "发现", "選擇", "选择")
        ):
            return GamePhase.CHOOSE_ONE
        return GamePhase.PLAYER_TURN

    def detect(self, frame: np.ndarray) -> GamePhase:
        """Classify a frame. Cheap colour heuristics run before OCR where
        possible — each RapidOCR call costs ~0.3-1s, and the previous
        OCR-everywhere ordering both misclassified in-game frames as
        DECK_SELECT (blue ice-board art tripped the Play-button heuristic)
        and took tens of seconds per step on the real client."""
        if frame.size == 0:
            return GamePhase.UNKNOWN
        # Space-transition / blank white frames: don't burn ~8 OCR calls
        # on them (measured: a white transition frame otherwise falls
        # through the entire detector).
        if float(np.mean(frame)) > 245.0 and float(np.std(frame)) < 8.0:
            return GamePhase.UNKNOWN

        # 1. Game Over banner (tight crop OCR)
        if self._game_over_verdict(frame):
            return GamePhase.GAME_OVER

        # 1b. Greyed-out end screens (defeat/rank boards are desaturated):
        # check the defeat banner + continue prompt immediately instead
        # of falling through ~8 OCR calls (measured 17s under load).
        if cv2 is not None:
            small = cv2.resize(frame, (160, 100))
        else:
            small = frame[::8, ::8]
        if small.size and float(np.mean(bgr_to_hsv_ocv(small)[:, :, 1])) < 45.0:
            if self._end_banner_verdict(frame):
                return GamePhase.GAME_OVER
            cont_text, _ = self.ocr.read_joined(
                HearthstoneLayout.GAME_OVER_CONTINUE_ROI.crop(frame), min_confidence=0.35
            )
            cont_norm = cont_text.replace(" ", "")
            if (
                "click to continue" in cont_text.lower()
                or "以繼續" in cont_norm or "以继续" in cont_norm
                or "以續" in cont_norm or "以续" in cont_norm
                or ("點" in cont_norm and "續" in cont_norm)
                or ("点" in cont_norm and "续" in cont_norm)
            ):
                return GamePhase.GAME_OVER

        # 2. End Turn button colour (cheap). Measured on the real client:
        # tight button ROI green+yellow ≈ 0.66 on your turn. The button is
        # lime — its hue straddles the green/yellow ranges, so SUM them.
        end_turn_crop = HearthstoneLayout.END_TURN_BTN_ROI.crop(frame)
        green_ratio = hsv_ratio(end_turn_crop, (35, 90, 90), (85, 255, 255))
        yellow_ratio = hsv_ratio(end_turn_crop, (16, 110, 130), (35, 255, 255))
        lime_ratio = green_ratio + yellow_ratio
        if lime_ratio > 0.38:
            # Strong your-turn signal. The tight ROI sits right of the
            # rightmost mulligan card, so card art cannot fake this —
            # safe to skip the mulligan OCRs on the fast path.
            return self._player_turn_or_choose(frame)

        # 3. Mulligan pre-check (cheap colour): the glowing blue 確定
        # button fills the confirm ROI on the mulligan screen (measured
        # blue ratio 0.48 vs 0.15 on a player-turn frame). Only then run
        # the mulligan OCRs. NOTE: the End Turn button is PRESENT but
        # greyed-out behind the mulligan cards (lime ≈ 0.0 measured), so
        # its readable 結束回合 text must NOT be taken as player turn —
        # that was why the bot never selected cards at the opening hand.
        confirm_blue = hsv_ratio(
            HearthstoneLayout.MULLIGAN_CONFIRM_ROI.crop(frame), (95, 90, 90), (130, 255, 255)
        )
        if confirm_blue > 0.25 and self._is_mulligan_screen(frame):
            return GamePhase.MULLIGAN

        # 4. Deck-select fast path: OCR the Play-button ROI for 開始.
        # (The button is a dark-blue circle — measured blue ratio only
        # ~0.28 even tight-cropped, too close to in-game art ~0.15-0.25
        # for a colour threshold; its text reads at 0.90 confidence.)
        # One call here makes start→select-deck→Play ~2 OCR calls total
        # instead of a fallthrough of ~6.
        deck_text, _ = self.ocr.read_joined(
            HearthstoneLayout.DECK_PLAY_BTN_ROI.crop(frame), min_confidence=0.35
        )
        if any(
            kw in deck_text.lower() or kw in deck_text
            for kw in ("開始", "开始", "對戰", "对战", "play")
        ):
            return GamePhase.DECK_SELECT

        # 5. Queue fast path: saturated red reels at centre + banner text.
        # Makes script-start → queue detection ~3 OCR calls instead of a
        # ~8-call fallthrough per poll (which delayed mulligan detection
        # by tens of seconds under load).
        queue_crop = HearthstoneLayout.QUEUE_RED_ROI.crop(frame)
        if queue_crop.size:
            q_hsv = bgr_to_hsv_ocv(queue_crop)
            red_mask = (
                ((q_hsv[:, :, 0] <= 10) | (q_hsv[:, :, 0] >= 170))
                & (q_hsv[:, :, 1] > 140)
                & (q_hsv[:, :, 2] > 70)
            )
            if float(np.mean(red_mask)) > 0.25:
                queue_banner, _ = self.ocr.read_joined(
                    HearthstoneLayout.QUEUING_BANNER_ROI.crop(frame), min_confidence=0.4
                )
                if any(
                    kw in queue_banner.lower() or kw in queue_banner
                    # OCR measured reading 找對手 (drops the 尋 glyph)
                    for kw in ("finding opponent", "looking for opponent", "searching", "尋找對手", "寻找对手", "搜尋對手", "搜索对手", "找對手", "找对手")
                ):
                    return GamePhase.QUEUING

        # 6. End Turn button text. 敵方回合 is definitive for opponent
        # turn; 結束回合 only counts as YOUR turn when the button is at
        # least somewhat lime (active), not the greyed mulligan button.
        btn_text, _ = self.ocr.read_joined(
            HearthstoneLayout.END_TURN_BTN_TEXT_ROI.crop(frame), min_confidence=0.35
        )
        btn_low = btn_text.lower()
        if any(
            kw in btn_low or kw in btn_text
            for kw in ("enemy turn", "敵方回合", "敌方回合", "对手回合", "對手回合", "对方回合")
        ):
            return GamePhase.OPPONENT_TURN
        if lime_ratio > 0.15 and any(
            kw in btn_low or kw in btn_text for kw in ("end turn", "結束回合", "结束回合")
        ):
            return self._player_turn_or_choose(frame)
        # Tolerant fallbacks: OCR often drops the first glyph (measured:
        # 敵方回合 -> 方回合). A bare 回合 with a grey (inactive) button
        # is the opponent's button; with a lime button it is ours — but
        # the mulligan blue-gate above already ran, so this cannot steal
        # the mulligan screen.
        if "方回合" in btn_text:
            return GamePhase.OPPONENT_TURN
        if "回合" in btn_text:
            return self._player_turn_or_choose(frame) if lime_ratio > 0.15 else GamePhase.OPPONENT_TURN

        # 7. Mulligan OCRs (unconditional fallback when the blue pre-check
        # missed, e.g. confirm button dimmed on another skin).
        if self._is_mulligan_screen(frame):
            return GamePhase.MULLIGAN

        # 8. Moderate End Turn colour.
        if lime_ratio > 0.28:
            return self._player_turn_or_choose(frame)

        # 9. Queuing spinner ("Cancel" / "取消", or the 尋找對手 banner —
        # the saturated queue art otherwise falls through to the
        # opponent-turn saturation fallback below)
        cancel_text, _ = self.ocr.read_joined(
            HearthstoneLayout.QUEUING_CANCEL_ROI.crop(frame), min_confidence=0.4
        )
        if any(kw in cancel_text.lower() or kw in cancel_text for kw in ("cancel", "取消")):
            return GamePhase.QUEUING
        queue_banner, _ = self.ocr.read_joined(
            HearthstoneLayout.QUEUING_BANNER_ROI.crop(frame), min_confidence=0.4
        )
        if any(
            kw in queue_banner.lower() or kw in queue_banner
            for kw in ("finding opponent", "looking for opponent", "searching", "尋找對手", "寻找对手", "搜尋對手", "搜索对手", "找對手", "找对手")
        ):
            return GamePhase.QUEUING

        # 10. Deck Select screen (text fallback). The blue Play button fills its ROI on the
        # real deck-select screen; in-game ice-board art only reaches
        # ~0.15, so require a strong blue ratio or the button text.
        play_crop = HearthstoneLayout.DECK_PLAY_BTN_ROI.crop(frame)
        blue_ratio = hsv_ratio(play_crop, (95, 90, 90), (130, 255, 255))
        play_text, _ = self.ocr.read_joined(play_crop, min_confidence=0.35)
        if (blue_ratio > 0.35) or any(
            kw in play_text.lower() or kw in play_text for kw in ("play", "開始", "开始", "對戰", "对战")
        ):
            menu_text, _ = self.ocr.read_joined(
                HearthstoneLayout.MAIN_MENU_HEADER_ROI.crop(frame), min_confidence=0.4
            )
            if (
                any(kw in menu_text.lower() or kw in menu_text for kw in ("hearthstone", "爐石戰記", "爐石傳說", "炉石传说"))
                and blue_ratio <= 0.35
            ):
                return GamePhase.MAIN_MENU
            return GamePhase.DECK_SELECT

        # 11. Main menu header
        menu_text, _ = self.ocr.read_joined(
            HearthstoneLayout.MAIN_MENU_HEADER_ROI.crop(frame), min_confidence=0.4
        )
        if any(
            kw in menu_text.lower() or kw in menu_text
            for kw in ("hearthstone", "爐石戰記", "爐石傳說", "炉石传说", "battlegrounds")
        ):
            return GamePhase.MAIN_MENU

        # 12. Post-game screens: defeat banner word (lower ROI), then the
        # "Click to continue" prompt at bottom centre (greyed board, no
        # victory banner in frame yet — and its text may be covered by a
        # hover tooltip, hence the banner-word check first).
        if self._end_banner_verdict(frame):
            return GamePhase.GAME_OVER
        cont_text, _ = self.ocr.read_joined(
            HearthstoneLayout.GAME_OVER_CONTINUE_ROI.crop(frame), min_confidence=0.35
        )
        # OCR of the prompt is lossy (measured: 點擊以繼續 -> 點撃以續), so
        # match tolerantly: the 以…續 skeleton anywhere in this ROI's text.
        cont_norm = cont_text.replace(" ", "")
        if (
            "click to continue" in cont_text.lower()
            or "以繼續" in cont_norm
            or "以继续" in cont_norm
            or "以續" in cont_norm
            or "以续" in cont_norm
            or ("點" in cont_norm and "續" in cont_norm)
            or ("点" in cont_norm and "续" in cont_norm)
        ):
            return GamePhase.GAME_OVER

        # 13. Enemy turn fallback: a button-shaped saturated block is
        # occupying the End Turn ROI but did not read as your turn above.
        sat_mean = float(np.mean(bgr_to_hsv_ocv(end_turn_crop)[:, :, 1])) if end_turn_crop.size else 0.0
        if sat_mean > 35:
            return GamePhase.OPPONENT_TURN

        return GamePhase.UNKNOWN
