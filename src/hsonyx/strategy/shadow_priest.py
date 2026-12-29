"""Specialized Shadow Priest decision engine."""

from __future__ import annotations

import logging

from hsonyx.config import StrategyConfig
from hsonyx.models import Action, ActionType, BoardMinion, CardType, GamePhase, GameState, HandCard
from hsonyx.strategy.evaluator import BoardEvaluator
from hsonyx.vision.layout import HearthstoneLayout

logger = logging.getLogger(__name__)


class ShadowPriestAI:
    """Plans smart mulligans, plays, location activations, trades, and lethal lines for Shadow Priest."""

    def __init__(self, config: StrategyConfig | None = None) -> None:
        self.cfg = config or StrategyConfig()
        self.evaluator = BoardEvaluator(self.cfg)

    def decide(self, state: GameState, deck_slot_index: int = 1) -> Action:
        """Return the single best next Action for the current GameState."""
        if state.phase == GamePhase.MAIN_MENU:
            return Action(
                action_type=ActionType.SELECT_DECK_AND_PLAY,
                target_pos=HearthstoneLayout.MAIN_MENU_PLAY_BTN,
                reason="Enter Play mode from Main Menu",
            )

        if state.phase == GamePhase.DECK_SELECT:
            slot_pos = HearthstoneLayout.deck_slot_pos(deck_slot_index)
            return Action(
                action_type=ActionType.SELECT_DECK_AND_PLAY,
                source_pos=slot_pos,
                target_pos=HearthstoneLayout.DECK_PLAY_BTN,
                reason=f"Select Shadow Priest in Deck Slot #{deck_slot_index} and click Play",
            )

        if state.phase == GamePhase.GAME_OVER:
            return Action(
                action_type=ActionType.DISMISS_GAME_OVER,
                target_pos=HearthstoneLayout.GAME_OVER_DISMISS_POS,
                reason="Dismiss Game Over screen to return to deck selection",
            )

        if state.phase == GamePhase.MULLIGAN:
            return self.decide_mulligan(state)

        if state.phase == GamePhase.CHOOSE_ONE:
            return self.decide_choose_option(state)

        if state.phase != GamePhase.PLAYER_TURN:
            return Action(action_type=ActionType.WAIT, reason=f"Waiting during {state.phase.value}")

        return self.decide_turn_action(state)

    def decide_mulligan(self, state: GameState) -> Action:
        """Keep strong early curve & Shadow Priest synergies; toss Benedictus and high-cost bricks.

        Clicking a mulligan card TOGGLES its selected state, so the click
        list is the symmetric difference between the desired replace set
        and the cards already selected (e.g. from a previous step whose
        Confirm click missed) — blindly re-clicking the desired set would
        deselect them again.
        """
        desired: set[int] = set()
        seen_names: set[str] = set()
        has_one_drop = False

        for card in state.mulligan_options:
            info = card.card_info
            if info is None:
                # Unknown card: keep if cost <= 2
                if card.effective_cost > 2:
                    desired.add(card.index)
                continue

            if not info.mulligan_keep:
                desired.add(card.index)
                continue

            # Keep only 1 copy of 2+ mana cards like Needle/Cathedral/Deceptor/Papercraft
            if info.cost >= 2 and info.name_en in seen_names:
                desired.add(card.index)
                continue

            # Keep Cathedral of Atonement mainly if we already have an early curve or going second
            if info.name_en == "Cathedral of Atonement" and not has_one_drop and len(state.mulligan_options) == 3:
                # Still keep if other cards look ok; only replace if duplicates or 2+ slow cards
                if info.name_en in seen_names:
                    desired.add(card.index)
                    continue

            if info.cost == 1 and info.card_type == CardType.MINION:
                has_one_drop = True
            seen_names.add(info.name_en)

        currently_selected = {
            c.index for c in state.mulligan_options if c.selected_for_replace
        }
        # Click only the difference: select desired-but-unselected cards,
        # deselect selected-but-undesired ones. Never re-click a card that
        # is already in the desired state.
        toggle_indices = sorted(desired ^ currently_selected)
        return Action(
            action_type=ActionType.MULLIGAN_REPLACE,
            replace_indices=toggle_indices,
            target_pos=HearthstoneLayout.MULLIGAN_CONFIRM_BTN,
            reason=(
                f"Mulligan desired={sorted(desired)} already_selected={sorted(currently_selected)} "
                f"clicks={toggle_indices}"
            ),
        )

    def decide_choose_option(self, state: GameState) -> Action:
        """Pick the highest-value Discover / Choose One option (e.g., Dark Deacon C'Thun abilities)."""
        if not state.choose_options:
            return Action(
                action_type=ActionType.CHOOSE_OPTION,
                target_pos=HearthstoneLayout.CHOOSE_3_POSITIONS[1],
                reason="Default to middle choose option",
            )

        best_opt = state.choose_options[0]
        best_score = -999.0
        for idx, text, pos in state.choose_options:
            low = text.lower()
            score = 0.0
            # Prioritize direct damage / board clear / draw / summon stats for Shadow Priest
            if any(kw in low or kw in text for kw in ("deal", "damage", "傷害", "伤害", "enemy hero", "敵方英雄")):
                score += 10.0
            if any(kw in low or kw in text for kw in ("all enemies", "所有敵人", "所有敌人", "random enemy", "隨機敵人")):
                score += 6.0
            if any(kw in low or kw in text for kw in ("draw", "抽")):
                score += 5.0
            if any(kw in low or kw in text for kw in ("destroy", "摧毀", "消灭", "消滅")):
                score += 7.0
            if any(kw in low or kw in text for kw in ("summon", "召喚", "召唤")):
                score += 4.0
            if any(kw in low or kw in text for kw in ("armor", "heal", "restore", "護甲", "治療", "恢复")):
                score += 2.0
            if score > best_score:
                best_score = score
                best_opt = (idx, text, pos)

        return Action(
            action_type=ActionType.CHOOSE_OPTION,
            target_pos=best_opt[2],
            card_index=best_opt[0],
            reason=f"Choose option #{best_opt[0]} ({best_opt[1][:40]})",
        )

    def decide_turn_action(self, state: GameState) -> Action:
        """Choose the highest-priority single action for the current board snapshot."""
        lethal = self.evaluator.estimate_lethal(state) if self.cfg.prefer_lethal else None
        is_lethal = bool(lethal and lethal.is_lethal)

        actions: list[Action] = []

        # 1. Playable cards in hand
        actions.extend(self._generate_card_actions(state, is_lethal=is_lethal))

        # 2. Open Locations on friendly board (Cathedral of Atonement -> drag onto friendly minion!)
        actions.extend(self._generate_location_actions(state, is_lethal=is_lethal))

        # 3. Hero Power (Mind Spike: Deal 2 damage to any target)
        hp_action = self._generate_hero_power_action(state, is_lethal=is_lethal)
        if hp_action is not None:
            actions.append(hp_action)

        # 4. Friendly minion attacks (smart trade vs face!)
        actions.extend(self._generate_attack_actions(state, is_lethal=is_lethal))

        if not actions:
            return Action(
                action_type=ActionType.END_TURN,
                target_pos=HearthstoneLayout.END_TURN_BTN,
                reason="No remaining profitable actions — ending turn",
            )

        best = max(actions, key=lambda a: a.score)
        if best.score <= 0.0:
            return Action(
                action_type=ActionType.END_TURN,
                target_pos=HearthstoneLayout.END_TURN_BTN,
                reason=f"Best remaining action score too low ({best.score:.1f}) — ending turn",
            )
        return best

    def _safe_to_take_self_damage(self, state: GameState, dmg: int, is_lethal: bool) -> bool:
        actual = dmg + state.voidtouched_count
        my_hp = state.friendly_hero.effective_hp
        if actual >= my_hp:
            return False
        if is_lethal:
            return True
        # Leave a reasonable buffer unless finishing the enemy next turn
        enemy_board_atk = self.evaluator.enemy_board_attack_total(state)
        if my_hp - actual <= enemy_board_atk and state.enemy_hero.effective_hp > 10:
            return False
        return True

    def _generate_card_actions(self, state: GameState, is_lethal: bool) -> list[Action]:
        actions: list[Action] = []
        mana = state.mana_available
        friendly_count = len(state.friendly_board)
        enemy_minions = [m for m in state.enemy_board if not m.is_location]
        enemy_hp = state.enemy_hero.effective_hp
        has_open_location = any(loc.location_open for loc in state.friendly_locations)
        has_location_in_hand = any(
            c.card_info and c.card_info.is_location and c.effective_cost <= mana for c in state.hand
        )
        has_followup_shadow_spell = sum(1 for c in state.hand if c.is_shadow_spell and c.effective_cost <= mana) >= 2

        for card in state.hand:
            cost = card.effective_cost
            if cost > mana and not card.playable:
                continue
            if cost > mana and state.mana_known and cost != 99:
                # Known mana + known cost above it: the green glow is a
                # false positive (card art), honour the numbers. But when
                # mana OCR failed (mana_known=False, e.g. turn 1 reading
                # 0/0) or cost is unknown (99), the client's green glow is
                # authoritative — it only lights up on actually-playable
                # cards. Trusting the guessed mana number here was the
                # "first turn plays nothing" bug.
                continue
            if cost > mana and not state.mana_known and cost != 99 and card.glow_ratio < 0.08:
                # Mana is only inferred; with a known card cost above it
                # and merely weak glow (<0.08, green-art territory), don't
                # waste drags on an unaffordable card. Strong glow
                # (>=0.08, a real playable border) still overrides.
                continue

            info = card.card_info
            eff = card.effective_effect
            name = card.display_name
            ctype = info.card_type if info else CardType.UNKNOWN

            # Skip minions/locations if board is full (7 slots)
            if ctype in (CardType.MINION, CardType.LOCATION) and friendly_count >= 7:
                continue

            # --- Shadowcloth Needle (equip BEFORE Shadow spells!) ---
            if eff.shadow_spell_aoe_weapon:
                if state.has_shadowcloth_needle:
                    score = 1.5  # don't overwrite fresh needle unnecessarily
                else:
                    score = 18.0 if has_followup_shadow_spell or enemy_minions else 13.5
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Equip Shadowcloth Needle before casting Shadow spells",
                    )
                )
                continue

            # --- Voidtouched Attendant (play BEFORE hero damage spells & attacks!) ---
            if eff.hero_damage_aura > 0:
                ready_atk = sum(1 for m in state.friendly_minions if m.can_attack)
                burn_count = sum(
                    1
                    for c in state.hand
                    if c.index != card.index
                    and c.effective_cost <= mana - cost
                    and (
                        c.effective_effect.damage_enemy_hero > 0
                        or c.effective_effect.damage_both_heroes > 0
                        or c.effective_effect.bonus_hero_damage_if_target_dies > 0
                    )
                )
                score = 16.5 + ready_atk * 2.5 + burn_count * 3.0
                if is_lethal:
                    # MUST play Voidtouched Attendant BEFORE burn spells & attacks to maximize lethal damage!
                    score = 45.0 + ready_atk * 2.0 + burn_count * 3.0
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Play Voidtouched Attendant early to amplify hero damage",
                    )
                )
                continue

            # --- Papercraft Angel (play BEFORE Hero Power!) ---
            if eff.zero_cost_hero_power:
                score = 15.0 if state.friendly_hero.hero_power_usable else 11.0
                if friendly_count == 0 and (has_open_location or has_location_in_hand):
                    score += 5.0
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Play Papercraft Angel to make Hero Power cost (0)",
                    )
                )
                continue

            # --- Cathedral of Atonement (Location) ---
            if info and info.is_location:
                # If we have no minions yet and can summon a minion first this turn, wait briefly!
                has_cheap_minion = any(
                    c.index != card.index
                    and c.card_info
                    and c.card_info.card_type == CardType.MINION
                    and c.effective_cost <= mana - cost
                    for c in state.hand
                )
                score = 12.0 if state.friendly_minions else (7.5 if has_cheap_minion else 10.5)
                if has_open_location:
                    score -= 4.0  # activate existing location first if open
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Deploy Cathedral of Atonement to friendly board",
                    )
                )
                continue

            # --- Mind Blast (Deal 5 to enemy hero) ---
            if eff.damage_enemy_hero > 0:
                dmg = eff.damage_enemy_hero + state.spell_damage_bonus + state.voidtouched_count
                score = 8.0 + dmg * 0.9
                if dmg >= enemy_hp or is_lethal:
                    score = 35.0
                elif state.pending_repeat_foresight > 0 or state.pending_repeat_flay > 0:
                    score += 4.0
                elif state.has_shadowcloth_needle:
                    score += 3.5
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason=f"Cast {name} for {dmg} hero damage",
                    )
                )
                continue

            # --- Acupuncture (Deal 4 to both heroes) ---
            if eff.damage_both_heroes > 0 and ctype == CardType.SPELL:
                if not self._safe_to_take_self_damage(state, eff.damage_both_heroes, is_lethal):
                    continue
                dmg = eff.damage_both_heroes + state.spell_damage_bonus + state.voidtouched_count
                score = 9.0 + dmg * 0.85
                if dmg >= enemy_hp or is_lethal:
                    score = 36.0
                elif state.has_shadowcloth_needle:
                    score += 3.5
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason=f"Cast {name} for {dmg} damage to enemy hero",
                    )
                )
                continue

            # --- Shadowbomber (3/1 Deal 3 to each hero) ---
            if eff.damage_both_heroes > 0 and ctype == CardType.MINION:
                if not self._safe_to_take_self_damage(state, eff.damage_both_heroes, is_lethal):
                    continue
                score = 13.5 + (6.0 if friendly_count == 0 and has_open_location else 0.0)
                if is_lethal or (eff.damage_both_heroes + state.voidtouched_count) >= enemy_hp:
                    score = 33.0
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Play Shadowbomber for immediate 3 hero damage + 3/1 body",
                    )
                )
                continue

            # --- Mind Sear (Deal 2 to minion; if it dies, deal 3 to enemy hero) ---
            if eff.bonus_hero_damage_if_target_dies > 0:
                best_target: BoardMinion | None = None
                best_t_score = -999.0
                for target in state.enemy_board + state.friendly_minions:
                    if target.is_location:
                        continue
                    ts = self.evaluator.score_mind_sear_target(target, state, is_lethal_push=is_lethal)
                    if ts > best_t_score:
                        best_t_score = ts
                        best_target = target
                if best_target is not None and best_t_score > 0:
                    bonus = 3.5 if state.has_shadowcloth_needle else 0.0
                    actions.append(
                        Action(
                            action_type=ActionType.PLAY_CARD,
                            source_pos=card.screen_pos,
                            target_pos=best_target.screen_pos,
                            card_index=card.index,
                            score=best_t_score + bonus,
                            card_name=name,
                            reason=f"Cast Mind Sear on {best_target.display_name} ({best_target.attack}/{best_target.health})",
                        )
                    )
                continue

            # --- Elder Word: Flay (1 mana: Deal 3 random enemy, repeats on next Shadow spell) ---
            if eff.damage_random_enemy > 0:
                score = 11.5 if has_followup_shadow_spell else 8.5
                if enemy_minions and len(enemy_minions) <= 2:
                    score += 2.0
                if not enemy_minions:
                    score += 3.0  # guaranteed face damage!
                if state.has_shadowcloth_needle:
                    score += 3.0
                if is_lethal:
                    score += 10.0
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Cast Elder Word: Flay (repeats on next Shadow spell)",
                    )
                )
                continue

            # --- Elder Word: Foresight (Draw + reduce cost by 2, repeats on next Shadow spell) ---
            if eff.repeats_on_next_shadow and eff.draw_cards > 0:
                score = 12.5 if has_followup_shadow_spell else 9.0
                if len(state.hand) >= 9:
                    score -= 6.0  # avoid overdrawing
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Cast Elder Word: Foresight to draw discounted card",
                    )
                )
                continue

            # --- Raise Dead (0 mana: Deal 3 self, return 2 friendly minions that died) ---
            if eff.resurrect_friendly_minions > 0:
                if not self._safe_to_take_self_damage(state, eff.damage_self_hero, is_lethal=False):
                    continue
                min_deaths = (
                    1
                    if len(state.hand) <= self.cfg.raise_dead_low_hand_override
                    else self.cfg.raise_dead_min_deaths
                )
                if state.friendly_minions_died_count >= min_deaths and len(state.hand) <= 8:
                    score = 11.0 + (2.5 if state.has_shadowcloth_needle else 0.0)
                    actions.append(
                        Action(
                            action_type=ActionType.PLAY_CARD,
                            source_pos=card.screen_pos,
                            target_pos=HearthstoneLayout.BOARD_DROP_POS,
                            card_index=card.index,
                            score=score,
                            card_name=name,
                            reason="Cast Raise Dead to reload minions",
                        )
                    )
                elif state.has_shadowcloth_needle and enemy_minions and len(state.hand) <= 8:
                    # Emergency 0-mana Shadowcloth Needle AoE trigger
                    actions.append(
                        Action(
                            action_type=ActionType.PLAY_CARD,
                            source_pos=card.screen_pos,
                            target_pos=HearthstoneLayout.BOARD_DROP_POS,
                            card_index=card.index,
                            score=5.5,
                            card_name=name,
                            reason="Trigger Shadowcloth Needle AoE with Raise Dead",
                        )
                    )
                continue

            # --- Twilight Deceptor (draw a Shadow spell if any hero took damage this turn) ---
            if eff.triggers_on_hero_damage:
                if state.any_hero_damaged_this_turn:
                    score = 13.0
                else:
                    # Hold briefly if we can deal hero damage first this turn
                    can_dmg_first = any(
                        c.index != card.index
                        and c.effective_cost <= mana - cost
                        and (
                            c.effective_effect.damage_both_heroes > 0
                            or c.effective_effect.damage_enemy_hero > 0
                        )
                        for c in state.hand
                    ) or any(m.can_attack for m in state.friendly_minions)
                    score = 4.5 if can_dmg_first else 8.5
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Play Twilight Deceptor (prefers after hero damage)",
                    )
                )
                continue

            # --- Frenzied Felwing (discounted per opponent damage taken this turn) ---
            if eff.discount_per_enemy_hero_damage:
                score = 14.5 if cost == 0 else (11.5 if cost <= 2 else 6.0)
                if friendly_count == 0 and has_open_location:
                    score += 4.5
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason=f"Play discounted Frenzied Felwing (cost {cost})",
                    )
                )
                continue

            # --- Ethereal Oracle (Spell Damage +1, Spellburst: Draw 2 spells) ---
            if eff.spellburst_draw_spells > 0:
                has_cheap_spell = any(
                    c.index != card.index
                    and c.card_info
                    and c.card_info.card_type == CardType.SPELL
                    and c.effective_cost <= mana - cost
                    for c in state.hand
                )
                score = 14.0 if has_cheap_spell else 8.0
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason="Play Ethereal Oracle for Spell Damage +1 / Spellburst draw",
                    )
                )
                continue

            # --- Snake Oil (0 mana Tradeable; base effect is "deal 0") ---
            if info and info.name_en == "Snake Oil":
                if state.spell_damage_bonus > 0:
                    # Fires for spell_damage bonus and triggers Ethereal
                    # Oracle Spellburst (draw 2 spells). spell_damage_bonus
                    # now includes minions tracked from our own plays, since
                    # board OCR never identifies minions by name.
                    target_pos = HearthstoneLayout.ENEMY_HERO_POS
                    reason = "Fire Snake Oil with Spell Damage to enemy hero"
                    score = 16.0 if is_lethal else 10.5
                    # Prefer finishing a 1-HP high-threat enemy minion if not lethal
                    if not is_lethal:
                        one_hp_threats = [
                            m for m in enemy_minions
                            if m.health <= state.spell_damage_bonus and m.attack >= 2
                        ]
                        if one_hp_threats:
                            target = max(one_hp_threats, key=lambda m: self.evaluator.minion_threat_score(m, state))
                            target_pos = target.screen_pos
                            reason = f"Finish {target.display_name} with boosted Snake Oil"
                    actions.append(
                        Action(
                            action_type=ActionType.PLAY_CARD,
                            source_pos=card.screen_pos,
                            target_pos=target_pos,
                            card_index=card.index,
                            score=score,
                            card_name=name,
                            reason=reason,
                        )
                    )
                else:
                    # No spell damage: firing deals 0 and wastes the card.
                    # Trade it into the deck to dig instead (low score, so
                    # any real play this turn outranks it; only traded when
                    # it's effectively the only thing to do).
                    actions.append(
                        Action(
                            action_type=ActionType.TRADE_CARD,
                            source_pos=card.screen_pos,
                            target_pos=HearthstoneLayout.FRIENDLY_DECK_POS,
                            card_index=card.index,
                            score=4.5,
                            card_name=name,
                            reason="Trade Snake Oil (0 damage without Spell Damage; dig for combo)",
                        )
                    )
                continue

            # --- The Coin ---
            if info and info.name_en == "The Coin":
                # Use Coin if there's an unplayable card costing mana+1 or an Oracle Spellburst waiting
                unlocks_play = any(c.effective_cost == mana + 1 for c in state.hand if c.index != card.index)
                if unlocks_play:
                    actions.append(
                        Action(
                            action_type=ActionType.PLAY_CARD,
                            source_pos=card.screen_pos,
                            target_pos=HearthstoneLayout.BOARD_DROP_POS,
                            card_index=card.index,
                            score=17.5,
                            card_name=name,
                            reason="Play The Coin to unlock higher-mana curve play",
                        )
                    )
                continue

            # --- Generic / OCR-parsed cards fallback (e.g. Miracle Salesman, Dark Deacon, Benedictus, unknown generated cards) ---
            if ctype == CardType.MINION:
                score = 10.0 + (2.0 if cost == 1 else 0.0)
                if friendly_count == 0 and has_open_location:
                    score += 5.0
                if info and info.name_en == "Miracle Salesman":
                    score += 2.5
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=score,
                        card_name=name,
                        reason=f"Play minion {name}",
                    )
                )
            elif eff.buff_attack > 0 and eff.requires_target_friendly_minion:
                best_friend = self.evaluator.choose_best_location_target(state)
                if best_friend is not None:
                    actions.append(
                        Action(
                            action_type=ActionType.PLAY_CARD,
                            source_pos=card.screen_pos,
                            target_pos=best_friend.screen_pos,
                            card_index=card.index,
                            score=11.0,
                            card_name=name,
                            reason=f"Buff friendly minion {best_friend.display_name}",
                        )
                    )
            elif eff.damage_minion > 0 and enemy_minions:
                target = max(enemy_minions, key=lambda m: self.evaluator.minion_threat_score(m, state))
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=target.screen_pos,
                        card_index=card.index,
                        score=7.5,
                        card_name=name,
                        reason=f"OCR-parsed damage spell onto {target.display_name}",
                    )
                )
            elif card.playable and not (
                eff.requires_target_any_minion
                and not enemy_minions
                and not state.friendly_minions
            ):
                # Last resort for cards no branch above recognised —
                # including OCR-missed cards (unknown type/cost) whose
                # green glow proves they are playable right now. Playing
                # the glow out (mostly minions/spells dropped on board)
                # beats silently ending the turn holding a playable card,
                # which was the intermittent "turn 1 plays nothing" bug.
                actions.append(
                    Action(
                        action_type=ActionType.PLAY_CARD,
                        source_pos=card.screen_pos,
                        target_pos=HearthstoneLayout.BOARD_DROP_POS,
                        card_index=card.index,
                        score=6.0,
                        card_name=name,
                        reason=f"Play glowing card {name} (unidentified; trusting green playable glow)",
                    )
                )

        return actions

    def _generate_location_actions(self, state: GameState, is_lethal: bool) -> list[Action]:
        """Drag open Locations (Cathedral of Atonement) directly onto the best friendly minion."""
        actions: list[Action] = []
        open_locations = [loc for loc in state.friendly_locations if loc.location_open]
        if not open_locations:
            return actions

        best_friend = self.evaluator.choose_best_location_target(state)
        if best_friend is None:
            # Do NOT waste/misclick Cathedral when no friendly minion is on board!
            return actions

        for loc in open_locations:
            score = 16.0 if best_friend.can_attack else 12.5
            if is_lethal and best_friend.can_attack:
                score += 10.0
            actions.append(
                Action(
                    action_type=ActionType.ACTIVATE_LOCATION,
                    source_pos=loc.screen_pos,
                    target_pos=best_friend.screen_pos,
                    score=score,
                    card_name=loc.display_name or "Cathedral of Atonement",
                    reason=f"Drag location onto friendly minion {best_friend.display_name} ({best_friend.attack}/{best_friend.health})",
                )
            )
        return actions

    def _generate_hero_power_action(self, state: GameState, is_lethal: bool) -> Action | None:
        if not state.friendly_hero.hero_power_usable:
            return None
        cost = state.effective_hero_power_cost
        if cost > state.mana_available:
            return None

        dmg = state.friendly_hero.hero_power_damage + state.voidtouched_count
        enemy_minions = [m for m in state.enemy_board if not m.is_location]

        # If lethal or free hero power with no urgent kill target, hit enemy hero!
        best_target_pos = HearthstoneLayout.ENEMY_HERO_POS
        best_reason = f"Shadowform Hero Power ({dmg} dmg) to enemy hero"
        best_score = 11.0 if cost == 0 else 6.8

        if is_lethal:
            best_score = 30.0
        else:
            # Check if Hero Power can cleanly kill a dangerous enemy minion (NOT blind face!)
            killable = [
                m for m in enemy_minions
                if m.health <= state.friendly_hero.hero_power_damage and not m.has_divine_shield
            ]
            if killable:
                top_threat = max(killable, key=lambda m: self.evaluator.minion_threat_score(m, state))
                threat_score = self.evaluator.minion_threat_score(top_threat, state)
                # Trade HP into minion when it's Taunt or meaningful threat (unless enemy is super low HP)
                if top_threat.has_taunt or threat_score >= 5.2 or state.friendly_hero.effective_hp <= self.cfg.low_hp_defensive_threshold:
                    best_target_pos = top_threat.screen_pos
                    best_reason = f"Shadowform Hero Power to clear threat {top_threat.display_name} ({top_threat.attack}/{top_threat.health})"
                    best_score = (13.0 if cost == 0 else 9.2) + threat_score * 0.4
                elif state.enemy_hero.effective_hp <= self.cfg.enemy_low_hp_race_threshold:
                    best_score += 2.5

        return Action(
            action_type=ActionType.HERO_POWER,
            source_pos=state.friendly_hero.hero_power_pos,
            target_pos=best_target_pos,
            score=best_score,
            card_name="Mind Spike",
            reason=best_reason,
        )

    def _generate_attack_actions(self, state: GameState, is_lethal: bool) -> list[Action]:
        """Smart minion attack selection: Taunts -> Lethal -> High-value trades vs Face."""
        actions: list[Action] = []
        attackers = [m for m in state.friendly_minions if m.can_attack and m.attack > 0]
        if not attackers:
            return actions

        taunts = state.enemy_taunts
        enemy_minions = [m for m in state.enemy_board if not m.is_location]

        for atk in attackers:
            if taunts:
                # Must attack a Taunt; pick the cleanest kill / most efficient target
                for t in taunts:
                    score = self.evaluator.score_trade(atk, t, state)
                    actions.append(
                        Action(
                            action_type=ActionType.ATTACK,
                            source_pos=atk.screen_pos,
                            target_pos=t.screen_pos,
                            score=score + (12.0 if is_lethal else 0.0),
                            card_name=atk.display_name,
                            reason=f"Clear Taunt {t.display_name} ({t.attack}/{t.health}) with {atk.display_name}",
                        )
                    )
                continue

            if is_lethal:
                actions.append(
                    Action(
                        action_type=ActionType.ATTACK,
                        source_pos=atk.screen_pos,
                        target_pos=HearthstoneLayout.ENEMY_HERO_POS,
                        score=32.0 + atk.attack,
                        card_name=atk.display_name,
                        reason=f"Lethal push: {atk.display_name} ({atk.attack} dmg) -> enemy hero",
                    )
                )
                continue

            # Evaluate hitting face
            face_score = self.evaluator.score_face_attack(atk, state)
            actions.append(
                Action(
                    action_type=ActionType.ATTACK,
                    source_pos=atk.screen_pos,
                    target_pos=HearthstoneLayout.ENEMY_HERO_POS,
                    score=face_score,
                    card_name=atk.display_name,
                    reason=f"Face attack: {atk.display_name} ({atk.attack}/{atk.health}) -> enemy hero (score={face_score:.1f})",
                )
            )

            # Evaluate trading into each enemy minion
            for enemy in enemy_minions:
                trade_score = self.evaluator.score_trade(atk, enemy, state)
                if trade_score > 0:
                    actions.append(
                        Action(
                            action_type=ActionType.ATTACK,
                            source_pos=atk.screen_pos,
                            target_pos=enemy.screen_pos,
                            score=trade_score,
                            card_name=atk.display_name,
                            reason=(
                                f"Smart trade: {atk.display_name} ({atk.attack}/{atk.health}) -> "
                                f"{enemy.display_name} ({enemy.attack}/{enemy.health}) (score={trade_score:.1f})"
                            ),
                        )
                    )

        return actions
