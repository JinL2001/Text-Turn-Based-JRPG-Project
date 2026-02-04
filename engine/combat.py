from __future__ import annotations

import random
from typing import Dict, Any, Tuple, Optional
from .models import GameState, Combatant, StatusEffect

ELEMENTS = ["fire","water","earth","wind","thunder","light","dark"]

def _resist_multiplier(target: Combatant, element: Optional[str]) -> float:
    if not element:
        return 1.0
    r = target.resistance.get(element, 0.0)
    # r>0 means resist (reduce damage); r<0 means weakness (increase)
    return max(0.05, 1.0 - r)

def _apply_status(target: Combatant, status_id: str, turns: int):
    if status_id == "slow":
        target.statuses.append(StatusEffect(id="slow", name="迟缓", turns_left=turns, speed_mult=0.7))
    elif status_id == "weaken":
        target.statuses.append(StatusEffect(id="weaken", name="虚弱", turns_left=turns, damage_dealt_mult=0.85))
    else:
        target.statuses.append(StatusEffect(id=status_id, name=status_id, turns_left=turns))

def tick_statuses(c: Combatant):
    # decrease turns, remove expired
    new_list = []
    for s in c.statuses:
        s.turns_left -= 1
        if s.turns_left > 0:
            new_list.append(s)
    c.statuses = new_list

def _status_mults(c: Combatant):
    dmg_taken = 1.0
    dmg_dealt = 1.0
    spe_mult = 1.0
    for s in c.statuses:
        dmg_taken *= s.damage_taken_mult
        dmg_dealt *= s.damage_dealt_mult
        spe_mult *= s.speed_mult
    return dmg_taken, dmg_dealt, spe_mult

def effective_speed(c: Combatant) -> float:
    _, _, spe_mult = _status_mults(c)
    return c.spe * spe_mult

def can_use_skill(c: Combatant, skill: Dict[str, Any]) -> bool:
    sid = skill.get("id")
    if sid and c.cooldowns.get(sid, 0) > 0:
        return False
    if c.energy < int(skill.get("cost", 0)):
        return False
    return True

def end_turn_cooldowns(c: Combatant):
    for k in list(c.cooldowns.keys()):
        if c.cooldowns[k] > 0:
            c.cooldowns[k] -= 1
        if c.cooldowns[k] <= 0:
            c.cooldowns.pop(k, None)

def apply_skill(attacker: Combatant, defender: Combatant, skill_id: str, skill: Dict[str, Any]) -> Tuple[str, int]:
    # returns (narration, damage)
    attacker.guarding = False  # using skill cancels guard
    s_type = skill.get("type")
    cost = int(skill.get("cost", 0))
    cd = int(skill.get("cooldown", 0))
    power = float(skill.get("power", 1.0))
    element = skill.get("element")

    attacker.energy = max(0, attacker.energy - cost)
    if cd > 0:
        attacker.cooldowns[skill_id] = cd

    dmg_taken_mult_attacker, dmg_dealt_mult_attacker, _ = _status_mults(attacker)
    dmg_taken_mult_defender, _, _ = _status_mults(defender)

    if s_type == "guard":
        attacker.guarding = True
        return f"{attacker.name} 进入防御姿态。", 0

    base = attacker.att if s_type in ("attack",) else attacker.mag
    raw = base * power - defender.defense * 0.35
    raw = max(1.0, raw)

    # guarding reduces damage
    guard_mult = 0.55 if defender.guarding else 1.0

    # status multipliers
    raw *= dmg_dealt_mult_attacker
    raw *= dmg_taken_mult_defender

    # elemental resist
    raw *= _resist_multiplier(defender, element)

    dmg = int(round(raw * guard_mult))
    defender.hp = max(0, defender.hp - dmg)

    # optional status
    st = skill.get("status")
    extra = ""
    if st and defender.hp > 0:
        chance = float(st.get("chance", 0.0))
        if random.random() < chance:
            _apply_status(defender, st.get("id"), int(st.get("turns", 1)))
            extra = f"（{defender.name} 陷入 {st.get('id')}）"

    return f"{attacker.name} 使用【{skill.get('name', skill_id)}】！造成 {dmg} 点伤害。{extra}", dmg

def battle_round(state: GameState, skills: Dict[str, Any], enemy_ai_pick_skill) -> Dict[str, Any]:
    """Execute a full round: player action already applied outside; then enemy acts if alive."""
    if not state.battle.in_battle or not state.battle.enemy:
        return {"ok": False, "error": "not in battle"}

    p = state.player
    e = state.battle.enemy

    # Determine order by speed each round (simple)
    # We assume player already acted; now enemy acts if alive
    if e.is_alive():
        pick = enemy_ai_pick_skill(state, skills)
        s = skills.get(pick, skills["attack"])
        narration, _ = apply_skill(e, p, pick, {**s, "id": pick})
        state.push_log(e.name, narration, "battle")
        state.battle.last_enemy_skill = pick

    # End of round ticks
    for c in (p, e):
        tick_statuses(c)
        end_turn_cooldowns(c)
        # energy regen (from your docs: 1 per turn)
        c.energy = min(c.max_energy, c.energy + 1)
        c.guarding = False  # guard lasts one enemy hit / one round

    state.battle.turn += 1

    # Check end
    result = {"ok": True, "battle_over": False}
    if not p.is_alive():
        result["battle_over"] = True
        result["winner"] = "enemy"
    elif not e.is_alive():
        result["battle_over"] = True
        result["winner"] = "player"
    return result
