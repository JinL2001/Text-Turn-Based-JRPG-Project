from __future__ import annotations

import os
import json
import random
from typing import Dict, Any

from flask import Flask, request, jsonify, send_from_directory
from dotenv import load_dotenv

from engine.models import GameState
from engine.story import enter_node, handle_choice, set_player_name
from engine import combat as combat_mod
from engine import llm as llm_mod

load_dotenv()

APP_PORT = 8888

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "engine", "data")
WEB_DIR = os.path.join(BASE_DIR, "web")

def load_json(name: str) -> Dict[str, Any]:
    with open(os.path.join(DATA_DIR, name), "r", encoding="utf-8") as f:
        return json.load(f)

STORY_NODES = load_json("story_nodes.json")
SKILLS = load_json("skills.json")
ITEMS = load_json("items.json")
ENEMIES = load_json("enemies.json")

WORLD_CONTEXT = (
    "死神离世，亡者不眠；光之教会以祈祷替代死亡秩序，但只赐福被允许者。"
    "玩家是转生者，意识只能停留在文字中。世界存在吞噬记忆的‘暴食’。"
)

# In-memory sessions (MVP). You can persist to disk later.
SESSIONS: Dict[str, GameState] = {}

app = Flask(__name__, static_folder=WEB_DIR, static_url_path="")

@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")

@app.get("/<path:path>")
def static_files(path):
    return send_from_directory(WEB_DIR, path)

def _get_state(session_id: str) -> GameState:
    if session_id not in SESSIONS:
        st = GameState(session_id=session_id)
        SESSIONS[session_id] = st
        enter_node(st, STORY_NODES, st.node_id)
    return SESSIONS[session_id]

@app.post("/api/new_game")
def new_game():
    st = GameState()
    SESSIONS[st.session_id] = st
    enter_node(st, STORY_NODES, st.node_id)
    return jsonify({"ok": True, "session_id": st.session_id, "state": serialize_state(st)})

@app.get("/api/state")
def get_state():
    session_id = request.args.get("session_id", "").strip()
    if not session_id:
        return jsonify({"ok": False, "error": "missing_session_id"}), 400
    st = _get_state(session_id)
    return jsonify({"ok": True, "state": serialize_state(st)})

@app.post("/api/story/choice")
def story_choice():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "").strip()
    choice_id = (data.get("choice_id") or "").strip()
    user_input = (data.get("user_input") or "").strip()

    if not session_id or not choice_id:
        return jsonify({"ok": False, "error": "missing_params"}), 400

    st = _get_state(session_id)

    # If current node expects input, handle it
    node = STORY_NODES.get(st.node_id, {})
    expects = node.get("expects_input")
    if expects == "name" and user_input:
        set_player_name(st, user_input)
        st.push_log("SYSTEM", f"你的新名字是：{st.player_name}", "system")

    ret = handle_choice(st, STORY_NODES, ENEMIES, choice_id)

    return jsonify({"ok": True, "state": serialize_state(st), "result": ret})

@app.post("/api/npc/talk")
def npc_talk():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "").strip()
    npc_name = (data.get("npc_name") or "").strip()
    player_text = (data.get("player_text") or "").strip()

    if not session_id or not npc_name or not player_text:
        return jsonify({"ok": False, "error": "missing_params"}), 400

    st = _get_state(session_id)

    # store memory per npc
    mem = st.npc_memory.setdefault(npc_name, [])
    mem.append({"role":"user","content": player_text})

    if llm_mod.enabled("LLM_NPC", "1"):
        reply = llm_mod.npc_reply(npc_name, WORLD_CONTEXT, mem, player_text)
    else:
        reply = f"{npc_name} 没有回应。"

    mem.append({"role":"assistant","content": reply})

    st.push_log(st.player_name, player_text, "dialogue")
    st.push_log(npc_name, reply, "dialogue")

    return jsonify({"ok": True, "state": serialize_state(st)})

def _enemy_ai_pick_skill(state: GameState, skills: Dict[str, Any]) -> str:
    enemy_id = state.battle.enemy_id
    e_def = ENEMIES.get(enemy_id, {})
    enemy = state.battle.enemy
    if not enemy:
        return "attack"

    # Build candidate skill list: from enemy weights and off-cooldown & energy
    candidates = []
    total_w = 0
    for sw in e_def.get("skill_weights", []):
        sid = sw["skill_id"]
        w = int(sw.get("weight", 0))
        s = skills.get(sid)
        if not s:
            continue
        # check cooldown & energy
        if enemy.cooldowns.get(sid, 0) > 0:
            continue
        if enemy.energy < int(s.get("cost", 0)):
            continue
        if w <= 0:
            continue
        candidates.append((sid, w))
        total_w += w

    # If LLM battle ai enabled, let LLM decide among *available* skills only
    if llm_mod.enabled("LLM_BATTLE_AI", "0") and candidates:
        avail = {sid: skills[sid] for sid, _ in candidates}
        brief = battle_brief(state)
        pick = llm_mod.choose_enemy_skill(enemy.name, avail, brief)
        if pick in avail:
            return pick

    # Otherwise weighted random
    if not candidates:
        return "attack"
    r = random.randint(1, total_w)
    acc = 0
    for sid, w in candidates:
        acc += w
        if r <= acc:
            return sid
    return candidates[-1][0]

def battle_brief(st: GameState) -> str:
    p = st.player
    e = st.battle.enemy
    if not e:
        return ""
    return (
        f"回合{st.battle.turn}; "
        f"玩家HP {p.hp}/{p.max_hp}, 精力 {p.energy}/{p.max_energy}; "
        f"敌HP {e.hp}/{e.max_hp}, 精力 {e.energy}/{e.max_energy}; "
        f"玩家状态 {[s.id for s in p.statuses]}; 敌状态 {[s.id for s in e.statuses]}; "
        f"敌上次技能 {st.battle.last_enemy_skill}"
    )

@app.post("/api/battle/action")
def battle_action():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "").strip()
    action = (data.get("action") or "").strip()  # "skill" or "item"
    skill_id = (data.get("skill_id") or "").strip()
    item_id = (data.get("item_id") or "").strip()

    if not session_id:
        return jsonify({"ok": False, "error": "missing_session_id"}), 400

    st = _get_state(session_id)
    if not st.battle.in_battle or not st.battle.enemy:
        return jsonify({"ok": False, "error": "not_in_battle"}), 400

    p = st.player
    e = st.battle.enemy

    # Player action
    if action == "item":
        if item_id not in ITEMS:
            return jsonify({"ok": False, "error": "bad_item"}), 400
        if st.inventory.get(item_id, 0) <= 0:
            return jsonify({"ok": False, "error": "no_item"}), 400
        it = ITEMS[item_id]
        eff = it.get("effect", {})
        heal = int(eff.get("heal", 0))
        energy = int(eff.get("energy", 0))
        if heal:
            p.hp = min(p.max_hp, p.hp + heal)
        if energy:
            p.energy = min(p.max_energy, p.energy + energy)
        st.inventory[item_id] -= 1
        st.push_log(st.player_name, f"使用道具【{it['name']}】。", "battle")
    else:
        # skill
        if not skill_id:
            skill_id = "attack"
        s = SKILLS.get(skill_id)
        if not s:
            return jsonify({"ok": False, "error": "bad_skill"}), 400

        # guard handled as skill
        # check cooldown and energy
        if p.cooldowns.get(skill_id, 0) > 0:
            return jsonify({"ok": False, "error": "skill_on_cooldown"}), 400
        if p.energy < int(s.get("cost", 0)):
            return jsonify({"ok": False, "error": "not_enough_energy"}), 400

        narration, _ = combat_mod.apply_skill(p, e, skill_id, {**s, "id": skill_id})
        st.push_log(st.player_name, narration, "battle")

    # Enemy acts + end-of-round
    round_result = combat_mod.battle_round(st, SKILLS, _enemy_ai_pick_skill)

    # Resolve battle end
    if round_result.get("battle_over"):
        if round_result.get("winner") == "player":
            enemy_id = st.battle.enemy_id
            e_def = ENEMIES.get(enemy_id, {})
            st.push_log("SYSTEM", f"你击败了【{st.battle.enemy.name}】！", "system")
            # rewards
            st.xp += int(e_def.get("xp", 0))
            st.gold += int(e_def.get("gold", 0))
            # loot
            for lo in e_def.get("loot", []):
                if random.random() < float(lo.get("chance", 0.0)):
                    iid = lo["item_id"]
                    st.inventory[iid] = st.inventory.get(iid, 0) + 1
                    st.push_log("SYSTEM", f"掉落：{ITEMS[iid]['name']} x1", "system")
            # end battle
            st.battle.in_battle = False
            st.battle.enemy = None
            st.battle.enemy_id = None
        else:
            st.push_log("SYSTEM", "你倒下了……（Demo：自动复活到 1HP）", "system")
            p.hp = 1
            st.battle.in_battle = False
            st.battle.enemy = None
            st.battle.enemy_id = None

    return jsonify({"ok": True, "state": serialize_state(st), "round": round_result})

@app.post("/api/battle/autopilot")
def battle_autopilot():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "").strip()
    if not session_id:
        return jsonify({"ok": False, "error": "missing_session_id"}), 400
    st = _get_state(session_id)
    if not st.battle.in_battle:
        return jsonify({"ok": False, "error": "not_in_battle"}), 400
    if not llm_mod.enabled("LLM_PLAYER_AUTOPILOT", "0"):
        return jsonify({"ok": False, "error": "autopilot_disabled"}), 400

    brief = battle_brief(st)
    pick = llm_mod.choose_player_skill(SKILLS, brief)
    # execute as battle_action
    request_json = {"session_id": session_id, "action": "skill", "skill_id": pick}
    # reuse internal function by calling directly:
    # (simpler: just call the same logic inline)
    data = request_json
    p = st.player
    e = st.battle.enemy
    s = SKILLS.get(pick, SKILLS["attack"])
    if p.cooldowns.get(pick, 0) == 0 and p.energy >= int(s.get("cost", 0)):
        narration, _ = combat_mod.apply_skill(p, e, pick, {**s, "id": pick})
        st.push_log(st.player_name, narration, "battle")
    else:
        narration, _ = combat_mod.apply_skill(p, e, "attack", {**SKILLS["attack"], "id": "attack"})
        st.push_log(st.player_name, narration, "battle")

    round_result = combat_mod.battle_round(st, SKILLS, _enemy_ai_pick_skill)

    if round_result.get("battle_over"):
        # same as above
        if round_result.get("winner") == "player":
            enemy_id = st.battle.enemy_id
            e_def = ENEMIES.get(enemy_id, {})
            st.push_log("SYSTEM", f"你击败了【{st.battle.enemy.name}】！", "system")
            st.xp += int(e_def.get("xp", 0))
            st.gold += int(e_def.get("gold", 0))
            for lo in e_def.get("loot", []):
                if random.random() < float(lo.get("chance", 0.0)):
                    iid = lo["item_id"]
                    st.inventory[iid] = st.inventory.get(iid, 0) + 1
                    st.push_log("SYSTEM", f"掉落：{ITEMS[iid]['name']} x1", "system")
            st.battle.in_battle = False
            st.battle.enemy = None
            st.battle.enemy_id = None
        else:
            st.push_log("SYSTEM", "你倒下了……（Demo：自动复活到 1HP）", "system")
            st.player.hp = 1
            st.battle.in_battle = False
            st.battle.enemy = None
            st.battle.enemy_id = None

    return jsonify({"ok": True, "state": serialize_state(st), "round": round_result})

def serialize_state(st: GameState) -> Dict[str, Any]:
    node = STORY_NODES.get(st.node_id, {})
    return {
        "session_id": st.session_id,
        "player_name": st.player_name,
        "node_id": st.node_id,
        "node": {
            "title": node.get("title"),
            "npc": node.get("npc"),
            "choices": node.get("choices", []),
            "expects_input": node.get("expects_input")
        },
        "log": st.log[-250:],  # keep last 250 lines
        "player": {
            "hp": st.player.hp, "max_hp": st.player.max_hp,
            "energy": st.player.energy, "max_energy": st.player.max_energy,
            "statuses": [s.id for s in st.player.statuses],
            "cooldowns": st.player.cooldowns,
        },
        "battle": {
            "in_battle": st.battle.in_battle,
            "turn": st.battle.turn,
            "enemy": None if not st.battle.enemy else {
                "name": st.battle.enemy.name,
                "hp": st.battle.enemy.hp,
                "max_hp": st.battle.enemy.max_hp,
                "energy": st.battle.enemy.energy,
                "max_energy": st.battle.enemy.max_energy,
                "statuses": [s.id for s in st.battle.enemy.statuses],
                "cooldowns": st.battle.enemy.cooldowns,
            }
        },
        "inventory": [{"id": iid, "name": ITEMS[iid]["name"], "count": c} for iid, c in st.inventory.items() if c > 0],
        "gold": st.gold,
        "xp": st.xp,
        "level": st.level
    }

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=APP_PORT, debug=True)
