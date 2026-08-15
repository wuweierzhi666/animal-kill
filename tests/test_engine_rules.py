"""引擎数值规则与技能单测。"""

from game import constants as C
from game import skills
from game import storage
from game.engine import GameEngine
from game.models import Player

from .helpers import FakeRng, card, char, engine_with


# ---------------- 数值约束 ----------------

def test_attack_floor_is_one():
    eng = engine_with(char("king_xiang"), char("old_dog"))
    xiang, dog = eng.players
    for _ in range(8):
        skills.spread(eng, xiang, dog)
    assert dog.attack == 1           # 攻击力最低为 1，不得低于 1
    assert dog.status.get(C.ST_DIRTY) == 8


def test_shield_absorbs_before_hp():
    eng = engine_with(char("big_pig"), char("old_dog"))
    pig, dog = eng.players
    pig.shield = 10
    dog.attack = 13
    eng.phase = "action"
    eng.actor_index = 1
    eng.submit_action(1, "attack")
    assert pig.shield == 0
    assert pig.hp == 50 - 3


# ---------------- 角色技能 ----------------

def test_greedy_shield_is_half_current_hp():
    eng = engine_with(char("big_pig"), char("old_dog"))
    pig, dog = eng.players
    pig.hp = 30
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")
    assert pig.shield == 15  # 30 // 2


def test_bloodthirst_stacks_floor():
    eng = engine_with(char("old_dog"), char("old_dog"))
    dog = eng.players[0]
    assert dog.attack == 6
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")
    assert dog.attack == 9
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")
    assert dog.attack == 13


def test_hat_added_on_tie_and_cleared_on_attack():
    eng = engine_with(char("weige"), char("old_dog"))
    wei, dog = eng.players
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "rock")  # 平局
    assert r.rps_result["tie"] is True
    assert wei.status.get(C.ST_HATS) == 1

    wei.status[C.ST_HATS] = 2   # 2 层帽共挡 10 点
    dog.attack = 8
    eng.phase = "action"
    eng.actor_index = 1
    eng.submit_action(1, "attack")
    assert wei.status.get(C.ST_HATS) == 0   # 受到攻击后帽子清空
    assert wei.hp == 45                      # 帽子抵挡全部 8 点伤害


def test_hat_partial_block():
    eng = engine_with(char("weige"), char("old_dog"))
    wei, dog = eng.players
    wei.status[C.ST_HATS] = 1   # 仅挡 5 点
    dog.attack = 13
    eng.phase = "action"
    eng.actor_index = 1
    eng.submit_action(1, "attack")
    assert wei.status.get(C.ST_HATS) == 0
    assert wei.hp == 45 - 8     # 13 - 5


def test_spread_reduces_attack_and_hp_bypassing_shield():
    eng = engine_with(char("king_xiang"), char("old_dog"))
    xiang, dog = eng.players
    dog.shield = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")
    assert dog.attack == 5                 # 6 - 1
    assert dog.hp == 37                    # 40 - 3，绕过护盾
    assert dog.shield == 20                # 护盾不受影响
    assert dog.status.get(C.ST_DIRTY) == 1


def test_spread_attack_floor_at_one():
    eng = engine_with(char("king_xiang"), char("old_dog"))
    xiang, dog = eng.players
    for _ in range(10):
        skills.spread(eng, xiang, dog)
    assert dog.attack == 1
    assert dog.status.get(C.ST_DIRTY) == 10


def test_bear_paw_requires_three_charges():
    eng = engine_with(char("stinky_bear"), char("old_dog"))
    bear, dog = eng.players
    eng.phase = "action"
    eng.actor_index = 0

    # 蓄力不足：普通攻击与熊掌均不可用，且不消耗行动权
    bear.charge = 2
    r = eng.submit_action(0, "attack")
    assert any("蓄力不足" in x for x in r.new_log)
    assert eng.phase == "action"
    assert dog.hp == 40

    r = eng.submit_action(0, "skill")
    assert any("蓄力不足" in x for x in r.new_log)
    assert eng.phase == "action"          # 不消耗行动权
    assert dog.hp == 40

    # 蓄力满 3 层：可释放熊掌，造成当前攻击力伤害，蓄力清零
    bear.charge = 3
    bear.attack = 30
    eng.submit_action(0, "skill")
    assert dog.hp == 10
    assert bear.charge == 0               # 释放后蓄力清零


def test_bear_paw_normal_attack_unlocked_and_clears_charge():
    eng = engine_with(char("stinky_bear"), char("old_dog"))
    bear, dog = eng.players
    eng.phase = "action"
    eng.actor_index = 0

    # 满 3 层后普攻可用；攻击后蓄力清零（需重新蓄力）
    bear.charge = 3
    bear.attack = 30
    eng.submit_action(0, "attack")
    assert dog.hp == 10
    assert bear.charge == 0               # 攻击后蓄力清零

    # 蓄力清零后再次攻击被拒（需先回到行动阶段）
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "attack")
    assert any("蓄力不足" in x for x in r.new_log)
    assert dog.hp == 10


def test_bear_paw_charge_via_charge_action():
    eng = engine_with(char("stinky_bear"), char("old_dog"))
    bear, dog = eng.players
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "scissors")     # 老熊胜
    assert r.phase["phase"] == "action"
    assert bear.charge == 0               # 获胜不再自动蓄力
    r = eng.submit_action(0, "charge")    # 行动阶段主动「蓄力跳过」
    assert bear.charge == 1
    assert r.phase["phase"] == "rps"      # 蓄力即跳过本回合


def test_charge_action_only_for_bear():
    eng = engine_with(char("old_dog"), char("old_dog"))
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "charge")
    assert any("只有臭狗熊" in x for x in r.new_log)
    assert eng.phase == "action"


def test_last_word_is_passive_and_rejected():
    eng = engine_with(char("old_dog"), char("emperor_shrimp"))
    eng.phase = "action"
    eng.actor_index = 1
    r = eng.submit_action(1, "skill")
    assert any("被动技能" in x for x in r.new_log)
    assert eng.phase == "action"          # 不消耗行动权


def test_weige_skill_is_passive_and_rejected():
    eng = engine_with(char("weige"), char("old_dog"))
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "skill")
    assert any("被动技能" in x for x in r.new_log)
    assert eng.phase == "action"          # 不消耗行动权


def test_emperor_shrimp_revive_wins_death_duel():
    eng = engine_with(char("old_dog"), char("emperor_shrimp"))
    shrimp = eng.players[1]
    eng.players[0].attack = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    assert eng.phase == "death_rps"       # 死亡自动触发猜拳
    eng.submit_rps(0, "paper")
    r = eng.submit_rps(1, "scissors")     # 帝皇虾(玩家B)剪刀胜 → 复活
    assert shrimp.hp == 15                # 满血复活 = 新最大生命
    assert shrimp.max_hp == 15
    assert shrimp.attack == 10
    assert r.phase["phase"] == "rps"


def test_emperor_shrimp_revive_on_death_duel_tie():
    eng = engine_with(char("old_dog"), char("emperor_shrimp"))
    shrimp = eng.players[1]
    eng.players[0].attack = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    assert eng.phase == "death_rps"
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "rock")         # 平局：也可复活
    assert shrimp.hp == 15                # 满血
    assert shrimp.max_hp == 15
    assert shrimp.attack == 10
    assert r.phase["phase"] == "rps"


def test_emperor_shrimp_loses_death_duel_then_dies():
    eng = engine_with(char("old_dog"), char("emperor_shrimp"))
    shrimp = eng.players[1]
    eng.players[0].attack = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    assert eng.phase == "death_rps"
    eng.submit_rps(0, "rock")
    eng.submit_rps(1, "scissors")         # 帝皇虾输 → 阵亡
    assert shrimp.hp == 0


def test_emperor_shrimp_revive_max_hp_floor_five():
    eng = engine_with(char("old_dog"), char("emperor_shrimp"))
    shrimp = eng.players[1]
    for _ in range(4):
        eng._apply_revive(shrimp)
    assert shrimp.max_hp == C.MIN_MAX_HP


# ---------------- 技能手牌 ----------------

def test_peach_heals_half_max_hp_capped():
    eng = engine_with(char("old_dog"), char("old_dog"), p0_card=card("peach"))
    dog = eng.players[0]
    dog.hp = 10
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "card")
    assert dog.hp == 30          # 10 + 20，未超上限
    assert dog.hand_card is None  # 使用后销毁

    dog.hp = 39
    dog.hand_card = card("peach")
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "card")
    assert dog.hp == 40          # 治疗不可超出上限


def test_draw_sword_clears_enemy_shield():
    eng = engine_with(char("old_dog"), char("big_pig"), p0_card=card("draw_sword"))
    dog, pig = eng.players
    pig.shield = 25
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "card")
    assert pig.shield == 0


def test_purify_clears_dirty_and_restores_attack():
    eng = engine_with(char("old_dog"), char("king_xiang"), p0_card=card("purify"))
    dog, xiang = eng.players
    skills.spread(eng, xiang, dog)
    skills.spread(eng, xiang, dog)
    assert dog.attack == 4       # 6 - 2
    assert dog.status.get(C.ST_DIRTY) == 2
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "card")
    assert dog.status.get(C.ST_DIRTY) == 0
    assert dog.attack == 6       # 攻击力回补


def test_purify_restores_exactly_when_floored():
    eng = engine_with(char("old_dog"), char("king_xiang"), p0_card=card("purify"))
    dog, xiang = eng.players
    # 老狗攻击 6，扩散 6 次：5 次降至下限 1，第 6 次不再扣减但仍叠脏东西
    for _ in range(6):
        skills.spread(eng, xiang, dog)
    assert dog.attack == 1
    assert dog.status.get(C.ST_DIRTY) == 6
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "card")
    assert dog.attack == 6       # 精确恢复，不超额
    assert dog.status.get(C.ST_DIRTY) == 0


def test_purify_clears_sleep_and_restores_attack():
    eng = engine_with(char("old_dog"), char("chen_daosheng"), p0_card=card("purify"))
    dog, chen = eng.players
    skills.hypnosis(eng, chen, dog)    # 6 -> 3（扣 3）
    skills.hypnosis(eng, chen, dog)    # 3 -> 1（扣 2，累计 5）
    assert dog.attack == 1
    assert dog.status.get(C.ST_SLEEP) == 2
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "card")
    assert dog.status.get(C.ST_SLEEP) == 0
    assert dog.attack == 6             # 精确回补嗜睡扣除的攻击力


def test_purify_clears_mania_and_removes_attack_bonus():
    eng = engine_with(char("old_dog"), char("zhao_shijun"), p0_card=card("purify"))
    dog, zhao = eng.players
    dog.attack = 6
    skills.drag_class(eng, zhao, dog)  # 狂躁：攻击 +5
    assert dog.attack == 11
    assert dog.status.get(C.ST_MANIA) == 1
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "card")
    assert dog.status.get(C.ST_MANIA) == 0
    assert dog.attack == 6             # 撤销狂躁的攻击 +5


def test_counter_bite_hits_attacker_on_death():
    eng = engine_with(char("old_dog"), char("emperor_shrimp"), p1_card=card("counter_bite"))
    dog, shrimp = eng.players
    dog.attack = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    assert eng.phase == "death_rps"
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "scissors")   # 帝皇虾输 → 阵亡 → 触发反咬
    assert shrimp.hp == 0
    assert dog.hp == 40 - 5      # 反咬：帝皇虾当前攻击力 5
    assert r.game_over["winner_index"] == 0


def test_counter_bite_lethal_wins_for_holder():
    eng = engine_with(char("old_dog"), char("emperor_shrimp"), p1_card=card("counter_bite"))
    dog, shrimp = eng.players
    dog.attack = 20
    dog.hp = 3                   # 反咬 5 伤可击杀老狗
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "scissors")   # 帝皇虾输 → 阵亡 → 反咬击杀老狗
    assert shrimp.hp == 0
    assert dog.hp == 0
    assert r.game_over["winner_index"] == 1   # 反咬直接击杀 → 持有者直接判胜


# ---------------- 数值约束：护盾上限 ----------------

def test_greedy_shield_capped_at_20():
    eng = engine_with(char("big_pig"), char("old_dog"))
    pig, dog = eng.players
    pig.hp = 50                     # 贪吃应获得 25，但上限 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")
    assert pig.shield == C.MAX_SHIELD

    pig.shield = 18
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")   # 18 + 25 → 封顶 20
    assert pig.shield == C.MAX_SHIELD


# ---------------- 开局角色挑选 ----------------

def _eng_in_pick_phase():
    chars = storage.load_characters()
    cards = storage.load_skill_cards()
    rng = FakeRng(sample_pools=[["old_dog", "big_pig", "weige"], ["king_xiang", "stinky_bear", "emperor_shrimp"]])
    eng = GameEngine(chars, cards, rng=rng)
    eng.start()
    return eng


def test_start_deals_three_candidates_and_enters_pick():
    eng = _eng_in_pick_phase()
    assert eng.phase == "pick"
    assert len(eng.pick_pool) == 2
    assert [len(p) for p in eng.pick_pool] == [3, 3]
    # 玩家尚未分配角色
    assert all(p.character is None for p in eng.players)


def test_pick_character_initializes_stats():
    eng = _eng_in_pick_phase()
    eng.pick_character(0, 0)   # 老狗
    p0 = eng.players[0]
    assert p0.character.id == "old_dog"
    assert p0.hp == p0.max_hp == 40
    assert p0.attack == p0.base_attack == 6
    assert p0.shield == 0 and p0.charge == 0 and p0.status == {}
    assert eng.phase == "pick"   # 对方未选，仍在挑选阶段


def test_pick_rejects_repeat_and_invalid():
    eng = _eng_in_pick_phase()
    r = eng.pick_character(0, 5)
    assert any("无效" in x for x in r.new_log)
    eng.pick_character(0, 0)
    r = eng.pick_character(0, 1)
    assert any("重复" in x for x in r.new_log)
    assert eng.players[0].character.id == "old_dog"


def test_both_pick_enters_rps():
    eng = _eng_in_pick_phase()
    eng.pick_character(0, 0)   # 老狗
    r = eng.pick_character(1, 2)  # 帝皇虾
    assert eng.phase == "rps"
    assert r.phase["phase"] == "rps"
    assert eng.players[1].character.id == "emperor_shrimp"


def test_pick_timeout_auto_picks_first():
    eng = _eng_in_pick_phase()
    eng.pick_character(0, 1)   # 大猪
    r = eng.timeout_pick()
    assert eng.phase == "rps"
    assert eng.players[0].character.id == "big_pig"
    assert eng.players[1].character.id == "king_xiang"   # 自动选候选第一张


# ---------------- 回合流程 ----------------

def test_timeout_rps_judges_loss_for_non_chooser():
    eng = engine_with(char("old_dog"), char("big_pig"))
    eng.submit_rps(0, "rock")          # 玩家A 出拳，玩家B 超时未出拳
    r = eng.timeout_rps()
    assert eng.phase == "action"
    assert eng.actor_index == 0        # 出拳者获胜，获得行动权
    assert r.rps_result["choices"] == ["rock", None]
    assert r.rps_result["tie"] is False
    assert any("判负" in x for x in r.new_log)


def test_timeout_rps_both_missing_ties():
    eng = engine_with(char("old_dog"), char("big_pig"))
    r = eng.timeout_rps()              # 双方均未出拳 → 平局重开
    assert eng.phase == "rps"
    assert r.rps_result["tie"] is True


def test_timeout_death_duel_auto_throws():
    # 帝皇虾死亡决斗超时仍自动随机出拳（不判负，避免破坏复活判定）
    eng = engine_with(char("old_dog"), char("emperor_shrimp"))
    eng.players[0].attack = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")     # 虾死亡 → 进入死亡决斗
    assert eng.phase == "death_rps"
    eng.submit_rps(0, "rock")
    r = eng.timeout_rps()              # 虾超时 → 自动随机出拳
    assert any("自动随机出拳" in x for x in r.new_log)


def test_action_timeout_skips_to_next_round():
    eng = engine_with(char("old_dog"), char("old_dog"))
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "scissors")  # 老狗胜
    assert r.phase["phase"] == "action"
    r = eng.timeout_action()
    assert r.phase["phase"] == "rps"


def test_win_by_knockout():
    eng = engine_with(char("old_dog"), char("old_dog"))
    dog = eng.players[0]
    dog.attack = 40
    eng.submit_rps(0, "rock")
    eng.submit_rps(1, "scissors")
    r = eng.submit_action(0, "attack")
    assert eng.phase == "game_over"
    assert r.game_over["winner_index"] == 0


# ---------------- 投降 ----------------

def test_surrender_ends_game_opponent_wins():
    eng = engine_with(char("old_dog"), char("big_pig"))
    result = eng.surrender(0)
    assert eng.phase == "game_over"
    assert eng.winner_index == 1
    assert eng.winner_name == "大猪"
    assert result.game_over == {"winner_index": 1, "winner_name": "大猪"}
    assert any("投降" in line for line in eng.log)


def test_surrender_during_pick_allowed():
    eng = GameEngine([], [])
    eng.players = [Player(index=0), Player(index=1)]
    eng.phase = "pick"
    result = eng.surrender(1)
    assert eng.phase == "game_over"
    assert eng.winner_index == 0
    assert eng.winner_name == "玩家A"   # 选角阶段角色未定，回退到玩家代号
    assert result.game_over["winner_index"] == 0


def test_surrender_after_game_over_is_ignored():
    eng = engine_with(char("old_dog"), char("big_pig"))
    eng.phase = "game_over"
    eng.winner_index = 0
    eng.winner_name = "老狗"
    result = eng.surrender(1)
    assert eng.winner_index == 0        # 结算后投降不改变结果
    assert result.game_over is None


# ---------------- 陈道生：催眠 / 斩杀 ----------------

def test_hypnosis_halves_attack_stacks_floor_one():
    eng = engine_with(char("chen_daosheng"), char("old_dog"))
    chen, dog = eng.players
    assert dog.attack == 6
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")      # 6//2=3
    assert dog.attack == 3
    assert dog.status.get(C.ST_SLEEP) == 1
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")      # 3//2=1
    assert dog.attack == 1
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")      # 最低不低于 1
    assert dog.attack == 1
    assert dog.status.get(C.ST_SLEEP) == 3


def test_execute_kills_enemy_below_threshold():
    eng = engine_with(char("chen_daosheng"), char("big_pig"))
    chen, pig = eng.players
    pig.hp = 19
    pig.shield = 10                    # 斩杀绕过护盾
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "attack")
    assert pig.hp == 0
    assert pig.shield == 10            # 护盾未被消耗
    assert any("斩杀" in x for x in r.new_log)


def test_execute_not_triggered_above_threshold():
    eng = engine_with(char("chen_daosheng"), char("big_pig"))
    chen, pig = eng.players
    pig.hp = 21
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    assert pig.hp == 18                # 21 - 3 普通伤害


def test_execute_threshold_boundary_at_20():
    eng = engine_with(char("chen_daosheng"), char("big_pig"))
    chen, pig = eng.players
    pig.hp = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    assert pig.hp == 17                # 恰为 20 不算低于 20，按普攻结算


# ---------------- 找史君：拖堂 ----------------

def test_drag_class_charges_on_rps_win():
    eng = engine_with(char("zhao_shijun"), char("big_pig"))
    zhao, pig = eng.players
    assert zhao.charge == 0
    eng.submit_rps(0, "rock")
    eng.submit_rps(1, "scissors")      # 找史君获胜 → 蓄力 +1
    assert zhao.charge == 1
    assert eng.phase == "action"


def test_drag_class_rejected_until_three_charges():
    eng = engine_with(char("zhao_shijun"), char("big_pig"))
    zhao, pig = eng.players
    zhao.charge = 2
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "skill")
    assert any("蓄力不足" in x for x in r.new_log)
    assert pig.hp == 50                # 未生效


def test_drag_class_effect_once_per_match():
    eng = engine_with(char("zhao_shijun"), char("big_pig"))
    zhao, pig = eng.players
    zhao.charge = 3
    pig.hp = 40
    pig.attack = 6
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")      # 第一次：生效
    assert pig.attack == 11            # 攻击 +5
    assert pig.hp == 12                # 40 - 70% = 12
    assert pig.status.get(C.ST_MANIA) == 1
    assert zhao.status.get(C.ST_DRAG_CLASS_USED) == 1
    assert zhao.charge == 0            # 释放后蓄力清零
    # 第二次：整局仅一次，拒绝且不再变化
    zhao.charge = 3
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "skill")
    assert any("只能使用一次" in x for x in r.new_log)
    assert pig.hp == 12


# ---------------- 大椒：火爆辣椒（猜拳平局反伤） ----------------

def test_firey_chili_deals_damage_on_tie():
    eng = engine_with(char("da_jiao"), char("old_dog"))
    jiao, dog = eng.players
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "rock")       # 平局 → 辣椒造成 2 点伤害
    assert r.rps_result["tie"] is True
    assert dog.hp == 38                 # 40 - 2
    assert jiao.hp == 40                # 自己不受影响
    assert r.phase["phase"] == "rps"    # 无人死亡，重开猜拳
    assert any("火爆辣椒" in x for x in r.new_log)


def test_firey_chili_respects_shield():
    eng = engine_with(char("da_jiao"), char("big_pig"))
    jiao, pig = eng.players
    pig.shield = 5
    eng.submit_rps(0, "paper")
    r = eng.submit_rps(1, "paper")      # 平局 → 护盾抵挡 2 点
    assert pig.shield == 3
    assert pig.hp == 50                 # 血量不受影响


def test_firey_chili_is_passive_and_rejected():
    eng = engine_with(char("da_jiao"), char("old_dog"))
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "skill")
    assert any("被动技能" in x for x in r.new_log)
    assert eng.phase == "action"        # 不消耗行动权
    assert eng.players[1].hp == 40


def test_firey_chili_tie_kills_opponent():
    eng = engine_with(char("da_jiao"), char("old_dog"))
    jiao, dog = eng.players
    dog.hp = 2
    eng.submit_rps(0, "scissors")
    r = eng.submit_rps(1, "scissors")   # 平局 → 辣椒击杀老狗
    assert dog.hp == 0
    assert eng.phase == "game_over"
    assert r.game_over["winner_index"] == 0


def test_firey_chili_tie_killing_shrimp_enters_death_duel():
    eng = engine_with(char("da_jiao"), char("emperor_shrimp"))
    jiao, shrimp = eng.players
    shrimp.hp = 2
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "rock")       # 平局 → 辣椒击杀帝皇虾 → 亡语决斗
    assert shrimp.hp == 0
    assert eng.phase == "death_rps"


def test_firey_chili_not_triggered_in_death_duel():
    # 死亡决斗平局仅判定复活，不触发辣椒伤害
    eng = engine_with(char("da_jiao"), char("emperor_shrimp"))
    jiao, shrimp = eng.players
    jiao.attack = 20
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")      # 击杀帝皇虾 → 进入亡语决斗
    assert eng.phase == "death_rps"
    eng.submit_rps(0, "rock")
    r = eng.submit_rps(1, "rock")       # 平局 → 复活，不触发辣椒
    assert shrimp.hp == 15              # 满血复活，未被辣椒扣血
    assert shrimp.max_hp == 15
    assert r.phase["phase"] == "rps"


# ---------------- 大宝剑：金剑不倒（攻击无视防御 + 免疫负面效果） ----------------

def test_gold_sword_attack_bypasses_shield_and_hat():
    eng = engine_with(char("big_sword"), char("old_dog"))
    sword, dog = eng.players
    dog.shield = 10
    dog.status[C.ST_HATS] = 2
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "attack")
    assert dog.hp == 40 - 25                     # 直击生命
    assert dog.shield == 10                      # 护盾未被消耗
    assert dog.status.get(C.ST_HATS) == 2        # 帽子未被消耗/清空


def test_gold_sword_attack_kills_through_defense():
    eng = engine_with(char("big_sword"), char("old_dog"))
    sword, dog = eng.players
    dog.hp = 20
    dog.shield = 20
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "attack")
    assert dog.hp == 0
    assert eng.phase == "game_over"
    assert r.game_over["winner_index"] == 0


def test_gold_sword_is_passive_and_rejected():
    eng = engine_with(char("big_sword"), char("old_dog"))
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "skill")
    assert any("被动技能" in x for x in r.new_log)
    assert eng.phase == "action"                 # 不消耗行动权
    assert eng.players[1].hp == 40


def test_gold_sword_takes_normal_attack_damage():
    eng = engine_with(char("big_sword"), char("old_dog"))
    sword, dog = eng.players
    eng.phase = "action"
    eng.actor_index = 1
    eng.submit_action(1, "attack")               # 老狗普攻大宝剑
    assert sword.hp == 15 - 6                    # 仅正常承伤，不免疫伤害


def test_gold_sword_immune_to_spread_debuff_but_takes_damage():
    eng = engine_with(char("king_xiang"), char("big_sword"))
    xiang, sword = eng.players
    eng.phase = "action"
    eng.actor_index = 0
    eng.submit_action(0, "skill")                # 翔王扩散大宝剑
    assert sword.attack == 25                    # 攻击不受脏东西削减
    assert sword.hp == 15 - 3                    # 但承受 3 点直击伤害
    assert sword.status.get(C.ST_DIRTY) is None


def test_gold_sword_immune_to_hypnosis():
    eng = engine_with(char("chen_daosheng"), char("big_sword"))
    chen, sword = eng.players
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "skill")            # 陈道生催眠大宝剑
    assert sword.attack == 25                    # 攻击不被减半
    assert sword.status.get(C.ST_SLEEP) is None
    assert any("免疫嗜睡" in x for x in r.new_log)


def test_gold_sword_immune_to_drag_class_but_consumes():
    eng = engine_with(char("zhao_shijun"), char("big_sword"))
    zhao, sword = eng.players
    zhao.charge = 3
    eng.phase = "action"
    eng.actor_index = 0
    r = eng.submit_action(0, "skill")            # 找史君拖堂大宝剑
    assert sword.attack == 25                    # 无狂躁攻击加成
    assert sword.hp == 15                        # 无血量削减
    assert sword.status.get(C.ST_MANIA) is None
    assert zhao.charge == 0                      # 释放后蓄力清零
    assert zhao.status.get(C.ST_DRAG_CLASS_USED) == 1   # 整局一次已消耗
    assert any("免疫狂躁" in x for x in r.new_log)
