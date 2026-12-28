"""Parse card effect descriptions (English, Traditional/Simplified Chinese) from OCR text."""

from __future__ import annotations

import re

from hsonyx.models import CardEffect


def parse_card_effect(text: str) -> CardEffect:
    """Extract structured gameplay effects from raw OCR card description text."""
    effect = CardEffect(raw_text=text.strip())
    if not text:
        return effect

    low = text.lower()

    # Deal X damage to both heroes / each hero
    m = re.search(r"deal\s+(\d+)\s+damage\s+to\s+(?:both|each)\s+hero", low)
    if not m:
        m = re.search(r"對?雙方英雄造成\s*(\d+)\s*點?傷害|对双方英雄造成\s*(\d+)\s*点?伤害", text)
    if m:
        val = int(next(g for g in m.groups() if g is not None))
        effect.damage_both_heroes = val

    # Deal X damage to the enemy hero
    m = re.search(r"deal\s+(\d+)\s+damage\s+to\s+the\s+enemy\s+hero", low)
    if not m:
        m = re.search(r"對?敵方英雄造成\s*(\d+)\s*點?傷害|对敌方英雄造成\s*(\d+)\s*点?伤害", text)
    if m:
        val = int(next(g for g in m.groups() if g is not None))
        if "if it dies" in low or "若目標死亡" in text or "如果该随从死亡" in text:
            effect.bonus_hero_damage_if_target_dies = val
        else:
            effect.damage_enemy_hero = val

    # Deal X damage to your hero
    m = re.search(r"deal\s+(\d+)\s+damage\s+to\s+your\s+hero", low)
    if not m:
        m = re.search(r"對?你的英雄造成\s*(\d+)\s*點?傷害|对你的英雄造成\s*(\d+)\s*点?伤害", text)
    if m:
        effect.damage_self_hero = int(next(g for g in m.groups() if g is not None))

    # Deal X damage to a random enemy
    m = re.search(r"deal\s+(\d+)\s+damage\s+to\s+a\s+random\s+enemy", low)
    if not m:
        m = re.search(r"對?一個?隨機敵人造成\s*(\d+)\s*點?傷害|对一个随机敌人造成\s*(\d+)\s*点?伤害", text)
    if m:
        effect.damage_random_enemy = int(next(g for g in m.groups() if g is not None))

    # Deal X damage to all enemies
    m = re.search(r"deal\s+(\d+)\s+damage\s+to\s+all\s+enemies", low)
    if not m:
        m = re.search(r"對?所有敵人造成\s*(\d+)\s*點?傷害|对所有敌人造成\s*(\d+)\s*点?伤害", text)
    if m:
        effect.aoe_enemies = int(next(g for g in m.groups() if g is not None))

    # Deal X damage to a minion
    m = re.search(r"deal\s+(\d+)\s+damage\s+to\s+a\s+minion", low)
    if not m:
        m = re.search(r"對?一個?手下造成\s*(\d+)\s*點?傷害|对一个随从造成\s*(\d+)\s*点?伤害", text)
    if m:
        effect.damage_minion = int(next(g for g in m.groups() if g is not None))
        effect.requires_target_any_minion = True

    # Give a minion +A/+H
    m = re.search(r"give\s+(?:a\s+)?(?:friendly\s+)?minion\s*\+(\d+)\s*/\s*\+(\d+)", low)
    if not m:
        m = re.search(r"使一個?(?:友方)?(?:手下|隨從|随从)\s*\+(\d+)\s*/\s*\+(\d+)", text)
    if m:
        effect.buff_attack = int(m.group(1))
        effect.buff_health = int(m.group(2))
        effect.requires_target_friendly_minion = True

    # Draw cards
    m = re.search(r"draw\s+(?:a|(\d+))\s+(?:card|spell)", low)
    if m:
        effect.draw_cards = int(m.group(1)) if m.group(1) else 1
    else:
        m_zh = re.search(r"抽\s*(\d+)\s*張|抽\s*(\d+)\s*张|抽一張|抽一张", text)
        if m_zh:
            num = next((g for g in m_zh.groups() if g is not None), None)
            effect.draw_cards = int(num) if num else 1

    # Cost reduction on drawn card
    m = re.search(r"reduce\s+its\s+cost\s+by\s*\(?(\d+)\)?", low)
    if not m:
        m = re.search(r"法力消耗減少\s*\(?(\d+)\)?|法力值消耗减少\s*\(?(\d+)\)?", text)
    if m:
        effect.cost_reduction_drawn = int(next(g for g in m.groups() if g is not None))

    # Spell Damage +X
    m = re.search(r"spell\s+damage\s*\+(\d+)", low)
    if not m:
        m = re.search(r"法術傷害\s*\+(\d+)|法术伤害\s*\+(\d+)", text)
    if m:
        effect.spell_damage = int(next(g for g in m.groups() if g is not None))

    # Extra hero damage aura (Voidtouched Attendant)
    if "both heroes take" in low or "雙方英雄受到的傷害" in text or "双方英雄受到的伤害" in text:
        effect.hero_damage_aura = 1

    # Zero-cost Hero Power (Papercraft Angel)
    if "hero power costs (0)" in low or "英雄能力消耗為(0)" in text or "英雄技能的法力值消耗为（0）" in text:
        effect.zero_cost_hero_power = True

    # Tradeable
    if "tradeable" in low or "可交易" in text:
        effect.tradeable = True

    # Repeats on next Shadow spell
    if "next shadow spell you play repeats" in low or "下一個暗影法術" in text or "下一个暗影法术" in text:
        effect.repeats_on_next_shadow = True

    # Shadowcloth Needle trigger
    if "after you cast a shadow spell" in low or "施放暗影法術後" in text or "施放暗影法术后" in text:
        effect.shadow_spell_aoe_weapon = True

    # Resurrect friendly minions
    if "return two friendly minions" in low or "返回你的手牌" in text or "移回你的手牌" in text:
        effect.resurrect_friendly_minions = 2

    # Location detection
    if "location" in low or "地點" in text or "地标" in text:
        effect.is_targeted_location = effect.requires_target_friendly_minion

    return effect
