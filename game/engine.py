"""游戏引擎：纯逻辑、确定性、可测试。

与传输层（FastAPI/WebSocket）完全解耦；RNG 可注入以便测试控制随机结果。
每个公开方法返回 TurnResult：包含新增战斗日志、阶段变更事件、猜拳结果、胜负信息。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional

from . import constants as C
from . import skills
from .models import (
    Character,
    SkillCard,
    Player,
    GameState,
    PHASE_PICK,
    PHASE_RPS,
    PHASE_ACTION,
    PHASE_DEATH_RPS,
    PHASE_GAME_OVER,
)

CHOICE_NAMES = {"rock": "石头", "scissors": "剪刀", "paper": "布"}


@dataclass
class TurnResult:
    """一次引擎操作的结果。

    new_log   : 本次新增的战斗日志条目（已追加进 engine.log）
    phase     : 阶段变更事件，如 {"phase": "pick"} / {"phase": "rps"} /
                {"phase": "action", "actor_index": 0}；None 表示阶段不变。
    rps_result: 猜拳结果 {"choices", "winner_index", "tie"}
    game_over : 胜负 {"winner_index", "winner_name"}
    pick_pool : 挑选阶段下发的候选角色（每玩家 3 张），其余阶段为 None
    """

    new_log: list = field(default_factory=list)
    phase: Optional[dict] = None
    rps_result: Optional[dict] = None
    game_over: Optional[dict] = None
    pick_pool: Optional[list] = None


class GameEngine:
    def __init__(self, characters: list[Character], skill_cards: list[SkillCard],
                 rng: Optional[random.Random] = None):
        self.characters = list(characters)
        self.skill_cards = list(skill_cards)
        self.rng = rng or random.Random()
        self.players: list[Player] = []
        self.pick_pool: list[list[Character]] = []  # 每名玩家的候选角色（PICK_POOL_SIZE 张）
        self.phase = PHASE_RPS
        self.actor_index: Optional[int] = None
        self.pending_death: Optional[int] = None  # 死亡决斗中待判定的帝皇虾玩家
        self.winner_index: Optional[int] = None
        self.winner_name: Optional[str] = None
        self.log: list[str] = []

    # ---------------- 初始化（开局挑选角色） ----------------
    def start(self) -> TurnResult:
        start = len(self.log)
        if len(self.characters) < C.PICK_POOL_SIZE:
            raise ValueError(f"至少需要 {C.PICK_POOL_SIZE} 名角色才能开局。")
        self.pick_pool = [
            self.rng.sample(self.characters, C.PICK_POOL_SIZE) for _ in range(2)
        ]
        self.players = [
            Player(index=0, hand_card=self.rng.choice(self.skill_cards)),
            Player(index=1, hand_card=self.rng.choice(self.skill_cards)),
        ]
        self.phase = PHASE_PICK
        self.actor_index = None
        self.log.append("请从随机三名角色中选择一名出战。")
        pool = [[c.to_dict() for c in pool] for pool in self.pick_pool]
        return TurnResult(
            new_log=self.log[start:],
            phase={"phase": PHASE_PICK},
            pick_pool=pool,
        )

    def pick_character(self, player_index: int, choice: int) -> TurnResult:
        start = len(self.log)
        if self.phase != PHASE_PICK:
            return TurnResult(new_log=self.log[start:])
        if not isinstance(choice, int) or not (0 <= choice < C.PICK_POOL_SIZE):
            self.log.append("无效的角色选择。")
            return TurnResult(new_log=self.log[start:])
        player = self.players[player_index]
        if player.character is not None:
            self.log.append("你已选择角色，不能重复选择。")
            return TurnResult(new_log=self.log[start:])
        self._apply_pick(player_index, choice)
        return self._after_pick(start)

    def timeout_pick(self) -> TurnResult:
        """挑选超时：未选择者自动选择候选中的第一张。"""
        start = len(self.log)
        if self.phase != PHASE_PICK:
            return TurnResult(new_log=self.log[start:])
        for p in self.players:
            if p.character is None:
                auto = self.pick_pool[p.index][0]
                self.log.append(
                    f"玩家{('A' if p.index == 0 else 'B')} 选择超时，自动选择「{auto.name}」。"
                )
                self._apply_pick(p.index, 0)
        return self._after_pick(start)

    def _apply_pick(self, player_index: int, choice: int) -> None:
        player = self.players[player_index]
        chosen = self.pick_pool[player_index][choice]
        player.character = chosen
        player.hp = chosen.max_hp
        player.max_hp = chosen.max_hp
        player.attack = chosen.base_attack
        player.base_attack = chosen.base_attack
        player.shield = 0
        player.charge = 0
        player.status = {}
        player.rps_choice = None
        self.log.append(f"玩家{('A' if player_index == 0 else 'B')} 选择了「{chosen.name}」。")

    def _after_pick(self, start: int) -> TurnResult:
        if all(p.character is not None for p in self.players):
            self.phase = PHASE_RPS
            self.actor_index = None
            names = [p.character.name for p in self.players]
            self.log.append(f"对局开始！玩家A使用「{names[0]}」，玩家B使用「{names[1]}」。")
            return TurnResult(new_log=self.log[start:], phase={"phase": PHASE_RPS})
        return TurnResult(new_log=self.log[start:])

    # ---------------- 猜拳 ----------------
    def submit_rps(self, player_index: int, choice: str) -> TurnResult:
        start = len(self.log)
        if self.phase not in (PHASE_RPS, PHASE_DEATH_RPS):
            return TurnResult(new_log=self.log[start:])
        if choice not in C.RPS_CHOICES:
            self.log.append("无效的出拳手势。")
            return TurnResult(new_log=self.log[start:])
        player = self.players[player_index]
        if player.rps_choice is not None:
            self.log.append(f"{player.character.name} 已出拳，不能重复出拳。")
            return TurnResult(new_log=self.log[start:])
        player.rps_choice = choice
        if all(p.rps_choice is not None for p in self.players):
            if self.phase == PHASE_DEATH_RPS:
                return self._resolve_death_duel(start)
            return self._resolve_rps(start)
        return TurnResult(new_log=self.log[start:])

    def timeout_rps(self) -> TurnResult:
        """猜拳超时：未出拳者本回合判负，对方获得行动权；双方均未出拳则平局重开。

        帝皇虾死亡决斗除外：仍按原逻辑超时自动随机出拳，避免破坏复活判定。
        """
        start = len(self.log)
        if self.phase not in (PHASE_RPS, PHASE_DEATH_RPS):
            return TurnResult(new_log=self.log[start:])

        if self.phase == PHASE_DEATH_RPS:
            for p in self.players:
                if p.rps_choice is None:
                    p.rps_choice = self.rng.choice(C.RPS_CHOICES)
                    self.log.append(f"{p.character.name} 超时未出拳，系统自动随机出拳。")
            return self._resolve_death_duel(start)

        missing = [i for i, p in enumerate(self.players) if p.rps_choice is None]
        if not missing:
            return self._resolve_rps(start)  # 双方都已出拳（异常兜底）

        if len(missing) == 2:
            # 双方均未出拳：视同平局，回合作废重开
            self.players[0].rps_choice = None
            self.players[1].rps_choice = None
            self.log.append("双方均超时未出拳，本回合平局重开。")
            rps_result = {"choices": [None, None], "winner_index": None, "tie": True}
            return TurnResult(
                new_log=self.log[start:],
                rps_result=rps_result,
                phase={"phase": PHASE_RPS},
            )

        # 一方未出拳：判负，出拳者获胜获得行动权
        loser_idx = missing[0]
        winner_idx = 1 - loser_idx
        loser = self.players[loser_idx]
        self.log.append(f"{loser.character.name} 超时未出拳，本回合判负。")
        choices = [p.rps_choice for p in self.players]
        rps_result = {"choices": choices, "winner_index": winner_idx, "tie": False}
        result = self._enter_action_phase(winner_idx, start)
        result.rps_result = rps_result
        return result

    def _resolve_rps(self, start: int) -> TurnResult:
        p0, p1 = self.players
        winner, tie = C.rps_winner(p0.rps_choice, p1.rps_choice)
        self.log.append(
            f"{p0.character.name} 出{CHOICE_NAMES[p0.rps_choice]}，"
            f"{p1.character.name} 出{CHOICE_NAMES[p1.rps_choice]}。"
        )
        rps_result = {
            "choices": [p0.rps_choice, p1.rps_choice],
            "winner_index": winner,
            "tie": tie,
        }
        p0.rps_choice = None
        p1.rps_choice = None

        if tie:
            return self._on_rps_tie(start, rps_result)

        result = self._enter_action_phase(winner, start)
        result.rps_result = rps_result
        return result

    def _on_rps_tie(self, start: int, rps_result: dict) -> TurnResult:
        """平局处理：伟哥被动叠帽；大椒火爆辣椒对敌方造成 2 点伤害。

        辣椒伤害走正常伤害管线（护盾/帽子可抵挡）。该伤害可能致死，
        故若有辣椒伤害则转入死亡结算（帝皇虾亡语决斗 / 反咬 / 胜负判定）；
        无人死亡则直接重开猜拳。
        """
        self.log.append("平局！本回合作废，重新出拳。")
        chili_dealt = False
        for p in self.players:
            if p.character.skill_id == C.SKILL_WEAR_HAT:
                p.status[C.ST_HATS] = p.status.get(C.ST_HATS, 0) + 1
                self.log.append(
                    f"{p.character.name} 平局叠加一层帽子（{p.status[C.ST_HATS]} 层）。"
                )
            if p.character.skill_id == C.SKILL_FIREY_CHILI:
                opp = self.players[self._other(p.index)]
                self._apply_damage(
                    opp, C.FIREY_CHILI_DAMAGE, f"{p.character.name}的火爆辣椒", is_attack=True
                )
                chili_dealt = True
        if chili_dealt:
            result = self._continue_settlement(start)
            result.rps_result = rps_result
            return result
        return TurnResult(
            new_log=self.log[start:],
            rps_result=rps_result,
            phase={"phase": PHASE_RPS},
        )

    def _enter_action_phase(self, winner_index: int, start: int) -> TurnResult:
        """授予猜拳胜者行动权并进入行动阶段；找史君拖堂随之蓄力 +1。"""
        actor = self.players[winner_index]
        self.actor_index = winner_index
        self.phase = PHASE_ACTION
        self.log.append(f"{actor.character.name} 猜拳获胜，获得本回合行动权！")
        # 找史君拖堂：猜拳获胜自动蓄力 +1
        if actor.character.skill_id == C.SKILL_DRAG_CLASS:
            actor.charge += 1
            self.log.append(f"{actor.character.name} 猜拳获胜，拖堂蓄力 +1（当前 {actor.charge}）。")
        return TurnResult(
            new_log=self.log[start:],
            phase={"phase": PHASE_ACTION, "actor_index": winner_index},
        )

    # ---------------- 行动阶段 ----------------
    def submit_action(self, player_index: int, action: str) -> TurnResult:
        start = len(self.log)
        if self.phase != PHASE_ACTION or self.actor_index != player_index:
            self.log.append("当前不是你的行动回合。")
            return TurnResult(new_log=self.log[start:])
        if action not in ("attack", "skill", "card", "charge"):
            self.log.append("无效的行动。")
            return TurnResult(new_log=self.log[start:])

        actor = self.players[player_index]
        target = self.players[self._other(player_index)]

        if action == "charge":
            if actor.character.skill_id != C.SKILL_BEAR_PAW:
                self.log.append("只有臭狗熊可以蓄力。")
                return TurnResult(new_log=self.log[start:])
            actor.charge += 1
            self.log.append(f"{actor.character.name} 选择蓄力跳过，蓄力 +1（当前 {actor.charge}）。")
            return self._continue_settlement(start)

        if action == "attack":
            required = actor.character.skill_params.get("charge_required", 3)
            if actor.character.skill_id == C.SKILL_BEAR_PAW and actor.charge < required:
                # 臭狗熊：蓄力满 3 层前无法攻击（普攻与熊掌均不可用），不消耗行动权
                self.log.append(
                    f"蓄力不足（{actor.charge}/{required}），{actor.character.name} 无法攻击，请选择其他行动。"
                )
                return TurnResult(new_log=self.log[start:])
            threshold = actor.character.skill_params.get("execute_threshold", C.EXECUTE_HP_THRESHOLD)
            if actor.character.skill_id == C.SKILL_HYPNOSIS and 0 < target.hp < threshold:
                # 陈道生被动斩杀：敌方当前血量低于阈值，普攻直接斩杀（绕过护盾/帽子）
                target.hp = C.MIN_HP
                self.log.append(
                    f"{target.character.name} 血量低于 {threshold}，被{actor.character.name}直接斩杀！"
                )
            elif actor.character.skill_id == C.SKILL_GOLD_SWORD:
                # 大宝剑·金剑不倒：攻击无视护盾与帽子，直击生命
                self._apply_gold_sword_damage(target, actor.attack, f"{actor.character.name}的普通攻击")
            else:
                self._apply_damage(target, actor.attack, f"{actor.character.name}的普通攻击", is_attack=True)
            if actor.character.skill_id == C.SKILL_BEAR_PAW:
                actor.charge = 0  # 臭狗熊攻击后蓄力清零
                self.log.append(f"{actor.character.name} 攻击后蓄力清零。")
        elif action == "skill":
            sid = actor.character.skill_id
            if sid in C.PASSIVE_SKILLS:
                # 被动技能不可主动释放，不消耗行动权
                self.log.append(f"{actor.character.name} 的「{actor.character.skill_name}」是被动技能，无法主动释放，请选择其他行动。")
                return TurnResult(new_log=self.log[start:])
            required = actor.character.skill_params.get("charge_required", 3)
            if sid == C.SKILL_BEAR_PAW and actor.charge < required:
                # 蓄力不足不可释放，不消耗行动权
                self.log.append(f"蓄力不足（{actor.charge}/{required}），熊掌无法释放，请选择其他行动。")
                return TurnResult(new_log=self.log[start:])
            if sid == C.SKILL_DRAG_CLASS:
                # 拖堂：需蓄力满 3 次，且整局只能使用一次
                if actor.charge < required:
                    self.log.append(f"蓄力不足（{actor.charge}/{required}），拖堂无法释放，请选择其他行动。")
                    return TurnResult(new_log=self.log[start:])
                if actor.status.get(C.ST_DRAG_CLASS_USED, 0):
                    self.log.append("拖堂整局只能使用一次，已无法再次释放，请选择其他行动。")
                    return TurnResult(new_log=self.log[start:])
            self.log.extend(skills.CHARACTER_SKILLS[sid](self, actor, target))
        else:  # card
            if actor.hand_card is None:
                self.log.append("你没有可用的技能手牌。")
                return TurnResult(new_log=self.log[start:])
            card = actor.hand_card
            self.log.extend(skills.CARD_EFFECTS[card.effect_id](self, actor, target))
            actor.hand_card = None
            self.log.append(f"「{card.name}」已使用并销毁。")

        return self._continue_settlement(start)

    def timeout_action(self) -> TurnResult:
        """行动阶段超时：自动跳过，行动权作废。"""
        start = len(self.log)
        if self.phase != PHASE_ACTION:
            return TurnResult(new_log=self.log[start:])
        actor = self.players[self.actor_index]
        self.log.append(f"{actor.character.name} 超时未行动，本回合行动作废。")
        return self._continue_settlement(start)

    # ---------------- 死亡结算（优先级最高） ----------------
    def _continue_settlement(self, start: int) -> TurnResult:
        """行动结算后的死亡判定主流程。

        ① 若存在待判定的帝皇虾死亡 → 进入死亡猜拳阶段（等待双方出拳）；
        ② 否则结算反咬、判定胜负或进入下一回合。
        """
        for p in self.players:
            if (p.hp <= 0
                    and p.character.skill_id == C.SKILL_LAST_WORD
                    and not p.status.get(C.ST_DEATH_DUEL_DECIDED, 0)):
                self.pending_death = p.index
                self.phase = PHASE_DEATH_RPS
                self.actor_index = None
                self.log.append(
                    f"{p.character.name} 死亡！自动触发猜拳：平局或获胜将触发复活！"
                )
                return TurnResult(
                    new_log=self.log[start:],
                    phase={"phase": PHASE_DEATH_RPS},
                )
        return self._resolve_final(start)

    def _resolve_death_duel(self, start: int) -> TurnResult:
        """死亡决斗：双方出拳，帝皇虾玩家猜拳获胜即复活，否则阵亡。"""
        p0, p1 = self.players
        shrimp_idx = self.pending_death
        winner, tie = C.rps_winner(p0.rps_choice, p1.rps_choice)
        self.log.append(
            f"{p0.character.name} 出{CHOICE_NAMES[p0.rps_choice]}，"
            f"{p1.character.name} 出{CHOICE_NAMES[p1.rps_choice]}。"
        )
        rps_result = {
            "choices": [p0.rps_choice, p1.rps_choice],
            "winner_index": winner,
            "tie": tie,
        }
        p0.rps_choice = None
        p1.rps_choice = None

        shrimp = self.players[shrimp_idx]
        shrimp.status[C.ST_DEATH_DUEL_DECIDED] = 1
        self.pending_death = None

        # 平局或获胜均可复活，仅猜拳落败才阵亡
        if winner == shrimp_idx or tie:
            self._apply_revive(shrimp)
            self.log.append(
                f"{shrimp.character.name} 亡语触发成功复活！攻击力+5、最大生命-5，"
                f"当前生命 {shrimp.hp}/{shrimp.max_hp}。"
            )
        else:
            self.log.append(f"{shrimp.character.name} 亡语复活失败，阵亡。")

        result = self._continue_settlement(start)
        result.rps_result = rps_result
        return result

    def _apply_revive(self, p: Player) -> None:
        """执行复活属性调整：攻击 +5、最大生命 -5（下限 5）、当前生命 = 新最大生命（满血）。"""
        p.max_hp = max(C.MIN_MAX_HP, p.max_hp - 5)
        p.attack += 5
        p.hp = p.max_hp
        p.status[C.ST_REVIVED] = 1
        # 本次死亡已判定；复活后再死亡需重新触发死亡猜拳
        p.status[C.ST_DEATH_DUEL_DECIDED] = 0

    def _resolve_final(self, start: int) -> TurnResult:
        """无死亡猜拳悬挂时：结算反咬，判定胜负，或进入下一回合。"""
        counter_bite_kill = self._resolve_deaths()
        dead = [p.index for p in self.players if p.hp <= 0]

        if counter_bite_kill is not None:
            return self._finish(counter_bite_kill, start)
        if len(dead) == 1:
            return self._finish(self._other(dead[0]), start)
        if len(dead) == 2:
            return self._finish(None, start)  # 罕见双亡兜底，判平局

        self.phase = PHASE_RPS
        self.actor_index = None
        self.log.append("—— 进入下一回合 ——")
        return TurnResult(new_log=self.log[start:], phase={"phase": PHASE_RPS})

    # ---------------- 投降 ----------------
    def surrender(self, player_index: int) -> TurnResult:
        """一名玩家投降：对局立即结束，对方获胜。可在任何阶段（含选角）投降。"""
        start = len(self.log)
        if self.phase == PHASE_GAME_OVER:
            return TurnResult(new_log=self.log[start:])
        self.log.append(f"{self._display_name(player_index)} 选择了投降，本局认负。")
        return self._finish(self._other(player_index), start)

    def _display_name(self, index: int) -> str:
        """玩家显示名：已选角返回角色名，未选角（选角阶段）回退到玩家代号。"""
        p = self.players[index]
        if p.character is not None:
            return p.character.name
        return f"玩家{'A' if index == 0 else 'B'}"

    def _finish(self, winner_index: Optional[int], start: int) -> TurnResult:
        self.phase = PHASE_GAME_OVER
        self.actor_index = None
        if winner_index is None:
            self.winner_index = None
            self.winner_name = "平局"
            self.log.append("双方同时阵亡，本局平局。")
        else:
            self.winner_index = winner_index
            self.winner_name = self._display_name(winner_index)
            self.log.append(f"对战结束！{self.winner_name} 获得胜利！")
        return TurnResult(
            new_log=self.log[start:],
            game_over={"winner_index": self.winner_index, "winner_name": self.winner_name},
        )

    # ---------------- 死亡结算（优先级最高） ----------------
    def _resolve_deaths(self) -> Optional[int]:
        """处理已确认阵亡者（非帝皇虾 / 已通过死亡决斗判定的帝皇虾）的反咬。

        返回「反咬直接击杀敌方」时持有者的 index，供直接判胜；否则 None。
        反咬造成的伤害可能再击杀对方，故循环处理至无新阵亡。
        """
        counter_bite_holders: list[int] = []
        processed: set[int] = set()

        while True:
            pending = [p for p in self.players if p.hp <= 0 and p.index not in processed]
            if not pending:
                break
            p = pending[0]
            processed.add(p.index)
            if self._try_counter_bite(p):
                counter_bite_holders.append(p.index)

        # 反咬「直接击杀」判定：持有者阵亡，且对手段死亡效果结算后仍阵亡（未复活）
        for holder in counter_bite_holders:
            opp = self.players[self._other(holder)]
            if opp.hp <= 0:
                return holder
        return None

    def _try_counter_bite(self, p: Player) -> bool:
        """反咬：持有者阵亡时触发一次，对敌方造成等于当前攻击力的伤害。"""
        card = p.hand_card
        if card is None or card.effect_id != C.CARD_COUNTER_BITE:
            return False
        if p.status.get(C.ST_COUNTER_BITE_USED, 0):
            return False
        p.status[C.ST_COUNTER_BITE_USED] = 1
        opp = self.players[self._other(p.index)]
        self.log.extend(skills.CARD_EFFECTS[C.CARD_COUNTER_BITE](self, p, opp))
        p.hand_card = None  # 触发后销毁
        return True

    # ---------------- 伤害 / 数值原语 ----------------
    def _apply_damage(self, target: Player, amount: int, source: str, is_attack: bool = True):
        """伤害结算：帽子（每层5点，攻击后清空）→ 护盾 → 生命值。"""
        amount = max(0, amount)
        self.log.append(f"{source} 对 {target.character.name} 造成 {amount} 点伤害。")
        if is_attack and target.status.get(C.ST_HATS, 0):
            hats = target.status[C.ST_HATS]
            blocked = min(amount, hats * 5)
            target.status[C.ST_HATS] = 0
            amount -= blocked
            if blocked:
                self.log.append(f"帽子抵挡 {blocked} 点伤害，帽子层数清空。")
        if target.shield:
            blocked = min(target.shield, amount)
            target.shield -= blocked
            amount -= blocked
            self.log.append(f"护盾抵挡 {blocked} 点伤害（剩余护盾 {target.shield}）。")
        if amount:
            target.hp = max(C.MIN_HP, target.hp - amount)
            self.log.append(f"{target.character.name} 剩余生命 {target.hp}/{target.max_hp}。")

    def _direct_hp_damage(self, target: Player, amount: int, source: str):
        """直接扣减当前生命值（绕过护盾，不触发帽子），用于翔王扩散。"""
        amount = max(0, amount)
        target.hp = max(C.MIN_HP, target.hp - amount)
        self.log.append(
            f"{source} 使 {target.character.name} 直接损失 {amount} 点生命（绕过护盾），"
            f"剩余 {target.hp}/{target.max_hp}。"
        )

    def _apply_gold_sword_damage(self, target: Player, amount: int, source: str):
        """大宝剑·金剑不倒：攻击无视护盾与帽子，直接扣减生命值。

        与 _direct_hp_damage 不同，此处按攻击的日志格式输出（供前端命中特效识别），
        且明确标注「无视护盾与帽子」。
        """
        amount = max(0, amount)
        target.hp = max(C.MIN_HP, target.hp - amount)
        self.log.append(
            f"{source} 对 {target.character.name} 造成 {amount} 点伤害（无视护盾与帽子），"
            f"剩余 {target.hp}/{target.max_hp}。"
        )

    # ---------------- 状态输出 ----------------
    @staticmethod
    def _other(index: int) -> int:
        return 1 - index

    def get_state(self) -> GameState:
        return GameState(
            players=self.players,
            phase=self.phase,
            actor_index=self.actor_index,
            winner_index=self.winner_index,
            winner_name=self.winner_name,
        )
