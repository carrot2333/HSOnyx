"""Regression tests for reported bugs:

1. Mulligan screen mis-detected as PLAYER_TURN (green End Turn ROI tripped
   by opening-hand card art) -> bot never selected cards to replace.
2. First-turn / intermittent "plays nothing": mana OCR failure reported
   0/0 mana, and OCR-missed (unknown) glowing cards produced no action,
   so the AI silently ended the turn.
3. Snake Oil: data exists in the DB, but it could never be played in real
   runs because board minions carry no identity (spell_damage_bonus was
   always 0), and with no spell damage it was held forever instead of traded.
"""

import numpy as np

from hsonyx.config import ControlConfig, HSOnyxConfig
from hsonyx.control.input_controller import InputController
from hsonyx.control.window import WindowBounds
from hsonyx.deck import CardDatabase
from hsonyx.engine.bot import HSOnyxBot
from hsonyx.models import Action, ActionType, BoardMinion, GamePhase, GameState, HandCard
from hsonyx.ocr.engine import NullOCREngine, OCREngine, OCRResult
from hsonyx.strategy.shadow_priest import ShadowPriestAI
from hsonyx.vision.detector import PhaseDetector
from hsonyx.vision.layout import HearthstoneLayout
from hsonyx.vision.state_reader import StateReader

DB = CardDatabase()
AI = ShadowPriestAI()


def _card(name_en: str, idx: int = 0, playable: bool = True) -> HandCard:
    info = DB.cards_by_en[name_en.lower()]
    return HandCard(
        index=idx,
        total_hand_size=3,
        screen_pos=(0.35 + idx * 0.08, 0.91),
        name_raw=info.name_en,
        card_info=info,
        mana_cost=info.cost,
        playable=playable,
        confidence=0.99,
    )


# --- Bug 1: mulligan detection must win over a spurious green End Turn ROI ---


class _MulliganConfirmOCR(OCREngine):
    """Returns the Confirm text only for the mulligan-confirm button crop."""

    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        x1, y1, x2, y2 = HearthstoneLayout.MULLIGAN_CONFIRM_ROI.to_pixels(1280, 720)
        if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
            return [OCRResult(text="確認", confidence=0.9)]
        return []


def test_mulligan_detected_even_when_end_turn_roi_is_green():
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    x1, y1, x2, y2 = HearthstoneLayout.END_TURN_BTN_ROI.to_pixels(1280, 720)
    # Saturated card art overlapping only part of the ROI (lime sum ~0.3,
    # below the strong-button fast path): Mulligan must still win over the
    # moderate player-turn signal.
    frame[y1:y2, x1:x1 + int((x2 - x1) * 0.3)] = (0, 255, 0)
    assert PhaseDetector(_MulliganConfirmOCR()).detect(frame) == GamePhase.MULLIGAN


class _ClickRecordingController:
    def __init__(self) -> None:
        self.clicks: list[tuple[float, float]] = []
        self.actions: list[Action] = []

    def move_to(self, pos, bounds):
        pass

    def click(self, pos, bounds, button="left"):
        self.clicks.append(pos)

    def execute(self, action: Action, bounds):
        self.actions.append(action)


def test_player_turn_still_detected_when_no_mulligan_text():
    # The mulligan-first ordering must not swallow real player turns:
    # green End Turn button and no Confirm text -> PLAYER_TURN.
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    x1, y1, x2, y2 = HearthstoneLayout.END_TURN_BTN_ROI.to_pixels(1280, 720)
    frame[y1:y2, x1:x2] = (0, 255, 0)

    class _NoTextOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            return []

    assert PhaseDetector(_NoTextOCR()).detect(frame) == GamePhase.PLAYER_TURN


def test_mulligan_keeps_unknown_one_drop_by_gem_cost():
    # Unmatched OCR title but the mana gem read a cost: 1-drop kept,
    # 5-cost brick tossed (previously both looked like cost 99).
    one_drop = HandCard(index=0, total_hand_size=3, screen_pos=(0.31, 0.49), mana_cost=1)
    brick = HandCard(index=1, total_hand_size=3, screen_pos=(0.50, 0.49), mana_cost=5)
    keeper = _card("Miracle Salesman", idx=2)
    state = GameState(
        phase=GamePhase.MULLIGAN, mulligan_options=[one_drop, brick, keeper]
    )
    action = AI.decide(state)
    assert action.replace_indices == [1]


def test_tracked_spell_damage_drops_when_oracle_dies():
    # Oracle (2/3) played, then died; only Voidtouched (1/3) remains.
    oracle = DB.cards_by_en["ethereal oracle"]
    void = DB.cards_by_en["voidtouched attendant"]
    survivor = BoardMinion(index=0, is_friendly=True, screen_pos=(0.5, 0.56), attack=1, health=3)
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        friendly_board=[survivor],
        tracked_friendly_minions=[oracle, void],
    )
    assert state.spell_damage_bonus == 0
    assert state.voidtouched_count == 1


def test_bot_clicks_mulligan_cards_then_confirm():
    cfg = HSOnyxConfig()
    cfg.control.dry_run = True
    cfg.ocr.hover_to_inspect = False
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    ctrl = _ClickRecordingController()
    capturer_bounds = WindowBounds(0, 0, 1280, 720, "Hearthstone")

    class _Capturer:
        def grab(self, bounds=None):
            return frame, capturer_bounds

    bot = HSOnyxBot(cfg, capturer=_Capturer(), ocr=_MulliganConfirmOCR(), controller=ctrl)
    state, action = bot.step()
    assert state.phase == GamePhase.MULLIGAN
    assert action.action_type == ActionType.MULLIGAN_REPLACE
    # Every card is clicked to select it for replacement, then Confirm.
    # (Blank-frame OCR matches nothing, so the unknown-cost-99 rule tosses all.)
    assert ctrl.clicks[:3] == HearthstoneLayout.mulligan_positions(3)
    assert ctrl.clicks[3] == HearthstoneLayout.MULLIGAN_CONFIRM_BTN


def test_input_controller_mulligan_fallback_uses_3_card_layout():
    ctrl = InputController(ControlConfig(dry_run=True))
    clicks: list[tuple[float, float]] = []
    ctrl.click = lambda pos, bounds, button="left": clicks.append(pos)  # type: ignore[method-assign]
    bounds = WindowBounds(0, 0, 1280, 720, "Hearthstone")
    ctrl.execute(
        Action(action_type=ActionType.MULLIGAN_REPLACE, replace_indices=[0, 2],
               target_pos=HearthstoneLayout.MULLIGAN_CONFIRM_BTN),
        bounds,
    )
    positions3 = HearthstoneLayout.mulligan_positions(3)
    assert clicks[0] == positions3[0]
    assert clicks[1] == positions3[2]


# --- Bug 2: first turn plays nothing ---


def test_mana_ocr_failure_infers_first_turn_mana_not_zero():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB)
    state = reader.read_state(
        np.zeros((720, 1280, 3), dtype=np.uint8), phase=GamePhase.PLAYER_TURN
    )
    assert (state.mana_available, state.mana_max) == (1, 1)
    assert state.mana_known is False


def test_strategy_plays_glowing_one_drop_when_mana_unknown():
    # Mana OCR failed (0 available, unknown) but the client glows the
    # 1-drop green: it IS playable, so play it instead of passing.
    bomber = _card("Shadowbomber")
    bomber.glow_ratio = 0.096  # measured true-glow level
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=0,
        mana_max=0,
        mana_known=False,
        hand=[bomber],
    )
    action = AI.decide(state)
    assert action.action_type == ActionType.PLAY_CARD
    assert action.card_name == "Shadowbomber"


def test_strategy_blocks_weak_glow_unaffordable_known_card():
    # Green-art false glow (measured ~0.068) on an identified 4-cost card
    # with inferred mana=1: don't waste drags trying to play it.
    felwing = _card("Frenzied Felwing")
    felwing.playable = True
    felwing.glow_ratio = 0.068
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=1,
        mana_max=1,
        mana_known=False,
        hand=[felwing],
    )
    assert AI.decide(state).action_type == ActionType.END_TURN


def test_strategy_plays_unidentified_glowing_card():
    # Hover OCR missed the card entirely (unknown, cost 99) but it glows.
    unknown = HandCard(
        index=0, total_hand_size=3, screen_pos=(0.4, 0.91),
        card_info=None, mana_cost=None, playable=True,
    )
    state = GameState(
        phase=GamePhase.PLAYER_TURN, mana_available=1, mana_max=1, hand=[unknown]
    )
    action = AI.decide(state)
    assert action.action_type == ActionType.PLAY_CARD
    assert action.card_index == 0


def test_strategy_still_respects_known_mana_and_cost():
    # Known mana=1, known 4-cost card, no glow: must NOT be played.
    oracle = _card("Ethereal Oracle", playable=False)
    state = GameState(
        phase=GamePhase.PLAYER_TURN, mana_available=1, mana_max=1, hand=[oracle]
    )
    assert AI.decide(state).action_type == ActionType.END_TURN


# --- Bug 3: Snake Oil ---


def test_snake_oil_data_exists_and_matches_zh():
    info, score = DB.match_card("蛇油")
    assert info is not None and info.name_en == "Snake Oil" and score == 100.0


def test_snake_oil_fires_with_tracked_oracle_spell_damage():
    # Real-run shape: board minion OCR'd as bare 2/3 (no card_info), but the
    # bot played Ethereal Oracle itself, so tracked identity gives spell dmg.
    oracle = DB.cards_by_en["ethereal oracle"]
    board_2_3 = BoardMinion(index=0, is_friendly=True, screen_pos=(0.5, 0.56), attack=2, health=3)
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=1,
        mana_max=4,
        hand=[_card("Snake Oil")],
        friendly_board=[board_2_3],
        tracked_friendly_minions=[oracle],
    )
    assert state.spell_damage_bonus == 1
    action = AI.decide(state)
    assert action.action_type == ActionType.PLAY_CARD
    assert action.card_name == "Snake Oil"
    assert action.target_pos == HearthstoneLayout.ENEMY_HERO_POS


def test_snake_oil_trades_without_spell_damage():
    state = GameState(
        phase=GamePhase.PLAYER_TURN, mana_available=1, mana_max=4, hand=[_card("Snake Oil")]
    )
    action = AI.decide(state)
    assert action.action_type == ActionType.TRADE_CARD
    assert action.target_pos == HearthstoneLayout.FRIENDLY_DECK_POS


def test_targeted_unknown_card_not_dragged_without_any_minion():
    from hsonyx.models import CardEffect as _CE

    targeted = HandCard(
        index=0, total_hand_size=3, screen_pos=(0.4, 0.91),
        card_info=None, mana_cost=1, playable=True, glow_ratio=0.1,
        ocr_effect=_CE(requires_target_any_minion=True),
    )
    empty = GameState(phase=GamePhase.PLAYER_TURN, mana_available=1, mana_max=1, hand=[targeted])
    assert AI.decide(empty).action_type == ActionType.END_TURN
    friend = BoardMinion(index=0, is_friendly=True, screen_pos=(0.5, 0.56), attack=2, health=2)
    with_target = GameState(
        phase=GamePhase.PLAYER_TURN, mana_available=1, mana_max=1,
        hand=[targeted], friendly_board=[friend],
    )
    assert AI.decide(with_target).action_type == ActionType.PLAY_CARD


def test_raise_dead_waits_for_two_deaths():
    # 3-card hand so the low-hand override (allow at 1 death) doesn't apply.
    hand = [_card("Raise Dead", idx=0), _card("Ethereal Oracle", idx=1), _card("Ethereal Oracle", idx=2)]
    base = dict(phase=GamePhase.PLAYER_TURN, mana_available=1, mana_max=3, hand=hand)
    assert AI.decide(GameState(friendly_minions_died_count=1, **base)).action_type == ActionType.END_TURN
    assert AI.decide(GameState(friendly_minions_died_count=2, **base)).action_type == ActionType.PLAY_CARD


def test_death_tracking_counts_opponent_turn_kills():
    from hsonyx.config import HSOnyxConfig as _Cfg
    from hsonyx.models import Action as _Action
    from hsonyx.ocr.engine import NullOCREngine as _Null

    class _Cap:
        def grab(self, bounds=None):
            return np.zeros((10, 10, 3), dtype=np.uint8), WindowBounds(0, 0, 1280, 720, "Hearthstone")

    class _Ctrl:
        def move_to(self, pos, bounds): pass
        def click(self, pos, bounds, button="left"): pass
        def execute(self, action, bounds): pass

    cfg = _Cfg(); cfg.control.dry_run = True; cfg.ocr.hover_to_inspect = False
    bot = HSOnyxBot(cfg, capturer=_Cap(), ocr=_Null(), controller=_Ctrl())
    wait = _Action(action_type=ActionType.WAIT)

    def minion(i):
        return BoardMinion(index=i, is_friendly=True, screen_pos=(0.4 + i * 0.1, 0.56), attack=1, health=1)

    s1 = GameState(phase=GamePhase.PLAYER_TURN, friendly_board=[minion(0), minion(1)])
    bot._update_match_tracking(s1, wait)
    s2 = GameState(phase=GamePhase.OPPONENT_TURN, friendly_minions_died_count=s1.friendly_minions_died_count)
    bot._update_match_tracking(s2, wait)  # opponent killed one during their turn
    s3 = GameState(phase=GamePhase.PLAYER_TURN, friendly_board=[minion(0)], friendly_minions_died_count=s2.friendly_minions_died_count)
    bot._update_match_tracking(s3, wait)
    assert s3.friendly_minions_died_count == 1
    s4 = GameState(phase=GamePhase.PLAYER_TURN, friendly_board=[], friendly_minions_died_count=s3.friendly_minions_died_count)
    bot._update_match_tracking(s4, wait)
    assert s4.friendly_minions_died_count == 2


def test_attack_action_drags_attacker_onto_target():
    ctrl = InputController(ControlConfig(dry_run=True))
    drags: list[tuple] = []
    ctrl.drag = lambda s, e, b: drags.append((s, e))  # type: ignore[method-assign]
    ctrl.park_cursor = lambda b: None  # type: ignore[method-assign]
    bounds = WindowBounds(0, 0, 1280, 720, "Hearthstone")
    ctrl.execute(
        Action(action_type=ActionType.ATTACK, source_pos=(0.4, 0.56), target_pos=(0.5, 0.19)),
        bounds,
    )
    assert drags == [((0.4, 0.56), (0.5, 0.19))]


def test_tracked_minions_reset_on_new_mulligan():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB)
    prev = GameState(
        phase=GamePhase.PLAYER_TURN,
        tracked_friendly_minions=[DB.cards_by_en["ethereal oracle"]],
        friendly_minions_died_count=3,
    )
    state = reader.read_state(
        np.zeros((720, 1280, 3), dtype=np.uint8),
        phase=GamePhase.MULLIGAN,
        previous_state=prev,
    )
    assert state.tracked_friendly_minions == []
    assert state.friendly_minions_died_count == 0


def test_tracked_minions_carry_over_within_game():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB)
    oracle = DB.cards_by_en["ethereal oracle"]
    prev = GameState(phase=GamePhase.OPPONENT_TURN, tracked_friendly_minions=[oracle])
    state = reader.read_state(
        np.zeros((720, 1280, 3), dtype=np.uint8),
        phase=GamePhase.PLAYER_TURN,
        previous_state=prev,
    )
    assert state.tracked_friendly_minions == [oracle]


# --- Real-client frame measurements (1512x949, winter board skin) ---
# These encode the layout/OCR facts measured from actual gameplay frames:
# End Turn button at the right edge, deck stack mid-right, parchment board
# saturating ~85-110 (phantom minions), hand fan visible strips, hover
# preview in a fixed side anchor, Shadowcloth Needle costing (1).


def test_measured_layout_positions():
    assert HearthstoneLayout.END_TURN_BTN == (0.85, 0.46)
    assert HearthstoneLayout.FRIENDLY_DECK_POS == (0.90, 0.60)


def test_shadowcloth_needle_costs_one_on_live_client():
    assert DB.cards_by_en["shadowcloth needle"].cost == 1


def test_live_zh_tw_name_plate_aliases():
    # Name plates as actually rendered/OCR'd on the live client.
    for text, expected in [
        ("心靈烙印", "Mind Sear"),
        ("黑暗輔祭", "Dark Deacon"),
        ("暗影炸彈手", "Shadowbomber"),
        ("長老真言：預見", "Elder Word: Foresight"),
        ("以太先知", "Ethereal Oracle"),
        ("發狂的魔翼", "Frenzied Felwing"),
    ]:
        info, _ = DB.match_card(text)
        assert info is not None and info.name_en == expected, text


def test_default_delays_are_fast():
    cfg = HSOnyxConfig.load()
    assert cfg.ocr.hover_delay_sec <= 0.2
    assert cfg.control.move_duration_sec <= 0.12
    assert cfg.control.action_delay_sec <= 0.25
    assert cfg.loop.poll_interval_sec <= 0.35


def test_mulligan_detected_despite_greyed_end_turn_button():
    # Real mulligan screen: End Turn button is present but GREYED (its
    # 結束回合 text still OCRs), lime ≈ 0; the glowing blue 確定 confirm
    # button is the reliable signal. Detector must say MULLIGAN.
    class _MulliganOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            for roi, txt in (
                (HearthstoneLayout.MULLIGAN_CONFIRM_ROI, "確定"),
                (HearthstoneLayout.END_TURN_BTN_TEXT_ROI, "結束回合"),
            ):
                x1, y1, x2, y2 = roi.to_pixels(1280, 720)
                if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                    return [OCRResult(text=txt, confidence=0.95)]
            return []

    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    x1, y1, x2, y2 = HearthstoneLayout.MULLIGAN_CONFIRM_ROI.to_pixels(1280, 720)
    frame[y1:y2, x1:x2] = (255, 100, 0)  # glowing blue confirm button
    assert PhaseDetector(_MulliganOCR()).detect(frame) == GamePhase.MULLIGAN


def test_mulligan_count_three_cards():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    for cx in (0.30, 0.505, 0.71):
        x0 = int((cx - 0.065) * 1280)
        frame[int(0.30 * 720):int(0.62 * 720), x0:x0 + int(0.13 * 1280)] = (0, 200, 255)
    assert reader._estimate_mulligan_count(frame) == 3


def test_mulligan_count_four_cards_when_going_second():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    for cx in (0.28, 0.427, 0.573, 0.72):
        x0 = int((cx - 0.065) * 1280)
        frame[int(0.30 * 720):int(0.62 * 720), x0:x0 + int(0.13 * 1280)] = (0, 200, 255)
    assert reader._estimate_mulligan_count(frame) == 4


def test_deck_select_fast_path_uses_few_ocr_calls():
    class _CountingOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            x1, y1, x2, y2 = HearthstoneLayout.DECK_PLAY_BTN_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="開始", confidence=0.9)]
            return []

    ocr = _CountingOCR()
    # Saturated blue-grey fill (sat>45 so the grey-screen path is skipped,
    # lime=0 so the player-turn fast path is skipped).
    frame = np.full((720, 1280, 3), (150, 150, 200), dtype=np.uint8)
    assert PhaseDetector(ocr).detect(frame) == GamePhase.DECK_SELECT
    assert ocr.calls <= 2  # game-over check + deck-play text; no fallthrough


def test_mulligan_full_card_ocr_reads_options():
    class _CardOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            if image.shape[0] > 200:  # full-card crop (others are small ROIs)
                return [
                    OCRResult(text="1", confidence=0.95, bbox=(5, 5, 20, 25)),
                    OCRResult(text="暗影布縫針", confidence=0.9, bbox=(40, 110, 140, 135)),
                ]
            return []

    reader = StateReader(ocr=_CardOCR(), card_db=DB)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    for cx in (0.30, 0.505, 0.71):
        x0 = int((cx - 0.065) * 1280)
        frame[int(0.30 * 720):int(0.62 * 720), x0:x0 + int(0.13 * 1280)] = (255, 255, 255)
    options = reader._read_mulligan(frame)
    assert len(options) == 3
    for opt in options:
        assert opt.card_info is not None and opt.card_info.name_en == "Shadowcloth Needle"
        assert opt.effective_cost == 1


def test_mulligan_toggle_only_clicks_difference():
    # Desired replace = {0} (Benedictus). Card 0 already selected from a
    # previous step, card 1 (keeper) wrongly selected too. The bot must
    # click ONLY card 1 (to deselect it) — re-clicking card 0 would
    # toggle it back off.
    bene = _card("Darkbishop Benedictus", idx=0)
    bene.selected_for_replace = True
    keeper = _card("Miracle Salesman", idx=1)
    keeper.selected_for_replace = True
    needle = _card("Shadowcloth Needle", idx=2)
    state = GameState(phase=GamePhase.MULLIGAN, mulligan_options=[bene, keeper, needle])
    action = AI.decide(state)
    assert action.action_type == ActionType.MULLIGAN_REPLACE
    assert action.replace_indices == [1]


def test_opponent_turn_tolerates_dropped_first_glyph():
    # OCR measured reading 敵方回合 as 方回合 — must still classify opponent.
    class _BtnOCR2(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            x1, y1, x2, y2 = HearthstoneLayout.END_TURN_BTN_TEXT_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="方回合", confidence=0.99)]
            return []

    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    assert PhaseDetector(_BtnOCR2()).detect(frame) == GamePhase.OPPONENT_TURN


def test_hero_power_used_when_no_better_play_and_free_with_papercraft():
    from hsonyx.models import HeroState as _HS

    # No cards: usable hero power at 2 mana -> fire at enemy hero.
    state = GameState(
        phase=GamePhase.PLAYER_TURN, mana_available=2, mana_max=2, hand=[],
        friendly_hero=_HS(health=30, hero_power_usable=True, hero_power_pos=HearthstoneLayout.HERO_POWER_POS),
        enemy_hero=_HS(health=30),
    )
    action = AI.decide(state)
    assert action.action_type == ActionType.HERO_POWER
    assert action.target_pos == HearthstoneLayout.ENEMY_HERO_POS
    # Papercraft tracked on board -> 0-cost power usable at 0 mana.
    papercraft = BoardMinion(
        index=0, is_friendly=True, screen_pos=(0.5, 0.56), attack=2, health=3,
        card_info=DB.cards_by_en["papercraft angel"],
    )
    state0 = GameState(
        phase=GamePhase.PLAYER_TURN, mana_available=0, mana_max=2, hand=[],
        friendly_board=[papercraft],
        friendly_hero=_HS(health=30, hero_power_usable=True, hero_power_pos=HearthstoneLayout.HERO_POWER_POS),
        enemy_hero=_HS(health=30),
    )
    assert AI.decide(state0).action_type == ActionType.HERO_POWER


def test_end_turn_when_nothing_to_do():
    state = GameState(phase=GamePhase.PLAYER_TURN, mana_available=0, mana_max=1, hand=[])
    action = AI.decide(state)
    assert action.action_type == ActionType.END_TURN
    assert action.target_pos == HearthstoneLayout.END_TURN_BTN


def test_mulligan_settle_reread_fallback_keeps_first_read():
    # If the settle re-read comes back UNKNOWN (transition frame), the bot
    # must keep the first valid mulligan read and still click — not loop.
    import hsonyx.engine.bot as bot_mod

    cfg = HSOnyxConfig(); cfg.control.dry_run = True; cfg.ocr.hover_to_inspect = False
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)

    class _Cap:
        def grab(self, bounds=None):
            return frame, WindowBounds(0, 0, 1280, 720, "Hearthstone")

    class _Ctrl:
        def __init__(self): self.clicks = []
        def move_to(self, pos, bounds): pass
        def click(self, pos, bounds, button="left"): self.clicks.append(pos)
        def execute(self, action, bounds): pass

    ctrl = _Ctrl()
    bot = HSOnyxBot(cfg, capturer=_Cap(), ocr=NullOCREngine(), controller=ctrl)
    bene = _card("Darkbishop Benedictus", idx=0)
    mull_state = GameState(phase=GamePhase.MULLIGAN, mulligan_options=[bene])
    reads = iter([mull_state, GameState(phase=GamePhase.UNKNOWN)])
    bot.state_reader.read_state = lambda *a, **k: next(reads)  # type: ignore[method-assign]
    orig_on = bot_mod.hearthstone_window_on_screen
    orig_focus = bot_mod.focus_hearthstone_window
    bot_mod.hearthstone_window_on_screen = lambda t="Hearthstone": True
    bot_mod.focus_hearthstone_window = lambda t="Hearthstone": True
    try:
        bot.step()
    finally:
        bot_mod.hearthstone_window_on_screen = orig_on
        bot_mod.focus_hearthstone_window = orig_focus
    # Card click + confirm click happened despite the UNKNOWN re-read.
    assert (0.3, 0.46) in ctrl.clicks or bene.screen_pos in ctrl.clicks
    assert HearthstoneLayout.MULLIGAN_CONFIRM_BTN in ctrl.clicks


def _bot_with_fakes():
    # dry_run=False so the pre-action Space guard is actually exercised
    # (controller/capturer are fakes, so no real mouse/screen is touched).
    cfg = HSOnyxConfig(); cfg.control.dry_run = False; cfg.ocr.hover_to_inspect = False
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)

    class _Cap:
        def grab(self, bounds=None):
            return frame, WindowBounds(0, 0, 1280, 720, "Hearthstone")

    class _Ctrl:
        def __init__(self): self.clicks = []; self.actions = []
        def move_to(self, pos, bounds): pass
        def click(self, pos, bounds, button="left"): self.clicks.append(pos)
        def execute(self, action, bounds): self.actions.append(action)

    ctrl = _Ctrl()
    bot = HSOnyxBot(cfg, capturer=_Cap(), ocr=NullOCREngine(), controller=ctrl)
    return bot, ctrl


def test_pre_action_guard_keeps_static_mulligan_action_after_refocus():
    import hsonyx.engine.bot as bot_mod

    bot, ctrl = _bot_with_fakes()
    bene = _card("Darkbishop Benedictus", idx=0)
    mull_state = GameState(phase=GamePhase.MULLIGAN, mulligan_options=[bene])
    reads = iter([mull_state, GameState(phase=GamePhase.UNKNOWN)])
    bot.state_reader.read_state = lambda *a, **k: next(reads)  # type: ignore[method-assign]
    # step-start: on screen; pre-action: switched away; post-focus: back.
    seq = iter([True, False, True])
    orig_on, orig_focus = bot_mod.hearthstone_window_on_screen, bot_mod.focus_hearthstone_window
    bot_mod.hearthstone_window_on_screen = lambda t="Hearthstone": next(seq)  # type: ignore[misc]
    bot_mod.focus_hearthstone_window = lambda t="Hearthstone": True  # type: ignore[misc]
    try:
        bot.step()
    finally:
        bot_mod.hearthstone_window_on_screen, bot_mod.focus_hearthstone_window = orig_on, orig_focus
    assert bene.screen_pos in ctrl.clicks
    assert HearthstoneLayout.MULLIGAN_CONFIRM_BTN in ctrl.clicks


def test_pre_action_guard_discards_dynamic_action_when_still_offscreen():
    import hsonyx.engine.bot as bot_mod
    from hsonyx.models import Action as _A

    bot, ctrl = _bot_with_fakes()
    player_state = GameState(phase=GamePhase.PLAYER_TURN, mana_available=1, mana_max=1)
    bot.state_reader.read_state = lambda *a, **k: player_state  # type: ignore[method-assign]
    bot.ai.decide = lambda state, deck_slot_index=1: _A(  # type: ignore[method-assign]
        action_type=ActionType.PLAY_CARD, source_pos=(0.4, 0.91),
        target_pos=(0.5, 0.55), card_index=0, card_name="X",
    )
    seq = iter([True, False, False])  # start ok, pre-action gone, still gone after focus
    orig_on, orig_focus = bot_mod.hearthstone_window_on_screen, bot_mod.focus_hearthstone_window
    bot_mod.hearthstone_window_on_screen = lambda t="Hearthstone": next(seq)  # type: ignore[misc]
    bot_mod.focus_hearthstone_window = lambda t="Hearthstone": True  # type: ignore[misc]
    try:
        bot.step()
    finally:
        bot_mod.hearthstone_window_on_screen, bot_mod.focus_hearthstone_window = orig_on, orig_focus
    assert ctrl.clicks == []
    assert ctrl.actions and ctrl.actions[-1].action_type == ActionType.WAIT


def test_mulligan_toggled_history_marks_selected():
    class _CardOCR3(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            if image.shape[0] > 200:
                return [OCRResult(text="1", confidence=0.95, bbox=(5, 5, 20, 25)),
                        OCRResult(text="暗影布縫針", confidence=0.9, bbox=(40, 110, 140, 135))]
            return []

    reader = StateReader(ocr=_CardOCR3(), card_db=DB)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    for cx in (0.30, 0.505, 0.71):
        x0 = int((cx - 0.065) * 1280)
        frame[int(0.30 * 720):int(0.62 * 720), x0:x0 + int(0.13 * 1280)] = (0, 200, 255)
    options = reader._read_mulligan(frame, toggled={0, 2})
    assert [o.selected_for_replace for o in options] == [True, False, True]


def test_mulligan_dark_card_not_false_flagged_selected():
    # Saturation-based selection detection was removed (it false-flagged
    # naturally dark cards). Without tracked toggles, nothing is flagged.
    class _CardOCR2(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            if image.shape[0] > 200:
                return [
                    OCRResult(text="1", confidence=0.95, bbox=(5, 5, 20, 25)),
                    OCRResult(text="暗影布縫針", confidence=0.9, bbox=(40, 110, 140, 135)),
                ]
            return []

    reader = StateReader(ocr=_CardOCR2(), card_db=DB)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    for i, cx in enumerate((0.30, 0.505, 0.71)):
        x0 = int((cx - 0.065) * 1280)
        color = (128, 128, 128) if i == 1 else (0, 200, 255)
        frame[int(0.30 * 720):int(0.62 * 720), x0:x0 + int(0.13 * 1280)] = color
    options = reader._read_mulligan(frame)
    assert [o.selected_for_replace for o in options] == [False, False, False]


def test_english_victory_continue_and_confirm_keywords():
    # EN client: VICTORY! banner (tight ROI), Click to continue (grey
    # path), Confirm + Opening Hand (mulligan blue gate).
    def make_stub(mapping):
        class _Stub(OCREngine):
            def read_text(self, image: np.ndarray) -> list[OCRResult]:
                for roi, txt in mapping:
                    x1, y1, x2, y2 = roi.to_pixels(1280, 720)
                    if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                        return [OCRResult(text=txt, confidence=0.95)]
                return []
        return _Stub()

    grey = np.full((720, 1280, 3), (120, 120, 120), dtype=np.uint8)
    det = PhaseDetector(make_stub([(HearthstoneLayout.GAME_OVER_TEXT_ROI, "VICTORY!")]))
    assert det.detect(grey) == GamePhase.GAME_OVER
    det = PhaseDetector(make_stub([(HearthstoneLayout.GAME_OVER_CONTINUE_ROI, "Click to continue")]))
    assert det.detect(grey) == GamePhase.GAME_OVER
    # Simplified Chinese victory word via the same tight ROI.
    det = PhaseDetector(make_stub([(HearthstoneLayout.GAME_OVER_TEXT_ROI, "胜利!")]))
    assert det.detect(grey) == GamePhase.GAME_OVER
    # EN mulligan: glowing blue confirm button + Confirm text.
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    x1, y1, x2, y2 = HearthstoneLayout.MULLIGAN_CONFIRM_ROI.to_pixels(1280, 720)
    frame[y1:y2, x1:x2] = (255, 100, 0)
    det = PhaseDetector(make_stub([
        (HearthstoneLayout.MULLIGAN_CONFIRM_ROI, "Confirm"),
        (HearthstoneLayout.MULLIGAN_BANNER_ROI, "Your Opening Hand"),
    ]))
    assert det.detect(frame) == GamePhase.MULLIGAN


def test_defeat_banner_screen_detected():
    # Greyed defeat board: 落敗！ banner below the tight victory ROI and
    # the continue prompt covered — banner-word check must classify it.
    class _DefeatOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            x1, y1, x2, y2 = HearthstoneLayout.GAME_OVER_BANNER_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="落敗！", confidence=0.9)]
            return []

    frame = np.full((720, 1280, 3), (120, 120, 120), dtype=np.uint8)  # grey board
    assert PhaseDetector(_DefeatOCR()).detect(frame) == GamePhase.GAME_OVER


def test_rank_shield_screen_detected_via_ribbon():
    # Rank shield screen: continue prompt covered by a hover tooltip,
    # but the 白金 ribbon is readable.
    class _RankOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            x1, y1, x2, y2 = HearthstoneLayout.GAME_OVER_BANNER_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="白金 8", confidence=0.9)]
            return []

    frame = np.full((720, 1280, 3), (120, 120, 120), dtype=np.uint8)
    assert PhaseDetector(_RankOCR()).detect(frame) == GamePhase.GAME_OVER


def test_game_over_click_to_continue_screen_detected():
    # Post-game greyed board shows 點擊以繼續 (OCR-lossy: 點撃以續); the
    # detector must still classify it GAME_OVER or requeue stalls forever.
    class _ContinueOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            x1, y1, x2, y2 = HearthstoneLayout.GAME_OVER_CONTINUE_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="點撃以續", confidence=0.87)]
            return []

    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    assert PhaseDetector(_ContinueOCR()).detect(frame) == GamePhase.GAME_OVER


def test_deckplay_ice_blue_does_not_trigger_deck_select():
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    x1, y1, x2, y2 = HearthstoneLayout.DECK_PLAY_BTN_ROI.to_pixels(1280, 720)
    frame[y1:y2, x1:x1 + int((x2 - x1) * 0.2)] = (255, 0, 0)  # ~0.20 blue: ice art
    phase = PhaseDetector(NullOCREngine()).detect(frame)
    assert phase != GamePhase.DECK_SELECT


def test_empty_parchment_board_has_no_phantom_minions():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB, hover_to_inspect=False)
    frame = np.full((720, 1280, 3), (140, 180, 210), dtype=np.uint8)  # tan parchment
    state = reader.read_state(frame, phase=GamePhase.PLAYER_TURN)
    assert state.friendly_board == []
    assert state.enemy_board == []


def test_opponent_turn_button_text_short_circuits():
    # 敵方回合 button text is definitive: detected even if mulligan OCR
    # would (spuriously) find 確認 on the same frame.
    class _BtnOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            for roi, txt in (
                (HearthstoneLayout.END_TURN_BTN_TEXT_ROI, "敵方回合"),
                (HearthstoneLayout.MULLIGAN_CONFIRM_ROI, "確認"),
            ):
                x1, y1, x2, y2 = roi.to_pixels(1280, 720)
                if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                    return [OCRResult(text=txt, confidence=0.9)]
            return []

    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    assert PhaseDetector(_BtnOCR()).detect(frame) == GamePhase.OPPONENT_TURN


def test_board_badges_single_combined_ocr_pass():
    class _BadgeOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            # Combined badge crop for centre (0.5, 0.56) on 1280x720:
            # NormRect(0.45, 0.575, 0.55, 0.645) -> 128x50 px.
            if image.shape[1] == 128 and image.shape[0] == 50:
                return [
                    OCRResult(text="3", confidence=0.9, bbox=(5, 10, 20, 35)),
                    OCRResult(text="5", confidence=0.9, bbox=(100, 10, 115, 35)),
                ]
            return []

    reader = StateReader(ocr=_BadgeOCR(), card_db=DB, hover_to_inspect=False)
    reader._detect_entity_centers = lambda frame, is_friendly: [(0.5, 0.56)]  # type: ignore[method-assign]
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    entities = reader._read_board_side(frame, is_friendly=False)
    assert len(entities) == 1
    assert entities[0].attack == 3
    assert entities[0].health == 5


def test_board_entity_without_badges_is_dropped():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB, hover_to_inspect=False)
    reader._detect_entity_centers = lambda frame, is_friendly: [(0.5, 0.56)]  # type: ignore[method-assign]
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    assert reader._read_board_side(frame, is_friendly=True) == []
    assert reader._read_board_side(frame, is_friendly=False) == []


def _fan_frame() -> np.ndarray:
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    for i in range(4):
        x0 = int((0.33 + i * 0.079) * 1280)
        # Pure green: bright for the fan scan and glow-positive, so the
        # hover policy (skip non-glowing cards) still inspects them.
        frame[int(0.86 * 720):, x0:x0 + int(0.09 * 1280)] = (0, 255, 0)
    return frame


def test_hand_fan_estimate_counts_four_cards():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB, hover_to_inspect=False)
    fan = reader._estimate_hand_fan(_fan_frame())
    assert fan is not None
    count, left, right = fan
    assert count == 4
    assert 0.27 < left < 0.36  # includes the -0.04 dark-first-card compensation
    assert 0.62 < right < 0.68


def test_hand_fan_trims_low_coverage_decor_tail():
    # Lit table decoration continues the bright segment past the rightmost
    # card at low column coverage; the measured right edge must trim back
    # to the card border or the last card's hover/drag point misses it.
    reader = StateReader(ocr=NullOCREngine(), card_db=DB, hover_to_inspect=False)
    frame = _fan_frame()
    frame[int(0.92 * 720):int(0.94 * 720), int(0.66 * 1280):int(0.72 * 1280)] = (0, 255, 0)
    fan = reader._estimate_hand_fan(frame)
    assert fan is not None
    count, left, right = fan
    assert count == 4
    assert right < 0.67


def test_hand_positions_use_visible_strips():
    pts = HearthstoneLayout.hand_card_positions(4, 0.33, 0.655)
    assert len(pts) == 4
    xs = [p[0] for p in pts]
    assert xs == sorted(xs)
    assert abs(xs[0] - 0.369) < 0.012
    assert abs(xs[-1] - 0.610) < 0.012
    default_pts = HearthstoneLayout.hand_card_positions(4)
    assert abs(default_pts[0][0] - 0.361) < 0.012
    assert abs(default_pts[-1][0] - 0.604) < 0.012


class _AnchorOCR(OCREngine):
    """Returns preview detections only for the tall anchor crop
    (the reader downscales it to 65% before OCR)."""

    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        if image.shape[0] > 150:
            return [
                OCRResult(text="1", confidence=0.95, bbox=(10, 10, 30, 40)),
                OCRResult(text="暗影布縫針", confidence=0.9, bbox=(60, 140, 240, 180)),
                OCRResult(text="在你施放暗影法術後", confidence=0.95, bbox=(60, 220, 260, 250)),
            ]
        return []


def test_preview_rect_locates_centre_preview_by_diff():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB, hover_to_inspect=False)
    base = np.zeros((720, 1280, 3), dtype=np.uint8)
    hover = base.copy()
    hover[200:500, 500:800] = (255, 255, 255)  # centre-bottom preview
    rect = reader._preview_rect(base, hover)
    assert rect is not None
    assert rect.x1 < 0.42 and rect.x2 > 0.58
    assert rect.y1 < 0.32 and rect.y2 > 0.65
    assert reader._preview_rect(base, base.copy()) is None


def test_hover_anchor_reads_cost_and_title_in_one_pass():
    reader = StateReader(ocr=_AnchorOCR(), card_db=DB, hover_to_inspect=True)
    base = _fan_frame()
    hover = base.copy()
    x1, y1, x2, y2 = HearthstoneLayout.PREVIEW_ANCHOR_RIGHT.to_pixels(1280, 720)
    hover[y1:y2, x1:x2] = (255, 255, 255)
    hand = reader._read_hand(base, mana_available=1, hover_capture_fn=lambda pos: hover)
    assert len(hand) == 4
    for card in hand:
        assert card.card_info is not None and card.card_info.name_en == "Shadowcloth Needle"
        assert card.mana_cost == 1
        assert card.playable is True


def test_tracked_weapon_carries_over_and_resets():
    reader = StateReader(ocr=NullOCREngine(), card_db=DB, hover_to_inspect=False)
    prev = GameState(phase=GamePhase.OPPONENT_TURN, tracked_weapon_name="Shadowcloth Needle")
    state = reader.read_state(
        np.zeros((720, 1280, 3), dtype=np.uint8),
        phase=GamePhase.PLAYER_TURN,
        previous_state=prev,
    )
    assert state.tracked_weapon_name == "Shadowcloth Needle"
    assert state.friendly_hero.weapon_equipped is True
    assert state.friendly_hero.weapon_name == "Shadowcloth Needle"
    reset = reader.read_state(
        np.zeros((720, 1280, 3), dtype=np.uint8),
        phase=GamePhase.MULLIGAN,
        previous_state=state,
    )
    assert reset.tracked_weapon_name == ""


# --- v0.3.1 regressions: speed, End Turn park direction, hand-shift cache ---


def test_safe_park_pos_is_on_right_side_near_end_turn():
    # Previously (0.12, 0.50) whipped cursor to the far left after End Turn.
    assert HearthstoneLayout.SAFE_PARK_POS[0] > 0.88
    assert HearthstoneLayout.END_TURN_BTN[0] > 0.80


def test_hand_order_cache_survives_card_play_without_rehover():
    hovers: list[tuple[float, float]] = []

    class _CountingAnchorOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            if image.shape[0] > 150:
                return [
                    OCRResult(text="1", confidence=0.95, bbox=(10, 10, 30, 40)),
                    OCRResult(text="暗影布縫針", confidence=0.9, bbox=(60, 140, 240, 180)),
                ]
            return []

    def hover_fn(pos):
        hovers.append(pos)
        hover = base.copy()
        x1, y1, x2, y2 = HearthstoneLayout.PREVIEW_ANCHOR_RIGHT.to_pixels(1280, 720)
        hover[y1:y2, x1:x2] = (255, 255, 255)
        return hover

    reader = StateReader(ocr=_CountingAnchorOCR(), card_db=DB, hover_to_inspect=True)
    base = _fan_frame()
    hand1 = reader._read_hand(base, mana_available=3, hover_capture_fn=hover_fn, turn_number=1)
    assert len(hand1) == 4
    assert len(hovers) == 4

    # Simulate playing card #0 -> hand shrinks to 3 cards at shifted positions!
    reader.notify_card_played(0)
    hovers.clear()
    base3 = np.zeros((720, 1280, 3), dtype=np.uint8)
    for i in range(3):
        x0 = int((0.37 + i * 0.079) * 1280)
        base3[int(0.86 * 720):, x0:x0 + int(0.09 * 1280)] = (0, 255, 0)
    hand2 = reader._read_hand(base3, mana_available=2, hover_capture_fn=hover_fn, turn_number=1)
    assert len(hand2) == 3
    assert hovers == []  # Zero re-hovers needed!
    assert all(c.card_info is not None and c.card_info.name_en == "Shadowcloth Needle" for c in hand2)


def test_player_turn_fast_path_skips_game_over_ocr():
    class _CountingOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            return []

    frame = np.full((720, 1280, 3), (80, 120, 180), dtype=np.uint8)  # saturated board
    x1, y1, x2, y2 = HearthstoneLayout.END_TURN_BTN_ROI.to_pixels(1280, 720)
    frame[y1:y2, x1:x2] = (0, 255, 0)  # lime End Turn button
    ocr = _CountingOCR()
    assert PhaseDetector(ocr).detect(frame) == GamePhase.PLAYER_TURN
    # Zero OCR calls on normal saturated player turns (skips GAME_OVER + CHOOSE_BANNER)!
    assert ocr.calls == 0


def test_deck_select_fast_path_uses_single_ocr_call():
    class _CountingOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            x1, y1, x2, y2 = HearthstoneLayout.DECK_PLAY_BTN_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="開始", confidence=0.95)]
            return []

    frame = np.full((720, 1280, 3), (150, 150, 200), dtype=np.uint8)
    ocr = _CountingOCR()
    assert PhaseDetector(ocr).detect(frame) == GamePhase.DECK_SELECT
    assert ocr.calls == 1


def test_hero_hp_cache_skips_ocr_on_unchanged_crop():
    class _HpOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            return [OCRResult(text="28", confidence=0.95)]

    ocr = _HpOCR()
    reader = StateReader(ocr=ocr, card_db=DB, hover_to_inspect=False)
    frame = np.full((720, 1280, 3), 100, dtype=np.uint8)
    h1 = reader._read_hero(frame, is_friendly=False)
    calls_after_first = ocr.calls
    h2 = reader._read_hero(frame, is_friendly=False)
    assert h1.health == 28 and h2.health == 28
    assert ocr.calls == calls_after_first  # cached hit!


def test_v031_timing_defaults_are_crisp():
    cfg = HSOnyxConfig.load()
    assert cfg.ocr.hover_delay_sec <= 0.10
    assert cfg.control.move_duration_sec <= 0.08
    assert cfg.control.drag_duration_sec <= 0.35
    assert cfg.control.action_delay_sec <= 0.15
    assert cfg.loop.poll_interval_sec <= 0.25
    assert cfg.loop.game_over_dismiss_delay_sec <= 0.4


# --- v0.3.2 regressions: mulligan single-pass OCR & rope-burn elimination ---


def test_mulligan_blue_confirm_beats_desaturated_game_over_ocrs():
    # Dimmed mulligan screen (sat < 45) must hit MULLIGAN in 1 OCR call
    # without wasting 3 Game Over OCR calls first.
    class _CountingMullOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            x1, y1, x2, y2 = HearthstoneLayout.MULLIGAN_CONFIRM_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="確定", confidence=0.95)]
            return []

    frame = np.full((720, 1280, 3), 60, dtype=np.uint8)  # dark desaturated board
    x1, y1, x2, y2 = HearthstoneLayout.MULLIGAN_CONFIRM_ROI.to_pixels(1280, 720)
    frame[y1:y2, x1:x2] = (255, 100, 0)  # glowing blue Confirm button
    ocr = _CountingMullOCR()
    assert PhaseDetector(ocr).detect(frame) == GamePhase.MULLIGAN
    assert ocr.calls == 1


def test_mulligan_strip_ocr_reads_all_cards_in_single_call():
    class _StripOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            w, h = image.shape[1], image.shape[0]
            # 3 cards centred across strip (approx 15%, 50%, 85% width)
            return [
                OCRResult(text="1", confidence=0.95, bbox=(int(w * 0.05), int(h * 0.05), int(w * 0.10), int(h * 0.15))),
                OCRResult(text="暗影炸彈手", confidence=0.95, bbox=(int(w * 0.07), int(h * 0.45), int(w * 0.23), int(h * 0.55))),
                OCRResult(text="2", confidence=0.95, bbox=(int(w * 0.40), int(h * 0.05), int(w * 0.45), int(h * 0.15))),
                OCRResult(text="虛觸侍從", confidence=0.95, bbox=(int(w * 0.42), int(h * 0.45), int(w * 0.58), int(h * 0.55))),
                OCRResult(text="5", confidence=0.95, bbox=(int(w * 0.74), int(h * 0.05), int(w * 0.79), int(h * 0.15))),
                OCRResult(text="黑暗主教本尼迪塔斯", confidence=0.95, bbox=(int(w * 0.76), int(h * 0.45), int(w * 0.94), int(h * 0.55))),
            ]

    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    for cx in (0.30, 0.505, 0.71):
        x0 = int((cx - 0.065) * 1280)
        frame[int(0.30 * 720):int(0.62 * 720), x0:x0 + int(0.13 * 1280)] = (200, 200, 200)
    ocr = _StripOCR()
    reader = StateReader(ocr=ocr, card_db=DB)
    opts = reader._read_mulligan(frame)
    assert ocr.calls == 1
    assert [c.card_info.name_en if c.card_info else None for c in opts] == [
        "Shadowbomber",
        "Voidtouched Attendant",
        "Darkbishop Benedictus",
    ]


def test_warm_gold_end_turn_button_detected_as_player_turn():
    # Warm gold/amber (rope-lit) End Turn button must still be PLAYER_TURN
    frame = np.full((720, 1280, 3), (80, 120, 180), dtype=np.uint8)
    x1, y1, x2, y2 = HearthstoneLayout.END_TURN_BTN_ROI.to_pixels(1280, 720)
    # BGR for warm orange-gold (~HSV hue 14)
    frame[y1:y2, x1:x2] = (20, 130, 250)
    assert PhaseDetector(NullOCREngine()).detect(frame) == GamePhase.PLAYER_TURN


def test_expect_choose_one_triggers_discover_check():
    class _DiscoverOCR(OCREngine):
        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            x1, y1, x2, y2 = HearthstoneLayout.CHOOSE_BANNER_ROI.to_pixels(1280, 720)
            if image.shape[1] == x2 - x1 and image.shape[0] == y2 - y1:
                return [OCRResult(text="選擇一項", confidence=0.95)]
            return []

    frame = np.full((720, 1280, 3), (80, 120, 180), dtype=np.uint8)
    x1, y1, x2, y2 = HearthstoneLayout.END_TURN_BTN_ROI.to_pixels(1280, 720)
    frame[y1:y2, x1:x2] = (0, 255, 0)
    det = PhaseDetector(_DiscoverOCR())
    assert det.detect(frame) == GamePhase.PLAYER_TURN  # skipped on normal turn
    det.expect_choose_one = True
    assert det.detect(frame) == GamePhase.CHOOSE_ONE  # detected right after Dark Deacon


def test_board_band_cache_skips_ocr_when_unchanged():
    class _CountingBadgeOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            return [
                OCRResult(text="2", confidence=0.9, bbox=(5, 10, 20, 35)),
                OCRResult(text="3", confidence=0.9, bbox=(100, 10, 115, 35)),
            ]

    ocr = _CountingBadgeOCR()
    reader = StateReader(ocr=ocr, card_db=DB, hover_to_inspect=False)
    reader._detect_entity_centers = lambda frame, is_friendly: [(0.5, 0.56)]  # type: ignore[method-assign]
    frame = np.full((720, 1280, 3), 90, dtype=np.uint8)
    b1 = reader._read_board_side(frame, is_friendly=True)
    calls_first = ocr.calls
    b2 = reader._read_board_side(frame, is_friendly=True)
    assert len(b1) == 1 and len(b2) == 1
    assert ocr.calls == calls_first


def test_phantom_board_blob_skips_fallback_badge_ocrs():
    class _EmptyOCR(OCREngine):
        def __init__(self) -> None:
            self.calls = 0

        def read_text(self, image: np.ndarray) -> list[OCRResult]:
            self.calls += 1
            return []

    ocr = _EmptyOCR()
    reader = StateReader(ocr=ocr, card_db=DB, hover_to_inspect=False)
    reader._detect_entity_centers = lambda frame, is_friendly: [(0.5, 0.56)]  # type: ignore[method-assign]
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    assert reader._read_board_side(frame, is_friendly=False) == []
    # Only the single combined crop ran — no 2 extra fallback calls!
    assert ocr.calls == 1

