"""Reads structured GameState from a Hearthstone screenshot using OpenCV heuristics + OCR."""

from __future__ import annotations

import logging
import time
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
        # Per-turn hand-identity cache: tracks ordered hand entries across
        # card plays so shifting hand positions never force re-hovering and
        # re-OCR'ing remaining cards (which stalled playing card #2+ per turn).
        self._hand_cache: dict = {}
        self._hand_cache_turn = -1
        self._hand_order: list[tuple | None] = []
        self._prev_hand_order: list[tuple | None] = []
        self._hp_cache: dict[bool, tuple[np.ndarray, int]] = {}
        self._badge_cache: dict[tuple[bool, int], tuple[np.ndarray, tuple[int | None, int | None]]] = {}
        self._board_band_cache: dict[bool, tuple[np.ndarray, list[BoardMinion]]] = {}

    def notify_card_played(self, card_index: int | None) -> None:
        """Optimistically pop a played card from the ordered hand cache."""
        if card_index is None or not (0 <= card_index < len(self._hand_order)):
            return
        self._prev_hand_order = list(self._hand_order)
        self._hand_order.pop(card_index)

    def invalidate_hand_cache(self) -> None:
        """Force re-reading hand identities on next step (e.g. after draw/trade)."""
        self._hand_cache = {}
        self._hand_order = []
        self._prev_hand_order = []

    def _reset_caches(self) -> None:
        self._hand_cache = {}
        self._hand_order = []
        self._prev_hand_order = []
        self._hp_cache = {}
        self._badge_cache = {}
        self._board_band_cache = {}

    @staticmethod
    def _crop_diff(a: np.ndarray, b: np.ndarray) -> float:
        if a.shape != b.shape or a.size == 0:
            return 999.0
        if cv2 is not None:
            return float(np.mean(cv2.absdiff(a, b)))
        return float(np.mean(np.abs(a.astype(np.int16) - b.astype(np.int16))))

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
            state.tracked_friendly_minions = list(previous_state.tracked_friendly_minions)
            state.tracked_weapon_name = previous_state.tracked_weapon_name
            # Our own mulligan toggles carry across consecutive mulligan
            # steps only; a fresh mulligan sighting starts empty.
            state.mulligan_toggled = (
                set(previous_state.mulligan_toggled)
                if previous_state.phase == GamePhase.MULLIGAN and detected_phase == GamePhase.MULLIGAN
                else set()
            )
            state.mana_available = previous_state.mana_available
            state.mana_max = previous_state.mana_max
            state.mana_known = previous_state.mana_known
            # A Mulligan screen (or the step right after Game Over) starts a
            # fresh match: reset per-game tracking instead of leaking the
            # previous game's minions/mana into the new opening hand.
            if detected_phase == GamePhase.MULLIGAN or previous_state.phase == GamePhase.GAME_OVER:
                state.turn_number = 1
                state.friendly_minions_died_count = 0
                state.tracked_friendly_minions = []
                state.tracked_weapon_name = ""
                state.mana_available = 0
                state.mana_max = 0
                state.mana_known = True
            if previous_state.phase == GamePhase.PLAYER_TURN and detected_phase == GamePhase.PLAYER_TURN:
                state.hero_damage_dealt_this_turn = previous_state.hero_damage_dealt_this_turn
                state.any_hero_damaged_this_turn = previous_state.any_hero_damaged_this_turn
                state.shadow_spells_cast_this_turn = previous_state.shadow_spells_cast_this_turn
                state.pending_repeat_foresight = previous_state.pending_repeat_foresight
                state.pending_repeat_flay = previous_state.pending_repeat_flay
            elif previous_state.phase != GamePhase.PLAYER_TURN and detected_phase == GamePhase.PLAYER_TURN:
                state.turn_number = previous_state.turn_number + 1

        if detected_phase == GamePhase.MULLIGAN:
            self._reset_caches()
            state.mulligan_options = self._read_mulligan(frame, toggled=state.mulligan_toggled)
            return state

        if detected_phase == GamePhase.CHOOSE_ONE:
            state.choose_options = self._read_choose_options(frame)
            return state

        if detected_phase != GamePhase.PLAYER_TURN:
            if detected_phase in (GamePhase.GAME_OVER, GamePhase.DECK_SELECT, GamePhase.MAIN_MENU):
                self._reset_caches()
            return state

        if previous_state is None or previous_state.phase != GamePhase.PLAYER_TURN:
            # Fresh turn: drop stale mid-turn pixel caches so HP/board/hand refresh cleanly
            self._badge_cache = {}
            self._hp_cache = {}
            self._board_band_cache = {}

        # Read mana (e.g. "3/3"). On OCR failure NEVER report 0/0: that
        # made the AI believe it could play nothing and pass turn 1.
        # Fall back to the previous read (mid-turn flicker) or +1 crystal
        # (new turn), and flag mana_known=False so the strategy trusts the
        # green playable glow on hand cards instead of the guessed number.
        # Mid-turn retries skip the mana OCR entirely (it never succeeded
        # on the real client anyway): glow gating makes the stale
        # available value safe, and inference re-syncs each new turn.
        if (
            previous_state is not None
            and previous_state.phase == GamePhase.PLAYER_TURN
            and previous_state.mana_max > 0
        ):
            mana_avail, mana_max, mana_known = (
                previous_state.mana_available,
                previous_state.mana_max,
                False,
            )
        else:
            mana_avail, mana_max, mana_known = self._read_mana(frame)
        if not mana_known:
            if previous_state is not None and previous_state.phase == GamePhase.PLAYER_TURN and previous_state.mana_max > 0:
                mana_avail, mana_max = previous_state.mana_available, previous_state.mana_max
            elif previous_state is not None and previous_state.mana_max > 0:
                mana_max = min(10, previous_state.mana_max + 1)
                mana_avail = mana_max
            else:
                # First player turn of a match (going first: 1 crystal;
                # going second the Coin's glow still gates correctly).
                mana_avail, mana_max = 1, 1
        state.mana_available = mana_avail
        state.mana_max = mana_max
        state.mana_known = mana_known

        # Read hero HP & hero power
        state.friendly_hero = self._read_hero(frame, is_friendly=True)
        state.enemy_hero = self._read_hero(frame, is_friendly=False)
        # Our own equipped weapon is known exactly (we played it); the
        # saturation guess in _read_hero false-positives on board art.
        if state.tracked_weapon_name:
            state.friendly_hero.weapon_equipped = True
            state.friendly_hero.weapon_name = state.tracked_weapon_name

        # Read board minions & locations
        state.friendly_board = self._read_board_side(frame, is_friendly=True)
        state.enemy_board = self._read_board_side(frame, is_friendly=False)

        # Read hand cards
        state.hand = self._read_hand(
            frame, mana_avail, hover_capture_fn=hover_capture_fn, turn_number=state.turn_number
        )
        return state

    def _read_mana(self, frame: np.ndarray) -> tuple[int, int, bool]:
        """Return (available, max, known). known=False means OCR failed entirely."""
        crop = HearthstoneLayout.MANA_ROI.crop(frame)
        text, _ = self.ocr.read_joined(crop)
        if "/" in text:
            parts = text.split("/", 1)
            a = extract_first_int(parts[0])
            b = extract_first_int(parts[1])
            if a is not None and b is not None:
                return (max(0, min(10, a)), max(1, min(10, b)), True)
        val = extract_first_int(text)
        if val is not None:
            return (max(0, min(10, val)), max(1, min(10, val)), True)
        return (0, 0, False)

    def _read_hero(self, frame: np.ndarray, is_friendly: bool) -> HeroState:
        hp_roi = HearthstoneLayout.FRIENDLY_HERO_HP_ROI if is_friendly else HearthstoneLayout.ENEMY_HERO_HP_ROI
        pos = HearthstoneLayout.FRIENDLY_HERO_POS if is_friendly else HearthstoneLayout.ENEMY_HERO_POS
        hp_crop = hp_roi.crop(frame)
        cached_hp = self._hp_cache.get(is_friendly)
        if cached_hp is not None and self._crop_diff(cached_hp[0], hp_crop) < 4.0:
            hp: int | None = cached_hp[1]
        else:
            hp = self.ocr.read_number(hp_crop, retry_invert=cached_hp is None)
            if hp is not None and 1 <= hp <= 99:
                self._hp_cache[is_friendly] = (hp_crop.copy(), hp)
            elif cached_hp is not None:
                hp = cached_hp[1]
        hero = HeroState(
            health=hp if hp is not None and 1 <= hp <= 99 else 30,
            screen_pos=pos,
            hero_power_pos=HearthstoneLayout.HERO_POWER_POS,
        )
        if is_friendly:
            hp_glow = hsv_ratio(HearthstoneLayout.HERO_POWER_GLOW_ROI.crop(frame), (35, 95, 95), (85, 255, 255))
            hero.hero_power_usable = hp_glow > 0.06
            # No cost OCR: Priest hero power always costs (2) — (0) with
            # Papercraft Angel is handled by GameState.effective_hero_power_cost
            # via tracked board identity. Saves 1-2 OCR calls per step.
            weapon_crop = HearthstoneLayout.FRIENDLY_WEAPON_ROI.crop(frame)
            # Saturation when a weapon is equipped. Measured 87 on the
            # real client with NO weapon (icy board decoration), so the
            # old >65 threshold false-positived constantly; the bot's own
            # tracked weapon (applied in read_state) is primary anyway.
            sat = float(np.mean(bgr_to_hsv_ocv(weapon_crop)[:, :, 1])) if weapon_crop.size else 0.0
            hero.weapon_equipped = sat > 115.0
        return hero

    def _detect_entity_centers(self, frame: np.ndarray, is_friendly: bool) -> list[tuple[float, float]]:
        """Detect horizontal centers of minions/locations on one side of the board."""
        y_center = HearthstoneLayout.FRIENDLY_BOARD_Y if is_friendly else HearthstoneLayout.ENEMY_BOARD_Y
        band = NormRect(0.18, y_center - 0.065, 0.82, y_center + 0.065).crop(frame)
        if band.size == 0:
            return []

        hsv = bgr_to_hsv_ocv(band)
        # Rich portrait pixels only. The parchment board background itself
        # measures saturation ~80-110 on the real client, so the old >78
        # threshold turned the empty board into phantom minions (each
        # phantom then cost several OCR calls for its fake badges).
        # Portraits are vivid (sat>110) and/or edge-rich (face, gear,
        # text), so OR the edge map in for desaturated artwork.
        sat_mask = hsv[:, :, 1] > 110
        green_mask = (hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 85) & (hsv[:, :, 1] > 90) & (hsv[:, :, 2] > 100)
        if cv2 is not None:
            gray_band = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
            edge_mask = cv2.Canny(gray_band, 50, 150) > 0
        else:
            edge_mask = np.zeros_like(sat_mask)
        combined = ((sat_mask | green_mask | edge_mask).astype(np.uint8)) * 255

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
        y_center = HearthstoneLayout.FRIENDLY_BOARD_Y if is_friendly else HearthstoneLayout.ENEMY_BOARD_Y
        band_crop = NormRect(0.18, y_center - 0.065, 0.82, y_center + 0.065).crop(frame)
        # Fast board-band thumbnail cache: if the whole side didn't change,
        # skip contour detection and all badge OCRs completely.
        band_thumb = band_crop[::4, ::4] if band_crop.size else band_crop
        cached_band = self._board_band_cache.get(is_friendly)
        if cached_band is not None and self._crop_diff(cached_band[0], band_thumb) < 3.5:
            return list(cached_band[1])

        centers = self._detect_entity_centers(frame, is_friendly=is_friendly)
        entities: list[BoardMinion] = []

        for idx, (cx, cy) in enumerate(centers):
            # Green glow border around attackable minion or open Location
            glow_roi = NormRect(max(0.0, cx - 0.048), max(0.0, cy - 0.08), min(1.0, cx + 0.048), min(1.0, cy + 0.08))
            glow_crop = glow_roi.crop(frame)
            green_glow = hsv_ratio(glow_crop, (35, 90, 100), (85, 255, 255))

            # Attack & Health badges (bottom-left and bottom-right of entity
            # oval) — pixel-diff cached within a turn, else one combined OCR pass.
            badge_key = (is_friendly, int(round(cx * 50)))
            both_roi = NormRect(max(0.0, cx - 0.05), cy + 0.015, min(1.0, cx + 0.05), min(1.0, cy + 0.085))
            both_crop = both_roi.crop(frame)
            cached_badge = self._badge_cache.get(badge_key)
            if cached_badge is not None and self._crop_diff(cached_badge[0], both_crop) < 5.0:
                atk, hp = cached_badge[1]
            else:
                atk, hp = self._read_board_badges(frame, cx, cy, allow_fallback=green_glow > 0.04)
                self._badge_cache[badge_key] = (both_crop.copy(), (atk, hp))
            # A real board entity always has at least one readable badge
            # (minion attack/health, location durability). Both unreadable
            # means this "entity" is board decoration — drop it instead of
            # inventing a 0/1 minion that distorts trades and wastes OCR.
            if atk is None and hp is None:
                continue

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
        if band_thumb.size:
            self._board_band_cache[is_friendly] = (band_thumb.copy(), list(entities))
        return entities

    def _read_board_badges(
        self, frame: np.ndarray, cx: float, cy: float, allow_fallback: bool = True
    ) -> tuple[int | None, int | None]:
        """Read attack/health badges in ONE OCR pass over a combined crop
        (left number = attack, right number = health/durability). Only falls
        back to per-badge reads when the combined pass found at least one
        digit or the entity glows (prevents phantom board decor from burning
        3 OCR calls each)."""
        atk_roi = NormRect(max(0.0, cx - 0.042), cy + 0.02, cx - 0.008, min(1.0, cy + 0.078))
        hp_roi = NormRect(cx + 0.008, cy + 0.02, cx + 0.042, min(1.0, cy + 0.078))
        both_roi = NormRect(max(0.0, cx - 0.05), cy + 0.015, min(1.0, cx + 0.05), min(1.0, cy + 0.085))
        crop = both_roi.crop(frame)
        atk: int | None = None
        hp: int | None = None
        if crop.size:
            nums: list[tuple[float, int]] = []
            for r in self.ocr.read_text(crop):
                if r.confidence < 0.35:
                    continue
                val = extract_first_int(r.text)
                if val is None:
                    continue
                fx = ((r.bbox[0] + r.bbox[2]) / 2 / crop.shape[1]) if r.bbox else 0.5
                nums.append((fx, val))
            nums.sort()
            if len(nums) >= 2:
                atk, hp = nums[0][1], nums[-1][1]
            elif len(nums) == 1:
                if nums[0][0] < 0.4:
                    atk = nums[0][1]
                elif nums[0][0] > 0.6:
                    hp = nums[0][1]
        if atk is None and hp is None and not allow_fallback:
            return None, None
        if atk is None:
            atk = self.ocr.read_number(atk_roi.crop(frame), retry_invert=False)
        if hp is None:
            hp = self.ocr.read_number(hp_roi.crop(frame), retry_invert=False)
        return atk, hp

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

    # Predicted total widths of the hand fan (incl. one card width) by count.
    _FAN_WIDTHS = [0.09, 0.169, 0.248, 0.327, 0.406, 0.485, 0.564, 0.62, 0.64, 0.66]

    def _estimate_hand_fan(self, frame: np.ndarray) -> tuple[int, float, float] | None:
        """Measure the hand fan's span in the low strip (only card bodies).

        Counting bright segments in the old full hand scan ROI returned
        ~10 on the real client (hero portrait, hero power, mana ellipse
        and ice-board decorations all pollute it). The low strip
        (y≥0.92) contains only card bodies: one merged bright segment
        whose width predicts the card count.
        """
        roi = HearthstoneLayout.HAND_FAN_SCAN_ROI
        crop = roi.crop(frame)
        if crop.size == 0:
            return None
        hsv = bgr_to_hsv_ocv(crop)
        bright = ((hsv[:, :, 2] > 145) & (hsv[:, :, 1] > 40)) | (
            (hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 85) & (hsv[:, :, 1] > 85)
        )
        col = bright.mean(axis=0) > 0.22
        width_px = crop.shape[1]
        # Merge active runs separated by small gaps; keep widest segment.
        runs: list[tuple[int, int]] = []
        start = None
        last_active = -10**9
        gap_merge = max(4, int(width_px * 0.035))
        for i, val in enumerate(col):
            if val:
                if start is None:
                    start = i
                last_active = i
            elif start is not None and i - last_active > gap_merge:
                runs.append((start, last_active + 1))
                start = None
        if start is not None:
            runs.append((start, last_active + 1))

        def to_screen(px: int) -> float:
            return roi.x1 + (px / width_px) * (roi.x2 - roi.x1)

        # Widest plausible segment first.
        widest: tuple[int, int] | None = None
        for s, e in runs:
            w_screen = to_screen(e) - to_screen(s)
            if not (0.07 <= w_screen <= 0.66):
                continue
            if float(col[s:e].mean()) < 0.5:
                continue
            if widest is None or (e - s) > (widest[1] - widest[0]):
                widest = (s, e)
        if widest is None:
            return None
        s, e = widest
        # Trim the right edge by column coverage: lit table decoration
        # beyond the rightmost card merges into the segment at low
        # coverage (~0.15-0.3) while card bodies are ≥0.5. Measured on
        # the real client this moves the right edge 0.714 -> ~0.655.
        col_frac = bright.mean(axis=0)

        def smooth_cov(i: int) -> float:
            lo = max(0, i - 4)
            hi = min(width_px, i + 5)
            return float(col_frac[lo:hi].mean())

        guard = int(width_px * 0.12)
        walked = 0
        while e > s and smooth_cov(e - 1) < 0.35 and walked < guard:
            e -= 1
            walked += 1
        left = to_screen(s)
        right = to_screen(e)
        # Count from the RAW measured width; the left pad below (dark
        # first-card compensation) must not inflate the count.
        w_screen = right - left
        if not (0.07 <= w_screen <= 0.66):
            return None
        n = min(range(10), key=lambda k: abs(self._FAN_WIDTHS[k] - w_screen)) + 1
        if abs(self._FAN_WIDTHS[n - 1] - w_screen) > 0.09:
            return None
        # The first card's lower-left art is often dark (e.g. Needle's
        # black swirl), biasing the measured left edge right of the true
        # border; compensate the position bound only.
        left = max(roi.x1, left - 0.04)
        return (n, left, right)

    def _preview_rect(self, frame: np.ndarray, hover_frame: np.ndarray) -> NormRect | None:
        """Locate the hover preview by pixel-diffing against the unhovered
        frame. The preview anchor depends on which hand card is hovered
        (right side for the rightmost card, centre-bottom for middle
        cards — both measured), so fixed left/right anchors miss cases
        and produce garbled titles. A vertical morph-open erases the
        horizontal turn-rope from the diff; the union of the largest
        diff components is the preview card (portrait + text box are
        often split into two components by the card's narrow waist)."""
        if hover_frame is None or hover_frame.shape != frame.shape or cv2 is None:
            return None
        H_orig, W_orig = frame.shape[:2]
        # Downscale diff mask before morphology & connected components (~6x faster)
        work_w = min(640, W_orig)
        work_h = max(1, int(round(H_orig * (work_w / float(W_orig)))))
        f_small = cv2.resize(frame, (work_w, work_h), interpolation=cv2.INTER_AREA) if W_orig > work_w else frame
        h_small = cv2.resize(hover_frame, (work_w, work_h), interpolation=cv2.INTER_AREA) if W_orig > work_w else hover_frame
        diff = cv2.absdiff(f_small, h_small)
        gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
        mask = (gray > 30).astype(np.uint8) * 255
        k_h = max(5, int(round(15 * (work_h / float(H_orig)))))
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, k_h))
        opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        n, _labels, stats, _cent = cv2.connectedComponentsWithStats(opened, connectivity=8)
        if n <= 1:
            return None
        areas = stats[1:, cv2.CC_STAT_AREA]
        largest = int(areas.max())
        if largest < work_h * work_w * 0.008:
            return None
        x1 = y1 = 10**9
        x2 = y2 = 0
        for i, area in enumerate(areas, start=1):
            if area < largest * 0.15:
                continue
            x, y, w, h = stats[i, :4]
            x1, y1 = min(x1, x), min(y1, y)
            x2, y2 = max(x2, x + w), max(y2, y + h)
        pad_x, pad_y = int(work_w * 0.02), int(work_h * 0.01)
        return NormRect(
            max(0.0, (x1 - pad_x) / work_w),
            max(0.0, (y1 - pad_y) / work_h),
            min(1.0, (x2 + pad_x) / work_w),
            min(1.0, (y2 + pad_y) / work_h),
        )

    def _preview_anchor(self, frame: np.ndarray, hover_frame: np.ndarray) -> NormRect | None:
        """Which fixed side anchor shows the hover preview (measured by
        pixel diff against the unhovered frame)."""
        if hover_frame is None or hover_frame.shape != frame.shape:
            return None
        best_side: NormRect | None = None
        best_score = 0.0
        for roi in (HearthstoneLayout.PREVIEW_ANCHOR_RIGHT, HearthstoneLayout.PREVIEW_ANCHOR_LEFT):
            a = roi.crop(frame)
            b = roi.crop(hover_frame)
            if a.size == 0 or a.shape != b.shape:
                continue
            score = float(np.mean(cv2.absdiff(a, b))) if cv2 is not None else float(
                np.mean(np.abs(a.astype(np.int16) - b.astype(np.int16)))
            )
            if score > best_score:
                best_score = score
                best_side = roi
        # No visible preview (hover missed) -> caller falls back to crops.
        return best_side if best_score > 6.0 else None

    def _read_hover_anchor(
        self, hover_frame: np.ndarray, anchor: NormRect
    ) -> tuple[str, float, int | None, str]:
        """One OCR pass over the whole preview anchor.

        Small isolated crops (cost gem, mana text) are exactly what
        RapidOCR's detector misses, while the same text inside the full
        preview reads reliably — so take cost/title/effect from a single
        read_text over the anchor. Returns (title, confidence, cost, effect_text).
        """
        crop = anchor.crop(hover_frame)
        if crop.size == 0:
            return "", 0.0, None, ""
        # Downscale: titles remain fuzzy-matchable at 65% (measured) and
        # the OCR pass roughly halves — worthwhile under CPU load.
        # Bbox fractions below are relative, so they are unaffected.
        if cv2 is not None:
            crop = cv2.resize(crop, None, fx=0.65, fy=0.65, interpolation=cv2.INTER_AREA)
        results = [
            r for r in self.ocr.read_text(crop)
            if r.confidence >= self.min_confidence and r.text.strip()
        ]
        if not results:
            return "", 0.0, None, ""
        h_px, w_px = crop.shape[:2]

        def frac_center(r) -> tuple[float, float]:
            if r.bbox is None:
                return 0.5, 0.5
            return ((r.bbox[0] + r.bbox[2]) / 2 / w_px, (r.bbox[1] + r.bbox[3]) / 2 / h_px)

        # Cost gem: a bare integer detection in the preview's top-left.
        cost: int | None = None
        for r in results:
            fx, fy = frac_center(r)
            if fx < 0.35 and fy < 0.32:
                val = extract_first_int(r.text)
                if val is not None and len(r.text.strip()) <= 3:
                    cost = val
                    break
        # Title: prefer detections in the name-banner band.
        title, title_conf = "", 0.0
        for band in ((0.30, 0.62), (0.0, 1.0)):
            for r in results:
                _, fy = frac_center(r)
                if band[0] <= fy <= band[1]:
                    matched, _ = self.card_db.match_card(r.text, threshold=self.fuzzy_threshold)
                    if matched is not None:
                        title, title_conf = r.text, r.confidence
                        break
            if title:
                break
        if not title and results:
            # Fall back to the strongest upper-half detection as raw name.
            upper = [r for r in results if frac_center(r)[1] < 0.62]
            pool = upper or results
            r = max(pool, key=lambda x: x.confidence)
            title, title_conf = r.text, r.confidence
        effect_text = " ".join(
            r.text.strip() for r in results if frac_center(r)[1] >= 0.55 and r.text.strip() != title
        )
        return title, title_conf, cost, effect_text

    def _read_hand(
        self,
        frame: np.ndarray,
        mana_available: int,
        hover_capture_fn: Callable[[tuple[float, float]], np.ndarray] | None = None,
        turn_number: int = 0,
    ) -> list[HandCard]:
        fan = self._estimate_hand_fan(frame)
        if fan is not None:
            count, fan_left, fan_right = fan
        else:
            count = self._estimate_hand_count(frame)
            fan_left = fan_right = None
        if count <= 0:
            self._hand_order = []
            self._prev_hand_order = []
            return []

        if turn_number != self._hand_cache_turn:
            self._hand_cache = {}
            self._hand_order = []
            self._prev_hand_order = []
            self._hand_cache_turn = turn_number

        # Align cached ordered identities with current hand count:
        # - Exact match after playing a card (notify_card_played popped it)
        # - Exact match to pre-pop list (previous drag missed; card stayed in hand)
        ordered_cache: list[tuple | None] = [None] * count
        if len(self._hand_order) == count:
            ordered_cache = list(self._hand_order)
        elif len(self._prev_hand_order) == count:
            ordered_cache = list(self._prev_hand_order)

        positions = HearthstoneLayout.hand_card_positions(count, fan_left, fan_right)
        hand: list[HandCard] = []
        new_order: list[tuple | None] = []
        hover_deadline = time.monotonic() + 4.0  # hard cap so reading never burns the rope

        for idx, pos in enumerate(positions):
            # Check green playable outline around the card in the unhovered frame
            glow_roi = NormRect(
                max(0.0, pos[0] - 0.042),
                max(0.0, pos[1] - 0.085),
                min(1.0, pos[0] + 0.042),
                min(1.0, pos[1] + 0.085),
            )
            green_glow = hsv_ratio(glow_roi.crop(frame), (35, 90, 95), (85, 255, 255))
            # Measured on the real client: a truly playable card's glow
            # border covers ~0.096 of this ROI; a green-art unplayable
            # card (e.g. Frenzied Felwing) reaches ~0.068. The old 0.04
            # threshold false-positived on green artwork.
            playable = green_glow > 0.08

            card = HandCard(
                index=idx,
                total_hand_size=count,
                screen_pos=pos,
                playable=playable,
                glow_ratio=green_glow,
            )

            # Reuse identity from ordered turn cache (survives hand fan shifts
            # after playing card #1) or exact-position fallback cache.
            cache_key = (turn_number, round(pos[0], 3), round(pos[1], 3), playable)
            cached = ordered_cache[idx] if ordered_cache[idx] is not None else self._hand_cache.get(cache_key)
            if cached is not None:
                card.card_info, card.mana_cost, card.name_raw, card.ocr_effect, card.confidence = cached
            # Hover to read the zoomed preview. Skip non-glowing cards
            # (cannot be played right now) and respect hover_deadline so
            # we immediately act instead of burning the turn rope.
            elif (
                self.hover_to_inspect
                and hover_capture_fn is not None
                and (playable or green_glow > 0.045)
                and time.monotonic() < hover_deadline
            ):
                hover_frame = hover_capture_fn(pos)
                anchor = self._preview_rect(frame, hover_frame) or self._preview_anchor(
                    frame, hover_frame
                )
                if anchor is not None:
                    title_text, title_conf, cost_val, effect_text = self._read_hover_anchor(
                        hover_frame, anchor
                    )
                else:
                    rois = HearthstoneLayout.hover_rois(pos)
                    title_text, title_conf = self.ocr.read_joined(
                        rois["title"].crop(hover_frame), self.min_confidence
                    )
                    cost_val = self.ocr.read_number(rois["cost"].crop(hover_frame))
                    matched_pre, _ = self.card_db.match_card(
                        title_text, threshold=self.fuzzy_threshold
                    )
                    # Effect text only matters for unidentified cards
                    # (effective_effect prefers DB data) — save the OCR call.
                    effect_text = (
                        ""
                        if matched_pre is not None
                        else self.ocr.read_joined(rois["text"].crop(hover_frame), self.min_confidence)[0]
                    )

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
            entry = (
                (card.card_info, card.mana_cost, card.name_raw, card.ocr_effect, card.confidence)
                if (card.card_info is not None or card.name_raw)
                else None
            )
            if cached is None and entry is not None:
                self._hand_cache[cache_key] = entry
            new_order.append(entry)
            if not card.playable and card.mana_cost is not None and card.mana_cost <= mana_available:
                card.playable = True

            hand.append(card)
        self._hand_order = new_order
        self._prev_hand_order = []
        return hand

    def _estimate_mulligan_count(self, frame: np.ndarray) -> int:
        """Count opening-hand cards (3 going first, 4 going second).

        Column-projection segments in the card band give candidate card
        centres; the count is decided by which known layout (3 or 4
        centres) those centres match — not by raw segment count alone,
        so portrait-internal splits or a stray decoration segment cannot
        flip 3↔4. (Going second also adds the Coin after mulligan, but
        the mulligan screen itself shows 3 or 4 cards.)
        Fallback: far-right saturation probe.
        """
        band = NormRect(0.15, 0.32, 0.85, 0.66).crop(frame)
        if band.size:
            hsv = bgr_to_hsv_ocv(band)
            active_col = ((hsv[:, :, 1] > 78) | (hsv[:, :, 2] > 170)).mean(axis=0) > 0.25
            # Cards are ~0.13 screen wide; portrait-internal dark columns
            # split a card into sub-segments at small min widths (measured:
            # 7 segments at 4% on a 3-card hand, exactly 3 at 8%).
            min_w = max(4, int(band.shape[1] * 0.08))
            centers: list[float] = []
            run = 0
            start = 0
            for i, val in enumerate(active_col):
                if val and run == 0:
                    start = i
                if val:
                    run += 1
                else:
                    if run >= min_w:
                        centers.append(0.15 + ((start + run / 2) / band.shape[1]) * 0.70)
                    run = 0
            if run >= min_w:
                centers.append(0.15 + ((start + run / 2) / band.shape[1]) * 0.70)
            if len(centers) >= 3:
                def layout_score(count: int) -> float:
                    layout = [x for x, _ in HearthstoneLayout.mulligan_positions(count)]
                    return sum(min(abs(c - lc) for c in centers) for lc in layout)

                score3, score4 = layout_score(3), layout_score(4)
                # Require a reasonably tight match; otherwise fall through
                # to the saturation probe below.
                if min(score3, score4) < 0.18:
                    return 3 if score3 <= score4 else 4
        pos4 = HearthstoneLayout.mulligan_positions(4)
        # Sample RIGHT of the 3-card layout's last card (whose centre
        # ~0.71 would otherwise saturate the probe and fake a 4th card).
        sample_x, sample_y = pos4[3][0] + 0.09, pos4[3][1]
        sample = NormRect(sample_x - 0.04, sample_y - 0.08, sample_x + 0.04, sample_y + 0.08).crop(frame)
        sat = float(np.mean(bgr_to_hsv_ocv(sample)[:, :, 1])) if sample.size else 0.0
        return 4 if sat > 60 else 3

    def _read_mulligan(
        self, frame: np.ndarray, toggled: set[int] | None = None
    ) -> list[HandCard]:
        """Read opening cards fast: ONE horizontal strip OCR pass covering all
        cards first, falling back to per-card OCR only for any slot the strip
        pass returned zero detections for (no inverted-gem retry spam)."""
        positions = HearthstoneLayout.mulligan_positions(self._estimate_mulligan_count(frame))
        if not positions:
            return []

        # 1. Single horizontal strip OCR over all opening cards
        strip_roi = NormRect(
            max(0.0, positions[0][0] - 0.075),
            max(0.0, positions[0][1] - 0.175),
            min(1.0, positions[-1][0] + 0.075),
            min(1.0, positions[0][1] + 0.175),
        )
        strip_crop = strip_roi.crop(frame)
        strip_hits: dict[int, list[tuple[float, float, object]]] = {i: [] for i in range(len(positions))}
        if strip_crop.size:
            sh, sw = strip_crop.shape[:2]
            ocr_strip = strip_crop
            if cv2 is not None and sw > 900:
                scale = 900.0 / float(sw)
                ocr_strip = cv2.resize(
                    strip_crop, (900, max(1, int(round(sh * scale)))), interpolation=cv2.INTER_AREA
                )
            oh, ow = ocr_strip.shape[:2]
            for r in self.ocr.read_text(ocr_strip):
                if r.confidence < self.min_confidence or not r.text.strip():
                    continue
                if r.bbox is None:
                    continue
                rx = strip_roi.x1 + ((r.bbox[0] + r.bbox[2]) / 2.0 / ow) * (strip_roi.x2 - strip_roi.x1)
                ry = ((r.bbox[1] + r.bbox[3]) / 2.0 / oh)
                # Assign detection to nearest card within half-card width
                best_i = min(range(len(positions)), key=lambda i: abs(positions[i][0] - rx))
                if abs(positions[best_i][0] - rx) <= 0.08:
                    # Local fx inside that card's NormRect(cx-0.068 .. cx+0.068)
                    local_fx = (rx - (positions[best_i][0] - 0.068)) / 0.136
                    strip_hits[best_i].append((local_fx, ry, r))

        cards: list[HandCard] = []
        for idx, (cx, cy) in enumerate(positions):
            hits = strip_hits[idx]
            if not hits:
                # Per-card fallback only when strip gave nothing for this slot
                card_roi = NormRect(cx - 0.068, cy - 0.175, cx + 0.068, cy + 0.175)
                crop = card_roi.crop(frame)
                if crop.size:
                    ch, cw = crop.shape[:2]
                    for r in self.ocr.read_text(crop):
                        if r.confidence < self.min_confidence or not r.text.strip():
                            continue
                        if r.bbox is None:
                            fx, fy = 0.5, 0.5
                        else:
                            fx = (r.bbox[0] + r.bbox[2]) / 2.0 / cw
                            fy = (r.bbox[1] + r.bbox[3]) / 2.0 / ch
                        hits.append((fx, fy, r))

            cost_val: int | None = None
            for fx, fy, r in hits:
                if fx < 0.32 and fy < 0.22:
                    v = extract_first_int(r.text)
                    if v is not None and len(r.text.strip()) <= 3:
                        cost_val = v
                        break

            title, conf, matched, score = "", 0.0, None, 0.0
            for _, fy, r in hits:
                if not (0.35 <= fy <= 0.65):
                    continue
                m, s = self.card_db.match_card(r.text, threshold=self.fuzzy_threshold)
                if s > score:
                    title, conf, matched, score = r.text, r.confidence, m, s
            effect_text = " ".join(
                r.text.strip() for _, fy, r in hits if fy >= 0.55 and r.text.strip() != title
            )
            # Single fast (no-invert-retry) gem fallback only if cost AND title both missed
            if cost_val is None and matched is None:
                cost_val = self.ocr.read_number(
                    NormRect(cx - 0.078, cy - 0.165, cx - 0.038, cy - 0.095).crop(frame),
                    retry_invert=False,
                )
            cards.append(
                HandCard(
                    index=idx,
                    total_hand_size=len(positions),
                    screen_pos=(cx, cy),
                    name_raw=title,
                    card_info=matched,
                    ocr_effect=parse_card_effect(effect_text),
                    mana_cost=cost_val if cost_val is not None and 0 <= cost_val <= 12 else None,
                    confidence=max(conf, score / 100.0) if matched else conf,
                )
            )
        if toggled:
            for card in cards:
                if card.index in toggled:
                    card.selected_for_replace = True
        return cards

    def _read_choose_options(self, frame: np.ndarray) -> list[tuple[int, str, tuple[float, float]]]:
        options: list[tuple[int, str, tuple[float, float]]] = []
        for idx, (cx, cy) in enumerate(HearthstoneLayout.CHOOSE_3_POSITIONS):
            roi = NormRect(cx - 0.075, cy - 0.05, cx + 0.075, cy + 0.17)
            text, _ = self.ocr.read_joined(roi.crop(frame), min_confidence=0.35)
            options.append((idx, text, (cx, cy)))
        return options
