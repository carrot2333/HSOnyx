"""Core domain models for game state, cards, entities, and actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class CardType(str, Enum):
    MINION = "minion"
    SPELL = "spell"
    WEAPON = "weapon"
    LOCATION = "location"
    HERO_POWER = "hero_power"
    UNKNOWN = "unknown"


class SpellSchool(str, Enum):
    NONE = "none"
    SHADOW = "shadow"
    OTHER = "other"


class GamePhase(str, Enum):
    UNKNOWN = "unknown"
    MAIN_MENU = "main_menu"
    DECK_SELECT = "deck_select"
    QUEUING = "queuing"
    MULLIGAN = "mulligan"
    PLAYER_TURN = "player_turn"
    OPPONENT_TURN = "opponent_turn"
    CHOOSE_ONE = "choose_one"
    GAME_OVER = "game_over"


class ActionType(str, Enum):
    PLAY_CARD = "play_card"
    ACTIVATE_LOCATION = "activate_location"
    ATTACK = "attack"
    HERO_POWER = "hero_power"
    TRADE_CARD = "trade_card"
    END_TURN = "end_turn"
    MULLIGAN_REPLACE = "mulligan_replace"
    CHOOSE_OPTION = "choose_option"
    SELECT_DECK_AND_PLAY = "select_deck_and_play"
    DISMISS_GAME_OVER = "dismiss_game_over"
    WAIT = "wait"


@dataclass
class CardEffect:
    """Structured representation of a card's gameplay effects (static or OCR-parsed)."""

    damage_enemy_hero: int = 0
    damage_both_heroes: int = 0
    damage_self_hero: int = 0
    damage_minion: int = 0
    bonus_hero_damage_if_target_dies: int = 0
    damage_random_enemy: int = 0
    aoe_enemies: int = 0
    buff_attack: int = 0
    buff_health: int = 0
    draw_cards: int = 0
    cost_reduction_drawn: int = 0
    spell_damage: int = 0
    hero_damage_aura: int = 0
    zero_cost_hero_power: bool = False
    discount_per_enemy_hero_damage: bool = False
    triggers_on_hero_damage: bool = False
    shadow_spell_aoe_weapon: bool = False
    repeats_on_next_shadow: bool = False
    spellburst_draw_spells: int = 0
    resurrect_friendly_minions: int = 0
    tradeable: bool = False
    grants_card_name: str = ""
    requires_target_friendly_minion: bool = False
    requires_target_any_minion: bool = False
    requires_target_any: bool = False
    is_targeted_location: bool = False
    raw_text: str = ""


@dataclass
class CardInfo:
    """Static metadata for a known Hearthstone card."""

    dbf_id: int
    name_en: str
    name_zh_tw: str
    name_zh_cn: str
    cost: int
    card_type: CardType
    spell_school: SpellSchool = SpellSchool.NONE
    attack: int = 0
    health: int = 0
    durability: int = 0
    text_en: str = ""
    aliases: tuple[str, ...] = ()
    effect: CardEffect = field(default_factory=CardEffect)
    mulligan_keep: bool = False
    mulligan_priority: int = 0  # higher = stronger keep

    @property
    def is_shadow_spell(self) -> bool:
        return self.card_type == CardType.SPELL and self.spell_school == SpellSchool.SHADOW

    @property
    def is_location(self) -> bool:
        return self.card_type == CardType.LOCATION


@dataclass
class HandCard:
    index: int
    total_hand_size: int
    screen_pos: tuple[float, float]  # normalized (x, y)
    name_raw: str = ""
    card_info: CardInfo | None = None
    ocr_effect: CardEffect | None = None
    mana_cost: int | None = None
    playable: bool = False
    confidence: float = 0.0

    @property
    def effective_cost(self) -> int:
        if self.mana_cost is not None:
            return self.mana_cost
        if self.card_info is not None:
            return self.card_info.cost
        return 99

    @property
    def effective_effect(self) -> CardEffect:
        if self.card_info is not None:
            return self.card_info.effect
        if self.ocr_effect is not None:
            return self.ocr_effect
        return CardEffect()

    @property
    def display_name(self) -> str:
        if self.card_info is not None:
            return self.card_info.name_en
        return self.name_raw or f"UnknownCard#{self.index}"

    @property
    def is_shadow_spell(self) -> bool:
        if self.card_info is not None:
            return self.card_info.is_shadow_spell
        text = self.effective_effect.raw_text.lower()
        return "shadow" in text or "暗影" in text


@dataclass
class BoardMinion:
    index: int
    is_friendly: bool
    screen_pos: tuple[float, float]  # normalized (x, y)
    attack: int = 0
    health: int = 0
    can_attack: bool = False
    has_taunt: bool = False
    has_divine_shield: bool = False
    name_raw: str = ""
    card_info: CardInfo | None = None
    is_location: bool = False
    location_open: bool = False
    durability: int = 0

    @property
    def display_name(self) -> str:
        if self.card_info is not None:
            return self.card_info.name_en
        return self.name_raw or ("Location" if self.is_location else f"Minion#{self.index}")


@dataclass
class HeroState:
    health: int = 30
    armor: int = 0
    attack: int = 0
    can_attack: bool = False
    screen_pos: tuple[float, float] = (0.5, 0.78)
    weapon_equipped: bool = False
    weapon_name: str = ""
    weapon_durability: int = 0
    hero_power_cost: int = 2
    hero_power_usable: bool = False
    hero_power_damage: int = 2  # Shadowform Mind Spike default
    hero_power_pos: tuple[float, float] = (0.60, 0.78)

    @property
    def effective_hp(self) -> int:
        return self.health + self.armor


@dataclass
class GameState:
    phase: GamePhase = GamePhase.UNKNOWN
    turn_number: int = 1
    mana_available: int = 0
    mana_max: int = 0
    hero_damage_dealt_this_turn: int = 0
    any_hero_damaged_this_turn: bool = False
    friendly_minions_died_count: int = 0
    shadow_spells_cast_this_turn: int = 0
    pending_repeat_foresight: int = 0
    pending_repeat_flay: int = 0
    friendly_hero: HeroState = field(default_factory=lambda: HeroState(screen_pos=(0.50, 0.78), hero_power_pos=(0.60, 0.78)))
    enemy_hero: HeroState = field(default_factory=lambda: HeroState(screen_pos=(0.50, 0.19)))
    hand: list[HandCard] = field(default_factory=list)
    friendly_board: list[BoardMinion] = field(default_factory=list)
    enemy_board: list[BoardMinion] = field(default_factory=list)
    mulligan_options: list[HandCard] = field(default_factory=list)
    choose_options: list[tuple[int, str, tuple[float, float]]] = field(default_factory=list)

    @property
    def friendly_minions(self) -> list[BoardMinion]:
        return [e for e in self.friendly_board if not e.is_location]

    @property
    def friendly_locations(self) -> list[BoardMinion]:
        return [e for e in self.friendly_board if e.is_location]

    @property
    def enemy_taunts(self) -> list[BoardMinion]:
        return [m for m in self.enemy_board if m.has_taunt and not m.is_location]

    @property
    def voidtouched_count(self) -> int:
        return sum(
            1
            for m in self.friendly_minions
            if (m.card_info and m.card_info.effect.hero_damage_aura > 0)
            or "voidtouched" in m.name_raw.lower()
            or "虛觸" in m.name_raw
            or "虚触" in m.name_raw
        )

    @property
    def spell_damage_bonus(self) -> int:
        return sum(
            m.card_info.effect.spell_damage
            for m in self.friendly_minions
            if m.card_info and m.card_info.effect.spell_damage > 0
        )

    @property
    def has_shadowcloth_needle(self) -> bool:
        return self.friendly_hero.weapon_equipped and (
            "needle" in self.friendly_hero.weapon_name.lower()
            or "針" in self.friendly_hero.weapon_name
            or "针" in self.friendly_hero.weapon_name
            or self.friendly_hero.weapon_name == ""
        )

    @property
    def has_papercraft_angel(self) -> bool:
        return any(
            (m.card_info and m.card_info.effect.zero_cost_hero_power)
            or "papercraft" in m.name_raw.lower()
            or "紙藝" in m.name_raw
            or "纸艺" in m.name_raw
            for m in self.friendly_minions
        )

    @property
    def effective_hero_power_cost(self) -> int:
        if self.has_papercraft_angel:
            return 0
        return self.friendly_hero.hero_power_cost


@dataclass
class Action:
    action_type: ActionType
    source_pos: tuple[float, float] | None = None
    target_pos: tuple[float, float] | None = None
    card_index: int | None = None
    replace_indices: list[int] = field(default_factory=list)
    score: float = 0.0
    reason: str = ""
    card_name: str = ""
