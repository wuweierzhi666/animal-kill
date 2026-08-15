"""技能与手牌效果实现。

所有效果函数统一签名 (engine, actor, target) -> list[str]，返回战斗日志条目，
由 engine 追加到全局日志。engine 提供伤害/治疗/护盾等结算原语。

纯被动效果（帝皇虾亡语、反咬）不在主动释放/使用路径中，见 engine.death_settlement。
"""

from __future__ import annotations

from . import constants as C


# ============ 角色主动技能 ============

def bear_paw(engine, actor, target):
    """臭狗熊·熊掌：需要累计蓄力 charge_required 次，释放造成当前攻击力伤害，蓄力清零。"""
    required = actor.character.skill_params.get("charge_required", 3)
    if actor.charge < required:
        return [f"{actor.character.name} 蓄力不足（{actor.charge}/{required}），熊掌无法释放！"]
    engine._apply_damage(target, actor.attack, f"{actor.character.name}的熊掌", is_attack=True)
    actor.charge = 0
    return [f"{actor.character.name} 释放熊掌，造成 {actor.attack} 点伤害！蓄力清零。"]


def greedy(engine, actor, target):
    """大猪·贪吃：获得等于自身当前生命值一半（向下取整）的护盾，护盾上限 20。"""
    shield_gain = actor.hp // 2
    actor.shield = min(C.MAX_SHIELD, actor.shield + shield_gain)
    return [f"{actor.character.name} 使用贪吃，获得 {shield_gain} 点护盾（当前 {actor.shield}/{C.MAX_SHIELD}）。"]


def bloodthirst(engine, actor, target):
    """老狗·嗜血：当前攻击力永久增加当前攻击力的一半（向下取整），可无限叠加。"""
    gain = actor.attack // 2
    actor.attack += gain
    return [f"{actor.character.name} 释放嗜血，攻击力 {actor.attack - gain} → {actor.attack}。"]


def wear_hat(engine, actor, target):
    """伟哥·戴帽：主动使用立即叠加一层帽子；每层帽抵挡 5 点伤害。"""
    actor.status[C.ST_HATS] = actor.status.get(C.ST_HATS, 0) + 1
    return [f"{actor.character.name} 戴上帽子，当前 {actor.status[C.ST_HATS]} 层。"]


def last_word(engine, actor, target):
    """帝皇虾·亡语：纯被动（死亡时 50% 复活），无法主动释放。"""
    return [f"{actor.character.name} 的亡语是被动技能，无法主动释放。"]


def spread(engine, actor, target):
    """翔王·扩散：对敌方施加脏东西 Debuff——攻击力 -1（最低 1）、当前生命值 -3，可无限叠加。

    扩散是 Debuff 而非攻击：直接扣除当前生命值（绕过护盾、不清除帽子）。
    攻击力削减绑定脏东西层数，并记录实际扣除值；净化清除脏东西时按实际值精确回补
    （攻击力触底后仍叠脏东西，但不再重复扣减，避免净化超额恢复）。
    大宝剑金剑不倒免疫脏东西：不叠加脏东西、不削减攻击，但仍承受 3 点直击伤害。
    """
    if target.character.skill_id == C.SKILL_GOLD_SWORD:
        engine._direct_hp_damage(target, 3, f"{actor.character.name}的扩散")
        return [f"{actor.character.name} 释放扩散！{target.character.name} 的金剑不倒免疫脏东西，仅受 3 点直击伤害。"]
    dirty = target.status.get(C.ST_DIRTY, 0) + 1
    target.status[C.ST_DIRTY] = dirty
    if target.attack > C.MIN_ATTACK:
        target.attack -= 1
        target.status[C.ST_DIRTY_LOSS] = target.status.get(C.ST_DIRTY_LOSS, 0) + 1
    engine._direct_hp_damage(target, 3, f"{actor.character.name}的扩散")
    return [f"{actor.character.name} 释放扩散！{target.character.name} 攻击力 -1、生命 -3（脏东西 {dirty} 层）。"]


def hypnosis(engine, actor, target):
    """陈道生·催眠：使敌方获得嗜睡效果，攻击力减半（向下取整），可无限叠加，最低不低于 1。

    嗜睡为永久状态：每释放一次催眠，敌方当前攻击力减半一次（对当前值取整）。
    记录实际扣除的攻击力（触底后不再扣减），供净化精确回补。
    大宝剑金剑不倒免疫嗜睡：催眠对其完全无效。
    """
    if target.character.skill_id == C.SKILL_GOLD_SWORD:
        return [f"{actor.character.name} 释放催眠！{target.character.name} 的金剑不倒免疫嗜睡，催眠无效。"]
    sleep = target.status.get(C.ST_SLEEP, 0) + 1
    target.status[C.ST_SLEEP] = sleep
    old_attack = target.attack
    target.attack = max(C.MIN_ATTACK, target.attack // 2)
    target.status[C.ST_SLEEP_LOSS] = target.status.get(C.ST_SLEEP_LOSS, 0) + (old_attack - target.attack)
    return [f"{actor.character.name} 释放催眠！{target.character.name} 获得嗜睡，攻击力减半（{target.attack}），嗜睡 {sleep} 层。"]


def drag_class(engine, actor, target):
    """找史君·拖堂：蓄力满 3 次后释放，使对方陷入狂躁——攻击力 +5、当前血量减少 70%，整局仅一次。

    蓄力由 engine 在猜拳获胜时自动 +1（见 engine._resolve_rps）；
    释放守卫（蓄力不足 / 已使用过）由 engine.submit_action 拦截。
    大宝剑金剑不倒免疫狂躁：拖堂无效，但释放仍消耗（整局一次、蓄力清零）。
    """
    actor.status[C.ST_DRAG_CLASS_USED] = 1
    actor.charge = 0
    if target.character.skill_id == C.SKILL_GOLD_SWORD:
        return [f"{actor.character.name} 释放拖堂！{target.character.name} 的金剑不倒免疫狂躁，拖堂无效。"]
    target.attack += C.MANIA_ATTACK_GAIN
    reduce = (target.hp * C.MANIA_HP_REDUCE_PCT) // 100
    target.hp = max(C.MIN_HP, target.hp - reduce)   # 直接扣血，绕过护盾/帽子
    target.status[C.ST_MANIA] = 1
    return [f"{actor.character.name} 释放拖堂！{target.character.name} 陷入狂躁，攻击力 +{C.MANIA_ATTACK_GAIN}、血量减少{C.MANIA_HP_REDUCE_PCT}%（-{reduce}，剩余 {target.hp}）。"]


def firey_chili(engine, actor, target):
    """大椒·火爆辣椒：纯被动（猜拳平局时对敌方造成 2 点伤害），无法主动释放。

    平局伤害由 engine 在猜拳结算时触发（见 engine._on_rps_tie），
    走正常伤害管线（可被护盾/帽子抵挡）。
    """
    return [f"{actor.character.name} 的火爆辣椒是被动技能，无法主动释放。"]


def gold_sword(engine, actor, target):
    """大宝剑·金剑不倒：纯被动，无法主动释放。

    效果在 engine 结算：普通攻击无视护盾与帽子直击生命（见 engine.submit_action）；
    免疫脏东西 / 嗜睡 / 狂躁等负面效果（见 skills.spread / hypnosis / drag_class）。
    """
    return [f"{actor.character.name} 的金剑不倒是被动技能，无法主动释放。"]


CHARACTER_SKILLS = {
    C.SKILL_BEAR_PAW: bear_paw,
    C.SKILL_GREEDY: greedy,
    C.SKILL_BLOODTHIRST: bloodthirst,
    C.SKILL_WEAR_HAT: wear_hat,
    C.SKILL_LAST_WORD: last_word,
    C.SKILL_SPREAD: spread,
    C.SKILL_HYPNOSIS: hypnosis,
    C.SKILL_DRAG_CLASS: drag_class,
    C.SKILL_FIREY_CHILI: firey_chili,
    C.SKILL_GOLD_SWORD: gold_sword,
}


# ============ 技能手牌效果 ============

def peach(engine, owner, target):
    """桃子：立即恢复自身最大生命值一半血量，不可超出上限。"""
    heal = owner.max_hp // 2
    actual = min(heal, owner.max_hp - owner.hp)
    owner.hp += actual
    return [f"{owner.character.name} 使用桃子，恢复 {actual} 点生命（{owner.hp}/{owner.max_hp}）。"]


def draw_sword(engine, owner, target):
    """拔剑：立即清除敌方所有护盾。"""
    cleared = target.shield
    target.shield = 0
    return [f"{owner.character.name} 使用拔剑，清除了 {target.character.name} 的 {cleared} 点护盾。"]


def purify(engine, owner, target):
    """净化：清除自身所有负面效果——脏东西、嗜睡、狂躁，并按实际扣除值回补攻击力。

    攻击力回补绑定实际扣除记录（脏东西/嗜睡触底后不再重复扣减，故按记录值精确回补）；
    狂躁视为负面效果一并清除，撤销其攻击力 +5。
    """
    dirty = owner.status.get(C.ST_DIRTY, 0)
    sleep = owner.status.get(C.ST_SLEEP, 0)
    mania = owner.status.get(C.ST_MANIA, 0)
    restore = owner.status.get(C.ST_DIRTY_LOSS, 0) + owner.status.get(C.ST_SLEEP_LOSS, 0)

    owner.status[C.ST_DIRTY] = 0
    owner.status[C.ST_DIRTY_LOSS] = 0
    owner.status[C.ST_SLEEP] = 0
    owner.status[C.ST_SLEEP_LOSS] = 0
    owner.attack += restore
    if mania:
        owner.attack = max(C.MIN_ATTACK, owner.attack - C.MANIA_ATTACK_GAIN)
        owner.status[C.ST_MANIA] = 0

    cleared = []
    if dirty:
        cleared.append(f"{dirty} 层脏东西")
    if sleep:
        cleared.append(f"{sleep} 层嗜睡")
    if mania:
        cleared.append("狂躁")
    desc = "、".join(cleared) if cleared else "所有负面效果"
    return [f"{owner.character.name} 使用净化，清除{desc}，攻击力 {owner.attack}。"]


def counter_bite_effect(engine, owner, target):
    """反咬（被动，由 engine 在死亡结算时调用）：对敌方造成自身当前攻击力等额伤害。"""
    dmg = owner.attack
    engine._apply_damage(target, dmg, f"{owner.character.name}的反咬", is_attack=True)
    return [f"{owner.character.name} 死亡触发反咬，对 {target.character.name} 造成 {dmg} 点伤害！"]


CARD_EFFECTS = {
    C.CARD_COUNTER_BITE: counter_bite_effect,
    C.CARD_PEACH: peach,
    C.CARD_DRAW_SWORD: draw_sword,
    C.CARD_PURIFY: purify,
}
