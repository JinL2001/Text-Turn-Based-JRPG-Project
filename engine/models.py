from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import uuid


@dataclass
class StatusEffect:
    id: str
    name: str
    turns_left: int
    # simple modifiers
    damage_taken_mult: float = 1.0
    damage_dealt_mult: float = 1.0
    speed_mult: float = 1.0


@dataclass
class Combatant:
    name: str
    level: int
    hp: int
    max_hp: int
    att: int
    mag: int
    defense: int
    spe: int
    energy: int = 10
    max_energy: int = 10
    resistance: Dict[str, float] = field(default_factory=dict)
    cooldowns: Dict[str, int] = field(default_factory=dict)
    statuses: List[StatusEffect] = field(default_factory=list)
    guarding: bool = False

    def is_alive(self) -> bool:
        return self.hp > 0


@dataclass
class BattleState:
    in_battle: bool = False
    enemy_id: Optional[str] = None
    enemy: Optional[Combatant] = None
    turn: int = 1  # 1-based
    last_enemy_skill: Optional[str] = None


@dataclass
class GameState:
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    player_name: str = "无名者"
    node_id: str = "start_prison"
    log: List[Dict[str, Any]] = field(default_factory=list)  # [{speaker,text,type}]
    inventory: Dict[str, int] = field(default_factory=lambda: {"potion": 1})
    gold: int = 0
    xp: int = 0
    level: int = 1

    # base attributes (from your docs)
    str_: int = 5
    dex: int = 5
    int_: int = 5
    con: int = 5
    cha: int = 5

    # derived combat stats (simple baseline)
    player: Combatant = field(default_factory=lambda: Combatant(
        name="无名者", level=1,
        hp=40, max_hp=40,
        att=8, mag=6, defense=4, spe=6,
        energy=10, max_energy=10,
        resistance={"fire":0.0,"water":0.0,"earth":0.0,"wind":0.0,"thunder":0.0,"light":0.0,"dark":0.0},
    ))

    battle: BattleState = field(default_factory=BattleState)
    npc_memory: Dict[str, List[Dict[str, str]]] = field(default_factory=dict)  # npc_id -> [{"role","content"}]

    def push_log(self, speaker: str, text: str, type_: str="narration"):
        self.log.append({"speaker": speaker, "text": text, "type": type_})
