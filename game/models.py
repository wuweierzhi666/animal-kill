"""数据模型定义。

所有模型为纯 dataclass，引擎逻辑与传输层共用；to_dict() 输出可 JSON 序列化的战局状态。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# ---- 阶段 ----
PHASE_PICK = "pick"
PHASE_RPS = "rps"
PHASE_ACTION = "action"
PHASE_DEATH_RPS = "death_rps"   # 帝皇虾死亡触发猜拳复活判定
PHASE_GAME_OVER = "game_over"


@dataclass
class Character:
    """角色卡。skill_params 存放该技能的可调参数。"""

    id: str
    name: str
    max_hp: int
    base_attack: int
    skill_id: str
    skill_name: str
    skill_description: str
    skill_params: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "max_hp": self.max_hp,
            "base_attack": self.base_attack,
            "skill_id": self.skill_id,
            "skill_name": self.skill_name,
            "skill_description": self.skill_description,
            "skill_params": dict(self.skill_params),
        }


@dataclass
class SkillCard:
    """技能手牌（一次性）。params 存放该效果的可调参数。"""

    id: str
    name: str
    effect_id: str
    description: str
    params: dict = field(default_factory=dict)


@dataclass
class Player:
    """对局中的一名玩家。index: 0 先手 / 1 后手。

    开局挑选阶段 character 可能为 None（尚未选定角色）。
    """

    index: int
    character: Optional[Character] = None
    hp: int = 0
    max_hp: int = 0
    attack: int = 0
    base_attack: int = 0
    shield: int = 0
    charge: int = 0
    status: dict = field(default_factory=dict)
    hand_card: Optional[SkillCard] = None
    rps_choice: Optional[str] = None  # 当前猜拳回合已出的手势

    @classmethod
    def from_character(cls, index: int, char: Character, hand: Optional[SkillCard]) -> "Player":
        return cls(
            index=index,
            character=char,
            hp=char.max_hp,
            max_hp=char.max_hp,
            attack=char.base_attack,
            base_attack=char.base_attack,
            hand_card=hand,
        )

    def to_dict(self) -> dict:
        if self.character is None:
            return {
                "index": self.index,
                "name": "选择中…",
                "character_id": None,
                "hp": self.hp,
                "max_hp": self.max_hp,
                "attack": self.attack,
                "shield": self.shield,
                "charge": self.charge,
                "status": dict(self.status),
                "skill_name": "—",
                "skill_description": "",
                "skill_id": None,
                "skill_params": {},
                "hand_card": {
                    "name": self.hand_card.name,
                    "description": self.hand_card.description,
                } if self.hand_card else None,
            }
        return {
            "index": self.index,
            "name": self.character.name,
            "character_id": self.character.id,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "attack": self.attack,
            "shield": self.shield,
            "charge": self.charge,
            "status": dict(self.status),
            "skill_name": self.character.skill_name,
            "skill_description": self.character.skill_description,
            "skill_id": self.character.skill_id,
            "skill_params": dict(self.character.skill_params),
            "hand_card": {
                "name": self.hand_card.name,
                "description": self.hand_card.description,
            } if self.hand_card else None,
        }


@dataclass
class GameState:
    """完整战局状态，engine 每次变更后整体序列化下发。"""

    players: list = field(default_factory=list)
    phase: str = PHASE_RPS
    actor_index: Optional[int] = None   # 行动阶段有行动权的玩家
    winner_index: Optional[int] = None
    winner_name: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "players": [p.to_dict() for p in self.players],
            "phase": self.phase,
            "actor_index": self.actor_index,
            "winner_index": self.winner_index,
            "winner_name": self.winner_name,
        }
