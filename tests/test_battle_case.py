"""标准对局复现：设计文档第 7 节「老狗（桃子）vs 帝皇虾（反咬）」全流程。

注意：文档案例第 4 步「剩余血量 11」为手写笔误，本测试按规则实现——普攻伤害=攻击力 13 → 帝皇虾剩 7 血；
复活规则：平局或获胜均可复活，复活后当前生命 = 新最大生命（满血，15）。
"""

from game import storage
from game.engine import GameEngine

from .helpers import FakeRng


def test_standard_battle_case():
    chars = storage.load_characters()
    cards = storage.load_skill_cards()
    rng = FakeRng(
        sample_pools=[
            ["old_dog", "big_pig", "weige"],                      # 玩家A候选
            ["emperor_shrimp", "king_xiang", "stinky_bear"],      # 玩家B候选
        ],
        choices=["peach", "counter_bite"],
    )

    eng = GameEngine(chars, cards, rng=rng)
    eng.start()

    # 开局挑选阶段：各得 3 名候选
    assert eng.phase == "pick"
    assert len(eng.pick_pool) == 2 and all(len(p) == 3 for p in eng.pick_pool)

    # 双方各自挑选角色
    r = eng.pick_character(0, 0)   # 老狗
    assert eng.phase == "pick"     # 一方选定后仍处于挑选阶段
    r = eng.pick_character(1, 0)   # 帝皇虾 → 双方选定，进入猜拳
    assert eng.phase == "rps"

    assert [p.character.id for p in eng.players] == ["old_dog", "emperor_shrimp"]
    assert eng.players[0].hand_card.id == "peach"
    assert eng.players[1].hand_card.id == "counter_bite"

    def rps(a, b):
        eng.submit_rps(0, a)
        return eng.submit_rps(1, b)

    # 第 1 步：双方均出石头 → 平局，回合作废
    r = rps("rock", "rock")
    assert r.rps_result["tie"] is True
    assert r.phase["phase"] == "rps"

    # 第 2 步：老狗(石) 胜 帝皇虾(剪) → 嗜血 6→9
    r = rps("rock", "scissors")
    assert r.phase["phase"] == "action" and r.phase["actor_index"] == 0
    eng.submit_action(0, "skill")
    assert eng.players[0].attack == 9
    assert eng.players[0].hp == 40

    # 第 3 步：老狗(布) 胜 → 嗜血 9→13
    rps("paper", "rock")
    eng.submit_action(0, "skill")
    assert eng.players[0].attack == 13

    # 第 4 步：普通攻击 → 帝皇虾 20→7（文档笔误写 11，按规则应为 7）
    rps("paper", "rock")
    eng.submit_action(0, "attack")
    assert eng.players[1].hp == 7
    assert eng.players[1].attack == 5

    # 第 5 步：嗜血 13→19
    rps("paper", "rock")
    eng.submit_action(0, "skill")
    assert eng.players[0].attack == 19

    # 第 6 步：普攻 → 帝皇虾死亡 → 死亡决斗获胜 → 复活成功（满血）
    rps("paper", "rock")
    r = eng.submit_action(0, "attack")
    assert eng.phase == "death_rps"          # 死亡自动触发猜拳复活判定
    r = rps("paper", "scissors")             # 帝皇虾(玩家B)剪刀胜 老狗(玩家A)布 → 复活
    assert eng.players[1].hp == 15           # 满血复活 = 新最大生命 15
    assert eng.players[1].max_hp == 15       # 20 - 5
    assert eng.players[1].attack == 10       # 5 + 5
    assert r.phase["phase"] == "rps"         # 复活成功，无人死亡，下一回合

    # 第 7 步：普攻 → 死亡 → 死亡决斗落败 → 触发反咬 10 伤 → 老狗胜
    rps("paper", "rock")
    r = eng.submit_action(0, "attack")
    assert eng.phase == "death_rps"
    r = rps("rock", "scissors")              # 帝皇虾(玩家B)剪刀 负于 老狗(玩家A)石头 → 阵亡
    assert eng.players[1].hp == 0
    assert eng.players[0].hp == 30           # 40 - 10
    assert eng.phase == "game_over"
    assert r.game_over["winner_index"] == 0
    assert r.game_over["winner_name"] == "老狗"
