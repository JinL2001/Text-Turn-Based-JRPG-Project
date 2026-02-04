from __future__ import annotations

from typing import Dict, Any, Optional
from .models import GameState
from . import combat as combat_mod


def enter_node(state: GameState, story_nodes: Dict[str, Any], node_id: str):
    state.node_id = node_id
    node = story_nodes[node_id]
    title = node.get("title", "")
    if title:
        state.push_log("SYSTEM", f"== {title} ==", "system")
    for line in node.get("text", []):
        state.push_log("NARRATOR", line, "narration")


def apply_rest(state: GameState):
    # simple rest effect
    state.player.hp = min(state.player.max_hp, state.player.hp + 12)
    state.player.energy = min(state.player.max_energy, state.player.energy + 6)


def handle_choice(state: GameState, story_nodes: Dict[str, Any], enemies: Dict[str, Any],
                  choice_id: str) -> Optional[Dict[str, Any]]:
    node = story_nodes[state.node_id]
    # match choice
    choices = node.get("choices", [])
    choice = None
    for c in choices:
        if c.get("id") == choice_id:
            choice = c
            break
    if not choice:
        return {"ok": False, "error": "invalid_choice"}

    # rest
    if choice.get("rest"):
        apply_rest(state)

    # start battle
    if choice.get("start_battle"):
        enemy_id = choice["start_battle"]
        start_battle(state, enemies, enemy_id)

    nxt = choice.get("next")
    if nxt:
        enter_node(state, story_nodes, nxt)
    return {"ok": True}


def set_player_name(state: GameState, name: str):
    name = (name or "").strip()
    if not name:
        return
    state.player_name = name
    state.player.name = name


def start_battle(state: GameState, enemies: Dict[str, Any], enemy_id: str):
    e_def = enemies[enemy_id]
    from .models import Combatant, BattleState
    enemy = Combatant(
        name=e_def["name"], level=e_def.get("level", 1),
        hp=e_def["stats"]["hp"], max_hp=e_def["stats"]["hp"],
        att=e_def["stats"]["att"], mag=e_def["stats"]["mag"],
        defense=e_def["stats"]["def"], spe=e_def["stats"]["spe"],
        energy=8, max_energy=8,
        resistance=e_def.get("resistance", {})
    )
    state.battle = BattleState(in_battle=True, enemy_id=enemy_id, enemy=enemy, turn=1)
    state.push_log("SYSTEM", f"战斗开始：你遇到了【{enemy.name}】！", "system")
