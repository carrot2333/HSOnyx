"""Tests for Shadow Priest AI: location dragging, lethal math, smart trades vs face, and mulligan."""

from hsonyx.deck import CardDatabase
from hsonyx.models import ActionType, BoardMinion, GamePhase, GameState, HandCard, HeroState
from hsonyx.strategy.evaluator import BoardEvaluator
from hsonyx.strategy.shadow_priest import ShadowPriestAI

DB = CardDatabase()


def _hand_card(name_en: str, idx: int, cost: int | None = None, playable: bool = True) -> HandCard:
    info = DB.cards_by_en[name_en.lower()]
    return HandCard(
        index=idx,
        total_hand_size=4,
        screen_pos=(0.35 + idx * 0.08, 0.91),
        name_raw=info.name_en,
        card_info=info,
        mana_cost=cost if cost is not None else info.cost,
        playable=playable,
        confidence=0.99,
    )


def _minion(
    idx: int,
    friendly: bool,
    atk: int,
    hp: int,
    pos: tuple[float, float],
    can_attack: bool = False,
    taunt: bool = False,
    name_en: str | None = None,
) -> BoardMinion:
    info = DB.cards_by_en[name_en.lower()] if name_en else None
    return BoardMinion(
        index=idx,
        is_friendly=friendly,
        screen_pos=pos,
        attack=atk,
        health=hp,
        can_attack=can_attack,
        has_taunt=taunt,
        name_raw=info.name_en if info else "",
        card_info=info,
    )


def test_location_drags_onto_friendly_minion():
    ai = ShadowPriestAI()
    loc = BoardMinion(
        index=0,
        is_friendly=True,
        screen_pos=(0.40, 0.56),
        is_location=True,
        location_open=True,
        durability=3,
        card_info=DB.cards_by_en["cathedral of atonement"],
    )
    sleepy_minion = _minion(1, True, 2, 2, (0.50, 0.56), can_attack=False, name_en="Miracle Salesman")
    ready_attendant = _minion(2, True, 1, 3, (0.60, 0.56), can_attack=True, name_en="Voidtouched Attendant")
    enemy = _minion(0, False, 4, 4, (0.50, 0.39))

    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=0,
        mana_max=3,
        friendly_board=[loc, sleepy_minion, ready_attendant],
        enemy_board=[enemy],
        friendly_hero=HeroState(health=25, hero_power_usable=False),
        enemy_hero=HeroState(health=20),
    )

    action = ai.decide(state)
    assert action.action_type == ActionType.ACTIVATE_LOCATION
    assert action.source_pos == loc.screen_pos
    # Must drag onto the READY Voidtouched Attendant, NOT empty board or enemy minion!
    assert action.target_pos == ready_attendant.screen_pos


def test_location_waits_when_no_friendly_minion():
    ai = ShadowPriestAI()
    loc = BoardMinion(
        index=0,
        is_friendly=True,
        screen_pos=(0.45, 0.56),
        is_location=True,
        location_open=True,
        durability=3,
        card_info=DB.cards_by_en["cathedral of atonement"],
    )
    enemy = _minion(0, False, 3, 2, (0.50, 0.39))
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=1,
        mana_max=3,
        hand=[_hand_card("Shadowbomber", 0)],
        friendly_board=[loc],
        enemy_board=[enemy],
        friendly_hero=HeroState(health=25, hero_power_usable=False),
        enemy_hero=HeroState(health=20),
    )
    action = ai.decide(state)
    assert action.action_type == ActionType.PLAY_CARD
    assert action.card_name == "Shadowbomber"


def test_smart_trade_vs_face_not_blind_face():
    ev = BoardEvaluator()
    ai = ShadowPriestAI()

    # Case A: Free value kill against high-attack enemy threat (5/2) while our 3/3 survives -> TRADE!
    attacker = _minion(0, True, 3, 3, (0.45, 0.56), can_attack=True)
    # Wait: 3/3 dies to 5/2, so test a 4/3 vs 2/3 (free kill? no, 4/3 lives with 1 HP vs 2/3!)
    big_attacker = _minion(0, True, 4, 4, (0.45, 0.56), can_attack=True)
    scary_enemy = _minion(0, False, 3, 3, (0.50, 0.39))
    state_trade = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=0,
        friendly_board=[big_attacker],
        enemy_board=[scary_enemy],
        friendly_hero=HeroState(health=18, hero_power_usable=False),
        enemy_hero=HeroState(health=22),
    )
    action_trade = ai.decide(state_trade)
    assert action_trade.action_type == ActionType.ATTACK
    assert action_trade.target_pos == scary_enemy.screen_pos

    # Case B: Weak 1/1 token on enemy board while enemy hero is low HP (8 HP) -> GO FACE!
    weak_token = _minion(0, False, 1, 1, (0.50, 0.39))
    state_face = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=0,
        friendly_board=[_minion(0, True, 3, 2, (0.45, 0.56), can_attack=True)],
        enemy_board=[weak_token],
        friendly_hero=HeroState(health=24, hero_power_usable=False),
        enemy_hero=HeroState(health=8, screen_pos=(0.50, 0.19)),
    )
    action_face = ai.decide(state_face)
    assert action_face.action_type == ActionType.ATTACK
    assert action_face.target_pos == state_face.enemy_hero.screen_pos

    # Also verify evaluator distinguishes both scenarios
    assert ev.score_trade(big_attacker, scary_enemy, state_trade) > ev.score_face_attack(big_attacker, state_trade)
    assert ev.score_face_attack(state_face.friendly_minions[0], state_face) > ev.score_trade(
        state_face.friendly_minions[0], weak_token, state_face
    )


def test_lethal_with_voidtouched_and_mind_blast():
    ev = BoardEvaluator()
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=4,
        mana_max=4,
        hand=[
            _hand_card("Voidtouched Attendant", 0),
            _hand_card("Mind Blast", 1),
        ],
        friendly_board=[_minion(0, True, 3, 1, (0.50, 0.56), can_attack=True)],
        enemy_board=[],
        friendly_hero=HeroState(health=20, hero_power_usable=False),
        enemy_hero=HeroState(health=10, screen_pos=(0.50, 0.19)),  # 3+1 (minion) + 5+1 (Mind Blast) = 10 lethal!
    )
    report = ev.estimate_lethal(state)
    assert report.is_lethal is True
    assert report.total_damage >= 10

    ai = ShadowPriestAI()
    action = ai.decide(state)
    assert action.card_name == "Voidtouched Attendant"


def test_mind_sear_targets_killable_minion_for_face_bonus():
    ai = ShadowPriestAI()
    fat_enemy = _minion(0, False, 3, 6, (0.42, 0.39))
    killable_enemy = _minion(1, False, 2, 2, (0.58, 0.39))
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=1,
        mana_max=3,
        hand=[_hand_card("Mind Sear", 0)],
        friendly_board=[],
        enemy_board=[fat_enemy, killable_enemy],
        friendly_hero=HeroState(health=22, hero_power_usable=False),
        enemy_hero=HeroState(health=18),
    )
    action = ai.decide(state)
    assert action.action_type == ActionType.PLAY_CARD
    assert action.card_name == "Mind Sear"
    assert action.target_pos == killable_enemy.screen_pos


def test_prevents_self_lethal_acupuncture():
    ai = ShadowPriestAI()
    state = GameState(
        phase=GamePhase.PLAYER_TURN,
        mana_available=2,
        mana_max=5,
        hand=[_hand_card("Acupuncture", 0)],
        friendly_hero=HeroState(health=4, hero_power_usable=False),
        enemy_hero=HeroState(health=20),
    )
    action = ai.decide(state)
    assert action.action_type == ActionType.END_TURN


def test_mulligan_tosses_benedictus_and_keeps_one_drop():
    ai = ShadowPriestAI()
    state = GameState(
        phase=GamePhase.MULLIGAN,
        mulligan_options=[
            _hand_card("Darkbishop Benedictus", 0),
            _hand_card("Shadowbomber", 1),
            _hand_card("Voidtouched Attendant", 2),
        ],
    )
    action = ai.decide(state)
    assert action.action_type == ActionType.MULLIGAN_REPLACE
    assert action.replace_indices == [0]
