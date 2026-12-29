"""Main automation loop and state machine for HSOnyx."""

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from hsonyx.config import HSOnyxConfig
from hsonyx.control.input_controller import InputController
from hsonyx.control.window import (
    find_hearthstone_window,
    focus_hearthstone_window,
    hearthstone_window_on_screen,
    macos_permission_hints,
)
from hsonyx.deck import CardDatabase
from hsonyx.models import Action, ActionType, CardType, GamePhase, GameState
from hsonyx.ocr.engine import OCREngine, create_ocr_engine
from hsonyx.strategy.shadow_priest import ShadowPriestAI
from hsonyx.vision.capture import ScreenCapturer
from hsonyx.vision.layout import HearthstoneLayout
from hsonyx.vision.state_reader import StateReader

logger = logging.getLogger(__name__)


class HSOnyxBot:
    """Runs the continuous Hearthstone Shadow Priest OCR -> Decide -> Act -> Requeue loop."""

    def __init__(
        self,
        config: HSOnyxConfig,
        capturer: ScreenCapturer | None = None,
        ocr: OCREngine | None = None,
        controller: InputController | None = None,
        card_db: CardDatabase | None = None,
        ai: ShadowPriestAI | None = None,
        state_reader: StateReader | None = None,
    ) -> None:
        self.cfg = config
        self.card_db = card_db or CardDatabase(config.deck.code)
        self.ocr = ocr or create_ocr_engine(config.ocr.backend, config.ocr.languages)
        self.capturer = capturer or ScreenCapturer(config.control.window_title)
        self.controller = controller or InputController(config.control)
        self.ai = ai or ShadowPriestAI(config.strategy)
        self.state_reader = state_reader or StateReader(
            ocr=self.ocr,
            card_db=self.card_db,
            fuzzy_threshold=config.ocr.fuzzy_threshold,
            min_confidence=config.ocr.min_confidence,
            hover_to_inspect=config.ocr.hover_to_inspect,
        )

        self.games_completed = 0
        self.prev_state: GameState | None = None
        self._last_player_minion_count: int | None = None
        self._turn_start_time: float = 0.0
        self._last_action_sig: str = ""
        self._repeated_action_count: int = 0
        self._last_game_over_counted: bool = False
        self._stop_requested: bool = False

    def stop(self) -> None:
        self._stop_requested = True

    def _update_match_tracking(self, state: GameState, action: Action) -> None:
        """Track within-match counters (deaths, Shadow spells, hero damage, repeat effects)."""
        if action.action_type == ActionType.MULLIGAN_REPLACE:
            # Remember our own toggles so a retry step clicks only the
            # symmetric difference instead of deselecting again.
            state.mulligan_toggled ^= set(action.replace_indices)
        # Friendly deaths: compare against the last PLAYER_TURN board
        # count, persisting across the opponent turn. (The old
        # player→player-only comparison missed every death inflicted
        # during the opponent's turn — i.e. most of them — so Raise
        # Dead's "≥2 deaths" condition could effectively never trigger.)
        if state.phase in (GamePhase.MULLIGAN, GamePhase.GAME_OVER):
            self._last_player_minion_count = None
        elif state.phase == GamePhase.PLAYER_TURN:
            curr_m = len(state.friendly_minions)
            if self._last_player_minion_count is not None and curr_m < self._last_player_minion_count:
                state.friendly_minions_died_count += self._last_player_minion_count - curr_m
            self._last_player_minion_count = curr_m

        if action.action_type == ActionType.TRADE_CARD:
            # Trading swaps the card for a new draw; invalidate hand order cache.
            self.state_reader.invalidate_hand_cache()
        elif action.action_type == ActionType.PLAY_CARD and action.card_index is not None:
            played = next((c for c in state.hand if c.index == action.card_index), None)
            if played:
                if (
                    played.card_info is None
                    or played.card_info.name_en == "Dark Deacon"
                ):
                    # Check CHOOSE_BANNER_ROI on the next step for C'Thun/Discover choices
                    self.state_reader.phase_detector.expect_choose_one = True
                eff = played.effective_effect
                if eff.draw_cards > 0 or eff.resurrect_friendly_minions > 0:
                    # Hand gains new card(s); re-read cleanly on next step.
                    self.state_reader.invalidate_hand_cache()
                else:
                    # Pop the played card so remaining cards keep their cached
                    # identities without re-hovering/re-OCR'ing!
                    self.state_reader.notify_card_played(action.card_index)
                # Remember minions we play: board OCR reads only attack/
                # health, so this is how later steps know an Ethereal
                # Oracle (spell damage), Voidtouched Attendant (aura) or
                # Papercraft Angel is actually on the board.
                if played.card_info is not None and played.card_info.card_type == CardType.MINION:
                    state.tracked_friendly_minions.append(played.card_info)
                if played.card_info is not None and played.card_info.card_type == CardType.WEAPON:
                    state.tracked_weapon_name = played.card_info.name_en
                if eff.damage_enemy_hero > 0 or eff.damage_both_heroes > 0:
                    state.hero_damage_dealt_this_turn += eff.damage_enemy_hero + eff.damage_both_heroes
                    state.any_hero_damaged_this_turn = True
                if eff.damage_self_hero > 0:
                    state.any_hero_damaged_this_turn = True
                if played.is_shadow_spell:
                    state.shadow_spells_cast_this_turn += 1
                    if eff.repeats_on_next_shadow and eff.draw_cards > 0:
                        state.pending_repeat_foresight += 1
                    elif eff.repeats_on_next_shadow and eff.damage_random_enemy > 0:
                        state.pending_repeat_flay += 1
                    else:
                        if state.pending_repeat_foresight > 0:
                            state.pending_repeat_foresight -= 1
                        if state.pending_repeat_flay > 0:
                            state.pending_repeat_flay -= 1

        if action.action_type in (ActionType.ATTACK, ActionType.HERO_POWER):
            if action.target_pos and action.target_pos[1] < 0.25:
                state.any_hero_damaged_this_turn = True
                state.hero_damage_dealt_this_turn += 2

    def step(self) -> tuple[GameState, Action]:
        """Execute a single perceive -> plan -> act cycle."""
        # On macOS the game may live on another Space (fullscreen): if the
        # user switched away, captures would read the wrong app forever.
        # Bring the game back to the current Space before reading.
        if not self.cfg.control.dry_run and hearthstone_window_on_screen(
            self.cfg.control.window_title
        ) is False:
            # Space-switch animation takes ~1s; clicks/captures during it
            # land on the transition (white frames, dropped clicks), which
            # made deck-select Play clicks silently miss. Wait and verify.
            for _ in range(3):
                logger.warning("Hearthstone is not on the current Space/screen; refocusing it.")
                focus_hearthstone_window(self.cfg.control.window_title)
                time.sleep(0.9)
                if hearthstone_window_on_screen(self.cfg.control.window_title) is not False:
                    break
        t_step = time.monotonic()
        frame, bounds = self.capturer.grab()

        def _hover_capture(norm_pos: tuple[float, float]):
            self.controller.move_to(norm_pos, bounds)
            time.sleep(self.cfg.ocr.hover_delay_sec)
            hframe, _ = self.capturer.grab(bounds)
            return hframe

        hover_fn = _hover_capture if (self.cfg.ocr.hover_to_inspect and not self.cfg.control.dry_run) else None
        state = self.state_reader.read_state(
            frame,
            hover_capture_fn=hover_fn,
            previous_state=self.prev_state,
        )
        # Clear one-shot Discover/Choose check after the frame right after playing it
        self.state_reader.phase_detector.expect_choose_one = False
        # First mulligan sighting may be mid deal-animation (cards still
        # flying in so NONE of the cards decoded). Re-read once quickly
        # only when every option looks unreadable — avoid stalling when
        # cards already decoded cleanly.
        if (
            state.phase == GamePhase.MULLIGAN
            and (self.prev_state is None or self.prev_state.phase != GamePhase.MULLIGAN)
            and state.mulligan_options
            and all(c.effective_cost >= 99 and c.card_info is None for c in state.mulligan_options)
        ):
            logger.info("Mulligan cards unreadable (likely mid-animation); waiting 0.35s to re-read.")
            time.sleep(0.35)
            frame, bounds = self.capturer.grab()
            settled = self.state_reader.read_state(
                frame,
                hover_capture_fn=hover_fn,
                previous_state=self.prev_state,
            )
            if settled.phase == GamePhase.MULLIGAN:
                state = settled
            else:
                logger.warning(
                    "Settle re-read returned %s; keeping the first mulligan read.", settled.phase.value
                )
        read_ms = (time.monotonic() - t_step) * 1000.0
        playable_cnt = sum(1 for c in state.hand if c.playable)
        logger.info(
            "Phase=%s (read=%.0fms, mana=%d/%d, hand=%d/%d playable, board=%d/%d, win='%s' %dx%d @%d,%d)",
            state.phase.value,
            read_ms,
            state.mana_available,
            state.mana_max,
            playable_cnt,
            len(state.hand),
            len(state.friendly_board),
            len(state.enemy_board),
            bounds.title,
            bounds.width,
            bounds.height,
            bounds.left,
            bounds.top,
        )

        # Track game transitions & enforce auto-requeue / max_games
        if state.phase == GamePhase.GAME_OVER:
            if not self._last_game_over_counted:
                self.games_completed += 1
                self._last_game_over_counted = True
                logger.info("Game finished! Total games completed: %d", self.games_completed)
            if self.cfg.loop.save_debug_screenshots:
                self._dump_debug(frame, "game_over")
            time.sleep(self.cfg.loop.game_over_dismiss_delay_sec)
        elif state.phase == GamePhase.PLAYER_TURN:
            self._last_game_over_counted = False
            if self.prev_state is None or self.prev_state.phase != GamePhase.PLAYER_TURN:
                self._turn_start_time = time.monotonic()
                self._last_action_sig = ""
                self._repeated_action_count = 0
        elif state.phase in (GamePhase.MULLIGAN, GamePhase.QUEUING):
            self._last_game_over_counted = False

        # Stop requeuing when max_games reached or auto_requeue disabled
        if state.phase == GamePhase.DECK_SELECT and self.games_completed > 0:
            if not self.cfg.loop.auto_requeue:
                logger.info("auto_requeue=False; stopping at Deck Select.")
                self.stop()
                return state, Action(action_type=ActionType.WAIT, reason="auto_requeue disabled")
            if self.cfg.loop.max_games > 0 and self.games_completed >= self.cfg.loop.max_games:
                logger.info("Reached max_games=%d; stopping at Deck Select.", self.cfg.loop.max_games)
                self.stop()
                return state, Action(action_type=ActionType.WAIT, reason="max_games reached")

        action = self.ai.decide(state, deck_slot_index=self.cfg.deck.slot_index)

        # Guard against getting stuck repeating an identical action inside PLAYER_TURN
        if state.phase == GamePhase.PLAYER_TURN:
            elapsed = time.monotonic() - self._turn_start_time if self._turn_start_time else 0.0
            sig = f"{action.action_type.value}:{action.source_pos}:{action.target_pos}"
            if action.action_type not in (ActionType.END_TURN, ActionType.WAIT):
                if sig == self._last_action_sig:
                    self._repeated_action_count += 1
                else:
                    self._last_action_sig = sig
                    self._repeated_action_count = 0

                if self._repeated_action_count >= 3 or elapsed > self.cfg.loop.turn_action_timeout_sec:
                    logger.warning(
                        "Safety End Turn triggered (repeats=%d, elapsed=%.1fs).",
                        self._repeated_action_count,
                        elapsed,
                    )
                    action = Action(
                        action_type=ActionType.END_TURN,
                        target_pos=HearthstoneLayout.END_TURN_BTN,
                        reason="Safety timeout / repeated action guard",
                    )

        # Pre-action guard: a read can take 10-20s under load, during
        # which the user may switch to another Space/app. Executing the
        # now-stale action would click the wrong app (this is how mulligan
        # clicks were lost while the user was in chat). If the game is no
        # longer on screen, refocus first. On STATIC screens (mulligan /
        # deck select / game over — layouts that don't change while we
        # read) the action is still valid after refocusing, so keep it;
        # on dynamic screens (in-turn plays) discard and re-read fresh.
        if not self.cfg.control.dry_run and action.action_type != ActionType.WAIT and hearthstone_window_on_screen(
            self.cfg.control.window_title
        ) is False:
            logger.warning(
                "Hearthstone left the current Space during the read; refocusing before [%s].",
                action.action_type.value,
            )
            focus_hearthstone_window(self.cfg.control.window_title)
            time.sleep(0.9)
            if hearthstone_window_on_screen(self.cfg.control.window_title) is not False:
                # Back on the game screen: the read is at most seconds old
                # and during our own turn the board/hand cannot change
                # without us acting, so executing after refocus is safe
                # (and avoids the discard→re-read→discard freeze when the
                # user watches the terminal/log between reads).
                logger.info("Refocused; executing action [%s].", action.action_type.value)
            else:
                action = Action(action_type=ActionType.WAIT, reason="Discarded stale action after Space switch")

        # Use exact detected mulligan coordinates when replacing cards
        if action.action_type == ActionType.MULLIGAN_REPLACE and state.mulligan_options:
            for idx in action.replace_indices:
                opt = next((c for c in state.mulligan_options if c.index == idx), None)
                if opt is not None:
                    logger.info("Mulligan: clicking card #%d (%s) to replace", idx, opt.display_name)
                    self.controller.click(opt.screen_pos, bounds)
                    time.sleep(0.08)
            if action.target_pos is not None:
                # Let the last selection register before Confirm closes
                # the screen — confirming in the same instant could drop it.
                time.sleep(0.12)
                self.controller.click(action.target_pos, bounds)
        else:
            self.controller.execute(action, bounds)

        self._update_match_tracking(state, action)
        self.prev_state = state
        return state, action

    def run(self) -> None:
        """Start the main automation loop until interrupted or max_games is reached."""
        logger.info("Starting HSOnyx Shadow Priest Assistant (Deck Slot #%d)...", self.cfg.deck.slot_index)
        logger.info("IMPORTANT: Switch Hearthstone to WILD format and place Shadow Priest in Deck Slot #1 (top-left)!")
        if not self.cfg.control.dry_run:
            for hint in macos_permission_hints():
                logger.warning(hint)
            focus_hearthstone_window(self.cfg.control.window_title)
            # macOS Space switching / window-server updates can lag behind
            # `activate`; poll briefly until the game window is findable.
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                if find_hearthstone_window(self.cfg.control.window_title) is not None:
                    break
                time.sleep(0.05)

        try:
            while not self._stop_requested:
                state, action = self.step()
                if self._stop_requested:
                    break
                if state.phase in (GamePhase.OPPONENT_TURN, GamePhase.QUEUING, GamePhase.UNKNOWN):
                    time.sleep(self.cfg.loop.poll_interval_sec)
                elif action.action_type == ActionType.WAIT:
                    time.sleep(self.cfg.loop.poll_interval_sec)
        except KeyboardInterrupt:
            logger.info("Stopped by user (Ctrl+C).")
        except Exception as exc:
            logger.exception("Fatal error in HSOnyx loop: %s", exc)
            raise

    def _dump_debug(self, frame, label: str) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = Path(self.cfg.loop.debug_dir) / f"{stamp}_{label}.png"
        self.capturer.save(frame, out)
