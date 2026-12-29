"""Board evaluation, lethal calculation, location targeting, and smart trade vs face scoring."""

from __future__ import annotations

from dataclasses import dataclass

from hsonyx.config import StrategyConfig
from hsonyx.models import BoardMinion, GameState, HandCard


@dataclass
class LethalReport:
    is_lethal: bool
    total_damage: int
    enemy_effective_hp: int
    board_damage: int
    burst_damage: int
    hero_power_damage: int
    blocked_by_taunt: bool = False


class BoardEvaluator:
    """Evaluates Shadow Priest lethal reach, minion threats, trades, and location targets."""

    def __init__(self, config: StrategyConfig | None = None) -> None:
        self.cfg = config or StrategyConfig()

    def minion_threat_score(self, enemy: BoardMinion, state: GameState) -> float:
        """Estimate how dangerous an enemy minion is to leave alive."""
        if enemy.is_location:
            return 0.0
        score = enemy.attack * 2.4 + enemy.health * 0.7
        if enemy.has_taunt:
            score += 4.5
        if enemy.has_divine_shield:
            score += 1.5
        # Escalate threat if our own hero HP is getting low
        my_hp = state.friendly_hero.effective_hp
        if my_hp <= self.cfg.low_hp_defensive_threshold:
            score *= 1.5
        if enemy.attack >= my_hp:
            score += 20.0
        # High-value aura/engine minions on our side make enemy attackers scarier
        if state.voidtouched_count > 0 or state.has_papercraft_angel:
            score += enemy.attack * 0.6
        return score

    def enemy_board_attack_total(self, state: GameState) -> int:
        return sum(m.attack for m in state.enemy_board if not m.is_location)

    def estimate_lethal(self, state: GameState) -> LethalReport:
        """Estimate maximum realistic damage to enemy hero this turn (conservative)."""
        enemy_hp = state.enemy_hero.effective_hp
        my_hp = state.friendly_hero.effective_hp
        mana = state.mana_available
        vt = state.voidtouched_count
        spell_dmg = state.spell_damage_bonus
        has_needle = state.has_shadowcloth_needle
        needle_dur = state.friendly_hero.weapon_durability or (3 if has_needle else 0)
        taunts = state.enemy_taunts

        # Account for Voidtouched Attendant possibly being played from hand this turn
        vt_in_hand = [
            c for c in state.hand
            if c.card_info and c.card_info.effect.hero_damage_aura > 0 and c.effective_cost <= mana
        ]

        # Ready minion face damage (blocked if enemy has Taunts we can't remove)
        ready_minions = [m for m in state.friendly_minions if m.can_attack and m.attack > 0]
        raw_board_dmg = sum(m.attack + vt for m in ready_minions)

        # Open location (+2 atk on a ready friendly minion adds +2 immediate dmg)
        open_locs = [loc for loc in state.friendly_locations if loc.location_open]
        if open_locs and ready_minions:
            raw_board_dmg += 2 * min(len(open_locs), len(ready_minions))

        # Rough Taunt check: estimate if we can punch through Taunts with minion attacks
        blocked_by_taunt = False
        board_dmg = raw_board_dmg
        if taunts:
            taunt_hp = sum(t.health + (1 if t.has_divine_shield else 0) for t in taunts)
            minion_raw_sum = sum(m.attack for m in ready_minions)
            if minion_raw_sum < taunt_hp:
                blocked_by_taunt = True
                board_dmg = 0
            else:
                # Subtract weakest damage spent clearing taunts
                board_dmg = max(0, raw_board_dmg - taunt_hp - vt * len(taunts))

        # Hand burst spells/battlecries ordered greedily within remaining mana budget
        rem_mana = mana
        burst_dmg = 0
        self_dmg_accum = 0
        if vt_in_hand and rem_mana >= vt_in_hand[0].effective_cost:
            # Simulating playing 1 Voidtouched first if affordable & profitable
            cand_vt = vt_in_hand[0]
            if len([c for c in state.hand if c is not cand_vt and c.effective_cost <= rem_mana - cand_vt.effective_cost]) >= 1 or len(ready_minions) >= 2:
                vt += 1
                rem_mana -= cand_vt.effective_cost
                # Each ready minion hits for +1 more with Voidtouched
                if not blocked_by_taunt:
                    board_dmg += len(ready_minions)

        killable_minions = [
            m for m in (state.enemy_board + state.friendly_minions)
            if not m.is_location and m.health <= 2 + spell_dmg
        ]
        remaining_killable = len(killable_minions)

        # Sort burst cards by damage-per-mana descending
        burst_candidates: list[tuple[float, int, int, int, bool]] = []
        # (efficiency, cost, enemy_dmg, self_dmg, is_shadow)
        for c in state.hand:
            eff = c.effective_effect
            cost = c.effective_cost
            if cost > rem_mana:
                continue
            dmg = 0
            s_dmg = 0
            if eff.damage_enemy_hero > 0:
                dmg = eff.damage_enemy_hero + spell_dmg + vt
            elif eff.damage_both_heroes > 0:
                dmg = eff.damage_both_heroes + (spell_dmg if c.card_info and c.card_info.card_type.value == "spell" else 0) + vt
                s_dmg = eff.damage_both_heroes + (spell_dmg if c.card_info and c.card_info.card_type.value == "spell" else 0) + vt
            elif eff.bonus_hero_damage_if_target_dies > 0 and remaining_killable > 0:
                dmg = eff.bonus_hero_damage_if_target_dies + spell_dmg + vt
                remaining_killable -= 1
            elif eff.damage_random_enemy > 0 and not state.enemy_board:
                dmg = eff.damage_random_enemy + spell_dmg + vt
            elif c.card_info and c.card_info.name_en == "Snake Oil" and spell_dmg > 0:
                dmg = spell_dmg + vt
            if dmg > 0:
                ratio = dmg / max(0.5, float(cost))
                burst_candidates.append((ratio, cost, dmg, s_dmg, c.is_shadow_spell))

        burst_candidates.sort(key=lambda x: (-x[0], x[1]))
        used_needle = 0
        for _, cost, dmg, s_dmg, is_shadow in burst_candidates:
            if cost <= rem_mana and self_dmg_accum + s_dmg < my_hp:
                rem_mana -= cost
                burst_dmg += dmg
                self_dmg_accum += s_dmg
                if has_needle and is_shadow and used_needle < needle_dur:
                    burst_dmg += 1 + vt
                    used_needle += 1

        # Hero Power (Mind Spike: 2 dmg + Voidtouched aura)
        hp_cost = state.effective_hero_power_cost
        hp_dmg = 0
        if state.friendly_hero.hero_power_usable and hp_cost <= rem_mana:
            hp_dmg = state.friendly_hero.hero_power_damage + vt
        elif state.has_papercraft_angel and state.friendly_hero.hero_power_usable:
            hp_dmg = state.friendly_hero.hero_power_damage + vt

        total = board_dmg + burst_dmg + hp_dmg
        return LethalReport(
            is_lethal=total >= enemy_hp,
            total_damage=total,
            enemy_effective_hp=enemy_hp,
            board_damage=board_dmg,
            burst_damage=burst_dmg,
            hero_power_damage=hp_dmg,
            blocked_by_taunt=blocked_by_taunt,
        )

    def score_trade(self, attacker: BoardMinion, defender: BoardMinion, state: GameState) -> float:
        """Score a friendly minion attacking an enemy minion. Positive = good trade."""
        atk_a = attacker.attack
        hp_a = attacker.health
        atk_d = defender.attack
        hp_d = defender.health

        kills_defender = atk_a >= hp_d and not defender.has_divine_shield
        attacker_dies = atk_d >= hp_a and not attacker.has_divine_shield
        threat = self.minion_threat_score(defender, state)

        # Protect our high-value aura minions from unnecessary suicide trades
        attacker_value = attacker.attack * 1.4 + attacker.health * 0.9
        attacker_info = state.minion_info(attacker)
        if attacker_info:
            eff = attacker_info.effect
            if eff.hero_damage_aura > 0:
                attacker_value += 4.5
            elif eff.zero_cost_hero_power or eff.spell_damage > 0:
                attacker_value += 3.0

        score = 0.0
        if defender.has_taunt:
            # Must clear Taunt to unlock board face damage
            score += 8.0 + (6.0 if kills_defender else 1.5)

        if kills_defender and not attacker_dies:
            # Free value kill! Strongly favored unless racing immediate lethal
            score += 5.5 + threat * 0.9
        elif kills_defender and attacker_dies:
            # 1-for-1 trade: compare threat removed vs value lost
            score += threat * 1.15 - attacker_value * 0.85
        elif defender.has_divine_shield:
            # Popping shield on high-threat minion with small token is nice
            score += (threat * 0.5 - attacker_value * 0.7) if not attacker_dies else -3.0
        else:
            # Incomplete chip trade: usually bad unless forced by Taunt or finishing threat next
            score += threat * 0.25 - attacker_value * 0.95 - 1.5

        # Racing adjustment: when enemy HP is very low and our HP is safe, slightly bias toward face
        if (
            not defender.has_taunt
            and state.enemy_hero.effective_hp <= self.cfg.enemy_low_hp_race_threshold
            and state.friendly_hero.effective_hp > self.cfg.low_hp_defensive_threshold
        ):
            score -= 3.5

        # Defensive adjustment: if enemy board threatens lethal next turn, strongly favor clearing
        if (
            self.enemy_board_attack_total(state) >= state.friendly_hero.effective_hp - 2
            and kills_defender
        ):
            score += 7.0

        return score

    def score_face_attack(self, attacker: BoardMinion, state: GameState) -> float:
        """Score a friendly minion hitting the enemy hero directly."""
        if state.enemy_taunts:
            return -999.0
        vt = state.voidtouched_count
        dmg = attacker.attack + vt
        score = dmg * 1.35 + 1.0
        # Stronger face incentive when opponent is close to burn lethal range
        if state.enemy_hero.effective_hp <= self.cfg.enemy_low_hp_race_threshold:
            score += 3.0
        # Stronger face incentive when we hold Voidtouched Attendant
        if vt > 0:
            score += vt * 1.8
        # Slight penalty when enemy has a huge scary board threatening us next turn
        enemy_atk = self.enemy_board_attack_total(state)
        if enemy_atk >= state.friendly_hero.effective_hp:
            score -= 6.5
        elif state.friendly_hero.effective_hp <= self.cfg.low_hp_defensive_threshold:
            score -= 2.5
        return score

    def choose_best_location_target(self, state: GameState) -> BoardMinion | None:
        """Pick the best friendly minion to receive Cathedral of Atonement (+2/+1 and draw 1).

        Never returns None if any valid friendly minion exists.
        Never returns an enemy minion or another location.
        """
        candidates = [m for m in state.friendly_minions if not m.is_location]
        if not candidates:
            return None

        enemy_atk_max = max((m.attack for m in state.enemy_board if not m.is_location), default=0)
        best: BoardMinion | None = None
        best_score = -999.0

        for m in candidates:
            score = 0.0
            # Immediate +2 damage value if this minion can attack this turn!
            if m.can_attack:
                score += 6.5
            # Huge value protecting key aura minions above common 1-3 dmg removal
            minion_info = state.minion_info(m)
            if minion_info:
                eff = minion_info.effect
                if eff.hero_damage_aura > 0:
                    score += 5.5
                elif eff.zero_cost_hero_power:
                    score += 4.5
                elif eff.spell_damage > 0:
                    score += 3.5
            # Prefer buffing minions that survive an enemy minion hit after +1 HP
            if m.health == 1:
                score += 2.2  # moves out of 1-dmg ping range
            if enemy_atk_max > 0 and m.health <= enemy_atk_max < m.health + 1:
                score += 2.5
            # Slight preference for higher current health (stickier body to hold +2/+1)
            score += min(m.health, 5) * 0.45
            # Small bonus for lower-attack utility body? Actually higher stickiness beats wasted overkill
            if m.has_taunt:
                score += 1.0
            if m.has_divine_shield:
                score += 2.0

            if score > best_score:
                best_score = score
                best = m

        return best

    def score_mind_sear_target(self, target: BoardMinion, state: GameState, is_lethal_push: bool) -> float:
        """Score a minion target for Mind Sear (Deal 2 to a minion; if it dies, deal 3 to enemy hero)."""
        dmg = 2 + state.spell_damage_bonus
        kills = target.health <= dmg and not target.has_divine_shield

        if not target.is_friendly:
            threat = self.minion_threat_score(target, state)
            if kills:
                return 9.0 + threat * 1.1 + (8.0 if is_lethal_push else 0.0)
            if target.has_divine_shield:
                return 1.5 + threat * 0.2
            # Damaging a 3+ HP enemy minion without killing it misses the 3 face damage bonus
            return threat * 0.45 - 1.5
        else:
            # Emergency lethal line: Mind Sear our own <=2 HP minion to trigger 3+1 face dmg!
            if is_lethal_push and kills:
                return 7.0
            return -10.0
