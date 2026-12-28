"""Tests for OCR card effect extraction."""

from hsonyx.ocr.effect_parser import parse_card_effect


def test_parse_cathedral_effect_en():
    eff = parse_card_effect("Location. Give a minion +2/+1 and draw a card.")
    assert eff.buff_attack == 2
    assert eff.buff_health == 1
    assert eff.draw_cards == 1
    assert eff.requires_target_friendly_minion is True
    assert eff.is_targeted_location is True


def test_parse_mind_sear_effect_en():
    eff = parse_card_effect("Deal 2 damage to a minion. If it dies, deal 3 damage to the enemy hero.")
    assert eff.damage_minion == 2
    assert eff.bonus_hero_damage_if_target_dies == 3
    assert eff.requires_target_any_minion is True


def test_parse_acupuncture_zh_tw():
    eff = parse_card_effect("對雙方英雄造成4點傷害。")
    assert eff.damage_both_heroes == 4


def test_parse_foresight_effect():
    eff = parse_card_effect(
        "Draw a card and reduce its Cost by (2). (The next Shadow spell you play repeats this!)"
    )
    assert eff.draw_cards == 1
    assert eff.cost_reduction_drawn == 2
    assert eff.repeats_on_next_shadow is True


def test_parse_voidtouched_and_papercraft():
    vt = parse_card_effect("Both heroes take one extra damage from all sources.")
    assert vt.hero_damage_aura == 1

    pa = parse_card_effect("Your Hero Power costs (0).")
    assert pa.zero_cost_hero_power is True
