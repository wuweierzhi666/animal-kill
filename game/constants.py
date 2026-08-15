"""全局常量定义。

包含：石头剪刀布枚举、回合时限、数值下限、状态字典键名。
"""

# ---- 石头剪刀布 ----
RPS_ROCK = "rock"
RPS_SCISSORS = "scissors"
RPS_PAPER = "paper"
RPS_CHOICES = (RPS_ROCK, RPS_SCISSORS, RPS_PAPER)

# RPS 胜负判定表：{出拳: 能赢过的手势}
_RPS_BEATS = {
    RPS_ROCK: RPS_SCISSORS,
    RPS_SCISSORS: RPS_PAPER,
    RPS_PAPER: RPS_ROCK,
}


def rps_winner(choice_a: str, choice_b: str):
    """返回 (winner_index, is_tie)。

    winner_index 为 0 表示 A 胜、1 表示 B 胜；平局返回 (None, True)。
    """
    if choice_a == choice_b:
        return None, True
    if _RPS_BEATS[choice_a] == choice_b:
        return 0, False
    return 1, False


# ---- 回合时限（秒） ----
RPS_TIMEOUT = 15     # 猜拳限时；双方都出拳立即结算，超时未出拳者本回合判负
ACTION_TIMEOUT = 15  # 行动阶段限时，超时自动跳过（行动权作废）
PICK_TIMEOUT = 30    # 开局角色挑选限时，超时自动选择第一张

# ---- 数值约束 ----
MIN_HP = 0
MIN_ATTACK = 1     # 攻击力最低为 1，不得低于 1
MIN_MAX_HP = 5     # 帝皇虾复活后最大生命值最低锁定
MAX_SHIELD = 20    # 护盾上限
EXECUTE_HP_THRESHOLD = 20  # 陈道生斩杀：敌方当前血量低于该值，发动攻击直接斩杀
MANIA_ATTACK_GAIN = 5      # 找史君拖堂：对方狂躁攻击力 +5
MANIA_HP_REDUCE_PCT = 70   # 找史君拖堂：对方当前血量减少 70%
FIREY_CHILI_DAMAGE = 2     # 大椒火爆辣椒：猜拳平局时对敌方造成 2 点伤害

# ---- 开局角色挑选 ----
PICK_POOL_SIZE = 3  # 随机给出的候选角色数量

# ---- 状态字典键名（model.Player.status） ----
ST_HATS = "hats"                 # 伟哥帽子层数
ST_DIRTY = "dirty"               # 翔王脏东西 Debuff 层数
ST_DIRTY_LOSS = "dirty_loss"     # 脏东西实际扣除的攻击力（净化按此精确回补）
ST_REVIVED = "revived"           # 帝皇虾是否已复活过（用于显示/日志）
ST_COUNTER_BITE_USED = "counter_bite_used"  # 反咬是否已触发过
ST_DEATH_DUEL_DECIDED = "death_duel_decided"  # 帝皇虾本次死亡是否已通过猜拳判定
ST_SLEEP = "sleep"               # 陈道生催眠：嗜睡层数，每层攻击力减半
ST_SLEEP_LOSS = "sleep_loss"     # 嗜睡实际扣除的攻击力（净化按此精确回补）
ST_MANIA = "mania"               # 找史君拖堂：对方狂躁（攻击+5、血量-70%）
ST_DRAG_CLASS_USED = "drag_class_used"  # 找史君拖堂：是否已使用（整局仅一次）

# ---- 嘲讽台词（游戏过程中可发送给对手，服务端按白名单校验） ----
TAUNTS = [
    "菜就多练",
    "投了吧，别浪费我的时间",
    "你要醒醒哦",
]

# ---- 手牌效果 ----
CARD_COUNTER_BITE = "counter_bite"
CARD_PEACH = "peach"
CARD_DRAW_SWORD = "draw_sword"
CARD_PURIFY = "purify"

# ---- 角色技能 ----
SKILL_BEAR_PAW = "bear_paw"
SKILL_GREEDY = "greedy"
SKILL_BLOODTHIRST = "bloodthirst"
SKILL_WEAR_HAT = "wear_hat"
SKILL_LAST_WORD = "last_word"
SKILL_SPREAD = "spread"
SKILL_HYPNOSIS = "hypnosis"
SKILL_DRAG_CLASS = "drag_class"
SKILL_FIREY_CHILI = "firey_chili"
SKILL_GOLD_SWORD = "gold_sword"

# 纯被动技能（行动阶段释放按钮应禁用/拒绝，无法主动释放）
PASSIVE_SKILLS = {SKILL_LAST_WORD, SKILL_WEAR_HAT, SKILL_FIREY_CHILI, SKILL_GOLD_SWORD}
