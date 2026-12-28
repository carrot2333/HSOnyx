"""Tests for Hearthstone deckstring decoding, Shadow Priest card DB, and fuzzy OCR matching."""

from hsonyx.deck import SHADOW_PRIEST_DECKSTRING, CardDatabase, decode_deckstring
from hsonyx.models import CardType


def test_decode_shadow_priest_deckstring():
    decoded = decode_deckstring(SHADOW_PRIEST_DECKSTRING)
    assert decoded.format == 1  # Wild
    assert decoded.heroes == [813]  # Priest (Anduin)
    assert decoded.total_cards == 30


def test_deck_db_maps_all_cards():
    db = CardDatabase(SHADOW_PRIEST_DECKSTRING)
    cards = db.get_deck_cards()
    total = sum(count for _, count in cards)
    assert total == 30
    unknown = [c for c, _ in cards if c.card_type == CardType.UNKNOWN]
    assert unknown == []

    names = {c.name_en for c, _ in cards}
    assert "Cathedral of Atonement" in names
    assert "Voidtouched Attendant" in names
    assert "Darkbishop Benedictus" in names
    assert "Elder Word: Foresight" in names
    assert "Elder Word: Flay" in names
    assert "Dark Deacon" in names


def test_fuzzy_ocr_matching_en_and_zh():
    db = CardDatabase()

    # Exact & noisy English
    c1, s1 = db.match_card("Cathedral of Atonement")
    assert c1 is not None and c1.name_en == "Cathedral of Atonement" and s1 == 100.0

    c2, s2 = db.match_card("V0idtouched Attendnt")
    assert c2 is not None and c2.name_en == "Voidtouched Attendant" and s2 >= 62.0

    # Traditional & Simplified Chinese
    c3, _ = db.match_card("贖罪大教堂")
    assert c3 is not None and c3.name_en == "Cathedral of Atonement"

    c4, _ = db.match_card("心灵震爆")
    assert c4 is not None and c4.name_en == "Mind Blast"

    c5, _ = db.match_card("針灸")
    assert c5 is not None and c5.name_en == "Acupuncture"
