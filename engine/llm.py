from __future__ import annotations

import os
from typing import Dict, Any, List

from openai import OpenAI


def _client() -> OpenAI:
    return OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))


def enabled(flag_env: str, default: str = "0") -> bool:
    return os.environ.get(flag_env, default).strip() == "1"


def model_name() -> str:
    return os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")


def _safe_trim(messages: List[Dict[str, str]], max_turns: int = 10) -> List[Dict[str, str]]:
    if len(messages) <= max_turns:
        return messages
    return messages[-max_turns:]


def _llm_text(messages: List[Dict[str, str]], instructions: str, *, max_tokens: int = 240) -> str:
    """
    Compatible wrapper:
    - If SDK supports Responses API: client.responses.create(...)
    - Else fallback to Chat Completions: client.chat.completions.create(...)
    """
    client = _client()

    # Prefer Responses API if present
    if hasattr(client, "responses"):
        r = client.responses.create(
            model=model_name(),
            instructions=instructions,
            input=messages,
        )
        return (getattr(r, "output_text", "") or "").strip()

    # Fallback: Chat Completions API
    # Merge instructions into system message
    chat_messages: List[Dict[str, str]] = []
    if instructions:
        chat_messages.append({"role": "system", "content": instructions})

    for m in messages:
        role = m.get("role", "user")
        # Map developer -> system for chat completions compatibility
        if role == "developer":
            role = "system"
        chat_messages.append({"role": role, "content": m.get("content", "")})

    resp = client.chat.completions.create(
        model=model_name(),
        messages=chat_messages,
        temperature=0.7,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def npc_reply(
    npc_name: str,
    world_context: str,
    conversation: List[Dict[str, str]],
    player_text: str,
) -> str:
    """Return a short in-character NPC reply (Chinese)."""
    if not os.environ.get("OPENAI_API_KEY"):
        return f"（未配置 OPENAI_API_KEY，{npc_name} 只是沉默地看着你。）"

    convo = _safe_trim(conversation + [{"role": "user", "content": player_text}], max_turns=12)

    instructions = (
        "你在做文字RPG的NPC对话。要求：\n"
        "1) 全程中文；2) 语气符合角色；3) 不要写系统提示；4) 每次回复 1-4 句话；\n"
        "5) 不要虚构玩家未做过的行为；6) 如果玩家问剧情外问题，礼貌引回世界观。\n"
        "7) 文字更有氛围：暗黑奇幻、克制、带一点神秘感。\n"
    )

    prompt = [
        {"role": "developer", "content": f"世界观摘要：{world_context}\nNPC：{npc_name}。保持暗黑奇幻风格。"},
        *convo,
    ]

    out = _llm_text(prompt, instructions, max_tokens=220)
    return out or "……"


def choose_enemy_skill(enemy_name: str, skills: Dict[str, Any], state_brief: str) -> str:
    """LLM picks enemy skill id; must be one of provided."""
    if not os.environ.get("OPENAI_API_KEY"):
        return "attack"

    skill_list = [
        {
            "id": sid,
            "name": s.get("name"),
            "cost": s.get("cost", 0),
            "cooldown": s.get("cooldown", 0),
            "type": s.get("type"),
            "element": s.get("element"),
        }
        for sid, s in skills.items()
    ]

    instructions = "你是回合制RPG的战斗AI。你只能输出一个技能id（严格匹配），不要输出任何其它文字。"

    user = (
        f"敌人：{enemy_name}\n"
        f"战场摘要：{state_brief}\n"
        f"可用技能列表（id/name/cost/cooldown/type/element）：{skill_list}\n"
        "只返回一个技能id。"
    )

    out = _llm_text([{"role": "user", "content": user}], instructions, max_tokens=40).strip()
    return out if out in skills else "attack"


def choose_player_skill(skills: Dict[str, Any], state_brief: str) -> str:
    """Optional: autopilot for player."""
    if not os.environ.get("OPENAI_API_KEY"):
        return "attack"

    instructions = "你是回合制RPG的玩家自动战斗助手。只输出一个技能id，不要解释。"
    user = f"战场摘要：{state_brief}\n技能：{list(skills.keys())}\n只输出一个技能id。"

    out = _llm_text([{"role": "user", "content": user}], instructions, max_tokens=40).strip()
    return out if out in skills else "attack"
