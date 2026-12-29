"""Hearthstone deckstring decoder, Shadow Priest card database, and OCR fuzzy matcher."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable

from hsonyx.models import CardEffect, CardInfo, CardType, SpellSchool

try:
    from rapidfuzz import fuzz

    def _similarity(a: str, b: str) -> float:
        if not a or not b:
            return 0.0
        return float(max(fuzz.ratio(a, b), fuzz.partial_ratio(a, b) * 0.92))

except ImportError:  # pragma: no cover

    def _similarity(a: str, b: str) -> float:
        if not a or not b:
            return 0.0
        return SequenceMatcher(None, a, b).ratio() * 100.0


SHADOW_PRIEST_DECKSTRING = (
    "AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA"
)


@dataclass
class DecodedDeck:
    version: int
    format: int  # 1=Wild, 2=Standard, 3=Classic, 4=Twist
    heroes: list[int]
    cards: list[tuple[int, int]]  # (dbf_id, count)

    @property
    def total_cards(self) -> int:
        return sum(count for _, count in self.cards)


def decode_deckstring(deckstring: str) -> DecodedDeck:
    """Decode a base64 Hearthstone deckstring into hero and card DBF IDs."""
    raw = base64.b64decode(deckstring.strip())
    idx = 0

    def read_varint() -> int:
        nonlocal idx
        value = 0
        shift = 0
        while True:
            if idx >= len(raw):
                raise ValueError("Truncated deckstring varint")
            byte = raw[idx]
            idx += 1
            value |= (byte & 0x7F) << shift
            if not (byte & 0x80):
                return value
            shift += 7

    reserved = read_varint()
    if reserved != 0:
        raise ValueError(f"Unsupported deckstring header byte: {reserved}")
    version = read_varint()
    fmt = read_varint()

    num_heroes = read_varint()
    heroes = [read_varint() for _ in range(num_heroes)]

    cards: list[tuple[int, int]] = []
    for count in (1, 2):
        num_cards = read_varint()
        for _ in range(num_cards):
            cards.append((read_varint(), count))

    num_n = read_varint()
    for _ in range(num_n):
        dbf_id = read_varint()
        count = read_varint()
        cards.append((dbf_id, count))

    return DecodedDeck(version=version, format=fmt, heroes=heroes, cards=cards)


def build_shadow_priest_db() -> dict[int, CardInfo]:
    """Return the complete card metadata database for the Shadow Priest deck + common tokens."""
    cards: list[CardInfo] = [
        CardInfo(
            dbf_id=59223,
            name_en="Raise Dead",
            name_zh_tw="復活死者",
            name_zh_cn="亡者复生",
            cost=0,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.SHADOW,
            text_en="Deal 3 damage to your hero. Return two friendly minions that died this game to your hand.",
            aliases=("raise dead", "亡者复生", "復活死者", "起死回生"),
            effect=CardEffect(damage_self_hero=3, resurrect_friendly_minions=2, raw_text="Deal 3 damage to your hero. Return two friendly minions that died this game to your hand."),
            mulligan_keep=False,
            mulligan_priority=10,
        ),
        CardInfo(
            dbf_id=64419,
            name_en="Twilight Deceptor",
            name_zh_tw="暮光欺詐者",
            name_zh_cn="暮光欺诈者",
            cost=2,
            card_type=CardType.MINION,
            attack=2,
            health=3,
            text_en="Battlecry: If any hero took damage this turn, draw a Shadow spell.",
            aliases=("twilight deceptor", "暮光欺詐者", "暮光欺诈者"),
            effect=CardEffect(draw_cards=1, triggers_on_hero_damage=True, raw_text="Battlecry: If any hero took damage this turn, draw a Shadow spell."),
            mulligan_keep=True,
            mulligan_priority=60,
        ),
        CardInfo(
            dbf_id=64443,
            name_en="Darkbishop Benedictus",
            name_zh_tw="黑暗主教本尼迪塔斯",
            name_zh_cn="黑暗主教本尼迪塔斯",
            cost=5,
            card_type=CardType.MINION,
            attack=5,
            health=6,
            text_en="Start of Game: If the spells in your deck are all Shadow, enter Shadowform.",
            aliases=("darkbishop benedictus", "benedictus", "黑暗主教本尼迪塔斯", "本尼迪塔斯", "本尼"),
            effect=CardEffect(raw_text="Start of Game: If the spells in your deck are all Shadow, enter Shadowform."),
            mulligan_keep=False,
            mulligan_priority=0,
        ),
        CardInfo(
            dbf_id=82310,
            name_en="Cathedral of Atonement",
            name_zh_tw="贖罪大教堂",
            name_zh_cn="赎罪大教堂",
            cost=3,
            card_type=CardType.LOCATION,
            durability=3,
            text_en="Give a minion +2/+1 and draw a card.",
            aliases=("cathedral of atonement", "cathedral", "贖罪大教堂", "赎罪大教堂", "大教堂"),
            effect=CardEffect(
                buff_attack=2,
                buff_health=1,
                draw_cards=1,
                requires_target_friendly_minion=True,
                is_targeted_location=True,
                raw_text="Give a minion +2/+1 and draw a card.",
            ),
            mulligan_keep=True,
            mulligan_priority=72,
        ),
        CardInfo(
            dbf_id=545,
            name_en="Mind Blast",
            name_zh_tw="心靈震爆",
            name_zh_cn="心灵震爆",
            cost=2,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.SHADOW,
            text_en="Deal 5 damage to the enemy hero.",
            aliases=("mind blast", "心靈震爆", "心灵震爆", "震爆"),
            effect=CardEffect(damage_enemy_hero=5, raw_text="Deal 5 damage to the enemy hero."),
            mulligan_keep=False,
            mulligan_priority=25,
        ),
        CardInfo(
            dbf_id=56122,
            name_en="Frenzied Felwing",
            name_zh_tw="狂亂魔翼",
            name_zh_cn="狂暴邪翼蝠",
            cost=4,
            card_type=CardType.MINION,
            attack=3,
            health=3,
            text_en="Costs (1) less for each damage dealt to your opponent this turn.",
            aliases=("frenzied felwing", "felwing", "狂亂魔翼", "發狂的魔翼", "狂怒的魔翼", "狂暴邪翼蝠", "邪翼蝠"),
            effect=CardEffect(
                discount_per_enemy_hero_damage=True,
                raw_text="Costs (1) less for each damage dealt to your opponent this turn.",
            ),
            mulligan_keep=True,
            mulligan_priority=78,
        ),
        CardInfo(
            dbf_id=63732,
            name_en="Shadowcloth Needle",
            name_zh_tw="影布針",
            name_zh_cn="暗影布缝针",
            # Live client gem shows (1) (verified from hover preview
            # 2026-12-29); stale DB cost 2 made the AI skip it on turn 1.
            cost=1,
            card_type=CardType.WEAPON,
            attack=0,
            durability=3,
            text_en="After you cast a Shadow spell, deal 1 damage to all enemies. Lose 1 Durability.",
            aliases=("shadowcloth needle", "needle", "影布針", "暗影布缝针", "暗影布縫針", "縫針"),
            effect=CardEffect(
                shadow_spell_aoe_weapon=True,
                aoe_enemies=1,
                raw_text="After you cast a Shadow spell, deal 1 damage to all enemies. Lose 1 Durability.",
            ),
            mulligan_keep=True,
            mulligan_priority=80,
        ),
        CardInfo(
            dbf_id=64429,
            name_en="Voidtouched Attendant",
            name_zh_tw="虛觸侍從",
            name_zh_cn="虚触侍从",
            cost=2,
            card_type=CardType.MINION,
            attack=1,
            health=3,
            text_en="Both heroes take one extra damage from all sources.",
            aliases=("voidtouched attendant", "attendant", "虛觸侍從", "虚触侍从"),
            effect=CardEffect(
                hero_damage_aura=1,
                raw_text="Both heroes take one extra damage from all sources.",
            ),
            mulligan_keep=True,
            mulligan_priority=95,
        ),
        CardInfo(
            dbf_id=86621,
            name_en="Mind Sear",
            name_zh_tw="心靈灼燒",
            name_zh_cn="精神灼烧",
            cost=1,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.SHADOW,
            text_en="Deal 2 damage to a minion. If it dies, deal 3 damage to the enemy hero.",
            aliases=("mind sear", "心靈灼燒", "心靈熾印", "心靈烙印", "心灵烙印", "精神灼烧", "灼燒"),
            effect=CardEffect(
                damage_minion=2,
                bonus_hero_damage_if_target_dies=3,
                requires_target_any_minion=True,
                raw_text="Deal 2 damage to a minion. If it dies, deal 3 damage to the enemy hero.",
            ),
            mulligan_keep=True,
            mulligan_priority=75,
        ),
        CardInfo(
            dbf_id=100101,
            name_en="Miracle Salesman",
            name_zh_tw="奇蹟推銷員",
            name_zh_cn="奇迹推销员",
            cost=1,
            card_type=CardType.MINION,
            attack=2,
            health=2,
            text_en="Deathrattle: Get a Tradeable Snake Oil.",
            aliases=("miracle salesman", "salesman", "奇蹟推銷員", "奇迹推销员", "推銷員"),
            effect=CardEffect(
                grants_card_name="Snake Oil",
                raw_text="Deathrattle: Get a Tradeable Snake Oil.",
            ),
            mulligan_keep=True,
            mulligan_priority=90,
        ),
        CardInfo(
            dbf_id=102596,
            name_en="Shadowbomber",
            name_zh_tw="暗影轟炸者",
            name_zh_cn="暗影投弹手",
            cost=1,
            card_type=CardType.MINION,
            attack=3,
            health=1,
            text_en="Battlecry: Deal 3 damage to each hero.",
            aliases=("shadowbomber", "暗影轟炸者", "暗影炸彈手", "暗影炸弹手", "暗影投弹手", "投彈手"),
            effect=CardEffect(
                damage_both_heroes=3,
                raw_text="Battlecry: Deal 3 damage to each hero.",
            ),
            mulligan_keep=True,
            mulligan_priority=92,
        ),
        CardInfo(
            dbf_id=103492,
            name_en="Papercraft Angel",
            name_zh_tw="紙藝天使",
            name_zh_cn="纸艺天使",
            cost=2,
            card_type=CardType.MINION,
            attack=2,
            health=3,
            text_en="Your Hero Power costs (0).",
            aliases=("papercraft angel", "紙藝天使", "纸艺天使"),
            effect=CardEffect(
                zero_cost_hero_power=True,
                raw_text="Your Hero Power costs (0).",
            ),
            mulligan_keep=True,
            mulligan_priority=85,
        ),
        CardInfo(
            dbf_id=106709,
            name_en="Acupuncture",
            name_zh_tw="針灸",
            name_zh_cn="针灸",
            cost=1,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.SHADOW,
            text_en="Deal 4 damage to both heroes.",
            aliases=("acupuncture", "針灸", "针灸"),
            effect=CardEffect(
                damage_both_heroes=4,
                raw_text="Deal 4 damage to both heroes.",
            ),
            mulligan_keep=True,
            mulligan_priority=68,
        ),
        CardInfo(
            dbf_id=111972,
            name_en="Ethereal Oracle",
            name_zh_tw="虛靈神諭者",
            name_zh_cn="虚灵神谕者",
            cost=4,
            card_type=CardType.MINION,
            attack=2,
            health=3,
            text_en="Spell Damage +1. Spellburst: Draw 2 spells.",
            aliases=("ethereal oracle", "oracle", "虛靈神諭者", "虚灵神谕者", "以太先知", "神諭者"),
            effect=CardEffect(
                spell_damage=1,
                spellburst_draw_spells=2,
                raw_text="Spell Damage +1. Spellburst: Draw 2 spells.",
            ),
            mulligan_keep=False,
            mulligan_priority=20,
        ),
        CardInfo(
            dbf_id=130401,
            name_en="Elder Word: Foresight",
            name_zh_tw="古神真言：預視",
            name_zh_cn="上古真言：预视",
            cost=3,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.SHADOW,
            text_en="Draw a card and reduce its Cost by (2). (The next Shadow spell you play repeats this!)",
            aliases=(
                "elder word: foresight",
                "foresight",
                "長老真言：預見",
                "長老真言：预见",
                "古神真言：預視",
                "上古真言：预视",
                "預見",
                "预见",
                "預視",
                "预视",
            ),
            effect=CardEffect(
                draw_cards=1,
                cost_reduction_drawn=2,
                repeats_on_next_shadow=True,
                raw_text="Draw a card and reduce its Cost by (2). (The next Shadow spell you play repeats this!)",
            ),
            mulligan_keep=False,
            mulligan_priority=35,
        ),
        CardInfo(
            dbf_id=130404,
            name_en="Elder Word: Flay",
            name_zh_tw="古神真言：鞭撻",
            name_zh_cn="上古真言：剥皮",
            cost=1,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.SHADOW,
            text_en="Deal 3 damage to a random enemy. (The next Shadow spell you play repeats this!)",
            aliases=(
                "elder word: flay",
                "flay",
                "長老真言：鞭撻",
                "古神真言：鞭撻",
                "上古真言：剥皮",
                "鞭撻",
                "剥皮",
            ),
            effect=CardEffect(
                damage_random_enemy=3,
                repeats_on_next_shadow=True,
                raw_text="Deal 3 damage to a random enemy. (The next Shadow spell you play repeats this!)",
            ),
            mulligan_keep=True,
            mulligan_priority=74,
        ),
        CardInfo(
            dbf_id=132348,
            name_en="Dark Deacon",
            name_zh_tw="黑暗執事",
            name_zh_cn="黑暗执事",
            cost=3,
            card_type=CardType.MINION,
            attack=3,
            health=2,
            text_en="Battlecry: If you've cast 2 Shadow spells while holding this, choose a C'Thun ability to trigger.",
            aliases=("dark deacon", "deacon", "黑暗執事", "黑暗辅祭", "黑暗輔祭", "黑暗执事"),
            effect=CardEffect(
                raw_text="Battlecry: If you've cast 2 Shadow spells while holding this, choose a C'Thun ability to trigger.",
            ),
            mulligan_keep=False,
            mulligan_priority=30,
        ),
        # Generated / common tokens
        CardInfo(
            dbf_id=-1,
            name_en="Snake Oil",
            name_zh_tw="蛇油",
            name_zh_cn="蛇油",
            cost=0,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.NONE,
            text_en="Tradeable. Deal 0 damage.",
            aliases=("snake oil", "蛇油"),
            effect=CardEffect(
                damage_minion=0,
                damage_enemy_hero=0,
                tradeable=True,
                requires_target_any=True,
                raw_text="Tradeable. Deal 0 damage.",
            ),
            mulligan_keep=False,
        ),
        CardInfo(
            dbf_id=-2,
            name_en="The Coin",
            name_zh_tw="幸運幣",
            name_zh_cn="幸运币",
            cost=0,
            card_type=CardType.SPELL,
            spell_school=SpellSchool.NONE,
            text_en="Gain 1 Mana Crystal this turn only.",
            aliases=("the coin", "coin", "幸運幣", "幸运币"),
            effect=CardEffect(raw_text="Gain 1 Mana Crystal this turn only."),
            mulligan_keep=False,
        ),
    ]
    return {card.dbf_id: card for card in cards}


def _normalize_text(text: str) -> str:
    cleaned = text.lower().strip()
    for ch in (" ", "\t", "\n", ":", "：", ".", ",", "，", "。", "!", "！", "'", "’", '"', "-"):
        cleaned = cleaned.replace(ch, "")
    return cleaned


class CardDatabase:
    """Lookup and OCR fuzzy-matching index for cards in the configured deck."""

    def __init__(self, deckstring: str = SHADOW_PRIEST_DECKSTRING) -> None:
        self.deckstring = deckstring
        self.decoded = decode_deckstring(deckstring)
        self.cards_by_id = build_shadow_priest_db()
        self.cards_by_en = {c.name_en.lower(): c for c in self.cards_by_id.values()}
        self._search_terms: list[tuple[str, CardInfo]] = []
        for card in self.cards_by_id.values():
            for raw in (card.name_en, card.name_zh_tw, card.name_zh_cn, *card.aliases):
                norm = _normalize_text(raw)
                if norm:
                    self._search_terms.append((norm, card))

    def get_deck_cards(self) -> list[tuple[CardInfo, int]]:
        """Return (CardInfo, count) pairs for all cards in the decoded deckstring."""
        result: list[tuple[CardInfo, int]] = []
        for dbf_id, count in self.decoded.cards:
            card = self.cards_by_id.get(dbf_id)
            if card is None:
                card = CardInfo(
                    dbf_id=dbf_id,
                    name_en=f"Card #{dbf_id}",
                    name_zh_tw=f"卡牌 #{dbf_id}",
                    name_zh_cn=f"卡牌 #{dbf_id}",
                    cost=1,
                    card_type=CardType.UNKNOWN,
                )
            result.append((card, count))
        return result

    def match_card(
        self,
        ocr_text: str,
        threshold: float = 62.0,
        candidate_ids: Iterable[int] | None = None,
    ) -> tuple[CardInfo | None, float]:
        """Match noisy OCR text to the best CardInfo using normalized fuzzy similarity."""
        norm_query = _normalize_text(ocr_text)
        if not norm_query:
            return None, 0.0

        allowed = set(candidate_ids) if candidate_ids is not None else None
        best_card: CardInfo | None = None
        best_score = 0.0

        for term, card in self._search_terms:
            if allowed is not None and card.dbf_id not in allowed:
                continue
            if norm_query == term:
                return card, 100.0
            score = _similarity(norm_query, term)
            if score > best_score:
                best_score = score
                best_card = card

        if best_score >= threshold:
            return best_card, best_score
        return None, best_score
