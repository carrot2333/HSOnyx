"""Reads structured GameState from a Hearthstone screenshot using OpenCV heuristics + OCR."""

from __future__ import annotations

import logging
from typing import Callable

import numpy as np

from hsonyx.deck import CardDatabase
from hsonyx.models import BoardMinion, GamePhase, GameState, HandCard, HeroState
from hsonyx.ocr.effect_parser import parse_card_effect
from hsonyx.ocr.engine import OCREngine, extract_first_int
from hsonyx.vision.detector import PhaseDetector, bgr_to_hsv_ocv, hsv_ratio
from hsonyx.vision.layout import HearthstoneLayout, NormRect

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


class StateReader:
    """Extracts hand cards, board minions, locations, HP, mana, and choices from frames."""

    def __init__(
        self,
        ocr: OCREngine,
        card_db: CardDatabase,
        fuzzy_threshold: float = 62.0,
        min_confidence: float = 0.45,
        hover_to_inspect: bool = True,
    ) -> None:
        self.ocr = ocr
        self.card_db = card_db
        self.fuzzy_threshold = fuzzy_threshold
        self.min_confidence = min_confidence
        self.hover_to_inspect = hover_to_inspect
        self.phase_detector = PhaseDetector(ocr)

    def read_state(
        self,
        frame: np.ndarray,
        phase: GamePhase | None = None,
        hover_capture_fn: Callable[[tuple[float, float]], np.ndarray] | None = None,
        previous_state: GameState | None = None,
    ) -> GameState:
        """Build a GameState snapshot from the current frame."""
        detected_phase = phase or self.phase_detector.detect(frame)
        state = GameState(phase=detected_phase)

        # Carry over within-turn/within-match tracking counters when available
        if previous_state is not None:
            state.turn_number = previous_state.turn_number
            state.friendly_minions_died_count = previous_state.friendly_minions_died_count
            if previous_state.phase == GamePhase.PLAYER_TURN and detected_phase == GamePhase.PLAYER_TURN:
                state.hero_damage_dealt_this_turn = previous_state.hero_damage_dealt_this_turn
                state.any_hero_damaged_this_turn = previous_state.any_hero_damaged_this_turn
                state.shadow_spells_cast_this_turn = previous_state.shadow_spells_cast_this_turn
                state.pending_repeat_foresight = previous_state.pending_repeat_foresight
                state.pending_repeat_flay = previous_state.pending_repeat_flay
            elif previous_state.phase != GamePhase.PLAYER_TURN and detected_phase == GamePhase.PLAYER_TURN:
                state.turn_number = previous_state.turn_number + 1

        if detected_phase == GamePhase.MULLIGAN:
            state.mulligan_options = self._read_mulligan(frame)
            return state

        if detected_phase == GamePhase.CHOOSE_ONE:
            state.choose_options = self._read_choose_options(frame)
            return state

        if detected_phase != GamePhase.PLAYER_TURN:
            return state

        # Read mana (e.g. "3/3")
        mana_avail, mana_max = self._read_mana(frame)
        state.mana_available = mana_avail
        state.mana_max = mana_max

        # Read hero HP & hero power
        state.friendly_hero = self._read_hero(frame, is_friendly=True)
        state.enemy_hero = self._read_hero(frame, is_friendly=False)

        # Read board minions & locations
        state.friendly_board = self._read_board_side(frame, is_friendly=True)
        state.enemy_board = self._read_board_side(frame, is_friendly=False)

        # Read hand cards
        state.hand = self._read_hand(frame, mana_avail, hover_capture_fn=hover_capture_fn)
        return state

    def _read_mana(self, frame: np.ndarray) -> tuple[int, int]:
        crop = HearthstoneLayout.MANA_ROI.crop(frame)
        text, _ = self.ocr.read_joined(crop)
        if "/" in text:
            parts = text.split("/", 1)
            a = extract_first_int(parts[0])
            b = extract_first_int(parts[1])
            if a is not None and b is not None:
                return (max(0, min(10, a)), max(1, min(10, b)))
        val = extract_first_int(text)
        if val is not None:
            return (max(0, min(10, val)), max(1, min(10, val)))
        return (0, 0)

    def _read_hero(self, frame: np.ndarray, is_friendly: bool) -> HeroState:
        hp_roi = HearthstoneLayout.FRIENDLY_HERO_HP_ROI if is_friendly else HearthstoneLayout.ENEMY_HERO_HP_ROI
        pos = HearthstoneLayout.FRIENDLY_HERO_POS if is_friendly else HearthstoneLayout.ENEMY_HERO_POS
        hp = self.ocr.read_number(hp_roi.crop(frame))
        hero = HeroState(
            health=hp if hp is not None and 1 <= hp <= 99 else 30,
            screen_pos=pos,
            hero_power_pos=HearthstoneLayout.HERO_POWER_POS,
        )
        if is_friendly:
            hp_glow = hsv_ratio(HearthstoneLayout.HERO_POWER_GLOW_ROI.crop(frame), (35, 95, 95), (85, 255, 255))
            hero.hero_power_usable = hp_glow > 0.06
            cost = self.ocr.read_number(HearthstoneLayout.HERO_POWER_COST_ROI.crop(frame))
            hero.hero_power_cost = cost if cost is not None and 0 <= cost <= 5 else 2
            weapon_crop = HearthstoneLayout.FRIENDLY_WEAPON_ROI.crop(frame)
            # Dark purple / gold border saturation when weapon equipped
            sat = float(np.mean(bgr_to_hsv_ocv(weapon_crop)[:, :, 1])) if weapon_crop.size else 0.0
            hero.weapon_equipped = sat > 65.0
        return hero

    def _detect_entity_centers(self, frame: np.ndarray, is_friendly: bool) -> list[tuple[float, float]]:
        """Detect horizontal centers of minions/locations on one side of the board."""
        y_center = HearthstoneLayout.FRIENDLY_BOARD_Y if is_friendly else HearthstoneLayout.ENEMY_BOARD_Y
        band = NormRect(0.18, y_center - 0.065, 0.82, y_center + 0.065).crop(frame)
        if band.size == 0:
            return []

        hsv = bgr_to_hsv_ocv(band)
        # Active playable green glow OR rich card portrait saturation vs muted board background
        sat_mask = hsv[:, :, 1] > 78
        green_mask = (hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 85) & (hsv[:, :, 1] > 90) & (hsv[:, :, 2] > 100)
        combined = ((sat_mask | green_mask).astype(np.uint8)) * 255

        if cv2 is None:
            # Lightweight column-projection fallback when OpenCV is absent
            col_active = (combined > 0).mean(axis=0) > 0.25
            min_w = max(4, int(band.shape[1] * 0.03))
            centers: list[float] = []
            start = None
            for i, flag in enumerate(col_active):
                if flag and start is None:
                    start = i
                elif not flag and start is not None:
                    if i - start >= min_w:
                        cx = (start + i) / 2.0
                        centers.append(round(0.18 + (cx / band.shape[1]) * 0.64, 4))
                    start = None
            if start is not None and len(col_active) - start >= min_w:
                cx = (start + len(col_active)) / 2.0
                centers.append(round(0.18 + (cx / band.shape[1]) * 0.64, 4))
            return [(cx, y_center) for cx in centers[: HearthstoneLayout.MAX_BOARD_SLOTS]]

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        closed = cv2.morphologyEx(combined, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        h_band, w_band = band.shape[:2]
        min_area = (w_band * h_band) * 0.018
        centers: list[float] = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            if w > w_band * 0.22:
                # Wide merged blob — split roughly by expected slot width
                est_slots = max(2, min(7, int(round(w / (w_band * 0.135)))))
                for i in range(est_slots):
                    cx = x + (i + 0.5) * (w / est_slots)
                    centers.append(0.18 + (cx / w_band) * 0.64)
            else:
                cx = x + w / 2.0
                centers.append(0.18 + (cx / w_band) * 0.64)

        centers.sort()
        # Deduplicate close detections
        merged: list[float] = []
        for cx in centers:
            if not merged or abs(cx - merged[-1]) > 0.055:
                merged.append(round(cx, 4))
        return [(cx, y_center) for cx in merged[: HearthstoneLayout.MAX_BOARD_SLOTS]]

    def _read_board_side(self, frame: np.ndarray, is_friendly: bool) -> list[BoardMinion]:
        centers = self._detect_entity_centers(frame, is_friendly=is_friendly)
        entities: list[BoardMinion] = []

        for idx, (cx, cy) in enumerate(centers):
            # Green glow border around attackable minion or open Location
            glow_roi = NormRect(max(0.0, cx - 0.048), max(0.0, cy - 0.08), min(1.0, cx + 0.048), min(1.0, cy + 0.08))
            glow_crop = glow_roi.crop(frame)
            green_glow = hsv_ratio(glow_crop, (35, 90, 100), (85, 255, 255))

            # Attack & Health badges (bottom-left and bottom-right of entity oval)
            atk_roi = NormRect(max(0.0, cx - 0.042), cy + 0.02, cx - 0.008, min(1.0, cy + 0.078))
            hp_roi = NormRect(cx + 0.008, cy + 0.02, min(1.0, cx + 0.042), min(1.0, cy + 0.078))
            atk = self.ocr.read_number(atk_roi.crop(frame))
            hp = self.ocr.read_number(hp_roi.crop(frame))

            # Detect Taunt shield (grey/brown chunky metallic rim around enemy minions)
            has_taunt = False
            if not is_friendly:
                outer_crop = NormRect(max(0.0, cx - 0.052), max(0.0, cy - 0.088), min(1.0, cx + 0.052), max(0.0, cy - 0.055)).crop(frame)
                grey_ratio = hsv_ratio(outer_crop, (0, 0, 110), (180, 45, 215))
                has_taunt = grey_ratio > 0.35

            # Locations (like Cathedral of Atonement) have NO attack stat badge (left side) and only durability on bottom-right
            is_location = is_friendly and atk is None and hp is not None and 1 <= hp <= 6

            entities.append(
                BoardMinion(
                    index=idx,
                    is_friendly=is_friendly,
                    screen_pos=(cx, cy),
                    attack=0 if is_location else (atk if atk is not None else 0),
                    health=hp if hp is not None else 1,
                    durability=hp if is_location and hp is not None else 0,
                    can_attack=is_friendly and not is_location and green_glow > 0.055,
                    has_taunt=has_taunt,
                    is_location=is_location,
                    location_open=is_location and green_glow > 0.045,
                )
            )
        return entities

    def _estimate_hand_count(self, frame: np.ndarray) -> int:
        """Estimate number of cards in hand from bright card-edge regions in HAND_SCAN_ROI."""
        crop = HearthstoneLayout.HAND_SCAN_ROI.crop(frame)
        if crop.size == 0:
            return 0
        hsv = bgr_to_hsv_ocv(crop)
        # Green playable glow OR bright card top/frame edges
        bright = ((hsv[:, :, 2] > 145) & (hsv[:, :, 1] > 40)) | (
            (hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 85) & (hsv[:, :, 1] > 85)
        )
        col_activity = bright.mean(axis=0)
        threshold = 0.22
        active = col_activity > threshold
        # Count contiguous segments wider than 1.5% of scan width
        min_w = max(4, int(crop.shape[1] * 0.02))
        segments = 0
        run = 0
        for val in active:
            if val:
                run += 1
            else:
                if run >= min_w:
                    segments += 1
                run = 0
        if run >= min_w:
            segments += 1
        return min(10, segments)

    def _read_hand(
        self,
        frame: np.ndarray,
        mana_available: int,
        hover_capture_fn: Callable[[tuple[float, float]], np.ndarray] | None = None,
    ) -> list[HandCard]:
        count = self._estimate_hand_count(frame)
        if count <= 0:
            return []
        positions = HearthstoneLayout.hand_card_positions(count)
        hand: list[HandCard] = []

        for idx, pos in enumerate(positions):
            # Check green playable outline around the card in the unhovered frame
            glow_roi = NormRect(
                max(0.0, pos[0] - 0.042),
                max(0.0, pos[1] - 0.085),
                min(1.0, pos[0] + 0.042),
                min(1.0, pos[1] + 0.085),
            )
            green_glow = hsv_ratio(glow_roi.crop(frame), (35, 90, 95), (85, 255, 255))
            playable = green_glow > 0.04

            card = HandCard(
                index=idx,
                total_hand_size=count,
                screen_pos=pos,
                playable=playable,
            )

            # Hover to read crisp zoomed card title, mana cost, and effect text
            if self.hover_to_inspect and hover_capture_fn is not None:
                hover_frame = hover_capture_fn(pos)
                rois = HearthstoneLayout.hover_rois(pos)
                title_text, title_conf = self.ocr.read_joined(rois["title"].crop(hover_frame), self.min_confidence)
                effect_text, _ = self.ocr.read_joined(rois["text"].crop(hover_frame), self.min_confidence)
                cost_val = self.ocr.read_number(rois["cost"].crop(hover_frame))

                card.name_raw = title_text
                card.mana_cost = cost_val if cost_val is not None and 0 <= cost_val <= 12 else None
                card.ocr_effect = parse_card_effect(effect_text)
                matched, score = self.card_db.match_card(title_text, threshold=self.fuzzy_threshold)
                if matched is not None:
                    card.card_info = matched
                    card.confidence = max(title_conf, score / 100.0)
                else:
                    card.confidence = title_conf

            if card.mana_cost is None and card.card_info is not None:
                card.mana_cost = card.card_info.cost
            if not card.playable and card.mana_cost is not None and card.mana_cost <= mana_available:
                card.playable = True

            hand.append(card)
        return hand

    def _read_mulligan(self, frame: np.ndarray) -> list[HandCard]:
        # Detect 3 vs 4 cards by checking if the far-right card position has high saturation
        pos4 = HearthstoneLayout.mulligan_positions(4)
        sample_x, sample_y = pos4[3]
        sample = NormRect(sample_x - 0.04, sample_y - 0.08, sample_x + 0.04, sample_y + 0.08).crop(frame)
        sat = float(np.mean(bgr_to_hsv_ocv(sample)[:, :, 1])) if sample.size else 0.0
        positions = pos4 if sat > 60 else HearthstoneLayout.mulligan_positions(3)

        cards: list[HandCard] = []
        for idx, (cx, cy) in enumerate(positions):
            title_roi = NormRect(cx - 0.075, cy - 0.02, cx + 0.075, cy + 0.05)
            text_roi = NormRect(cx - 0.075, cy + 0.05, cx + 0.075, cy + 0.16)
            title, conf = self.ocr.read_joined(title_roi.crop(frame), self.min_confidence)
            effect_text, _ = self.ocr.read_joined(text_roi.crop(frame), self.min_confidence)
            matched, score = self.card_db.match_card(title, threshold=self.fuzzy_threshold)
            cards.append(
                HandCard(
                    index=idx,
                    total_hand_size=len(positions),
                    screen_pos=(cx, cy),
                    name_raw=title,
                    card_info=matched,
                    ocr_effect=parse_card_effect(effect_text),
                    confidence=max(conf, score / 100.0) if matched else conf,
                )
            )
        return cards

    def _read_choose_options(self, frame: np.ndarray) -> list[tuple[int, str, tuple[float, float]]]:
        options: list[tuple[int, str, tuple[float, float]]] = []
        for idx, (cx, cy) in enumerate(HearthstoneLayout.CHOOSE_3_POSITIONS):
            roi = NormRect(cx - 0.075, cy - 0.05, cx + 0.075, cy + 0.17)
            text, _ = self.ocr.read_joined(roi.crop(frame), min_confidence=0.35)
            options.append((idx, text, (cx, cy)))
        return options
