"""测试辅助：确定性随机源、角色/手牌取用、引擎构造。"""

from game import storage
from game.engine import GameEngine
from game.models import Player


class FakeRng:
    """可控随机源。

    - sample_pools : start() 发候选牌时按顺序返回的角色 id 列表（每个玩家一组）
    - choices      : start() 依次发的手牌 id 列表
    - revives      : random() 返回值队列（0~1，用于亡语 50% 复活判定）
    """

    def __init__(self, revives=(), sample_pools=None, choices=()):
        self._revives = list(revives)
        self._sample_pools = [list(p) for p in sample_pools] if sample_pools else None
        self._choices = list(choices)

    def sample(self, seq, k):
        if self._sample_pools:
            pool_ids = self._sample_pools.pop(0)
            by_id = {c.id: c for c in seq}
            return [by_id[i] for i in pool_ids]
        return list(seq)[:k]

    def choice(self, seq):
        if self._choices:
            by_id = {c.id: c for c in seq}
            return by_id[self._choices.pop(0)]
        return seq[0]

    def random(self):
        return self._revives.pop(0)


def char(cid):
    return next(c for c in storage.load_characters() if c.id == cid)


def card(cid):
    return next(c for c in storage.load_skill_cards() if c.id == cid)


def engine_with(p0_char, p1_char, p0_card=None, p1_card=None, rng=None):
    """直接构造指定角色/手牌的引擎（跳过 start 随机分配）。"""
    eng = GameEngine([], [], rng=rng)
    eng.players = [
        Player.from_character(0, p0_char, p0_card),
        Player.from_character(1, p1_char, p1_card),
    ]
    eng.phase = "rps"
    return eng
