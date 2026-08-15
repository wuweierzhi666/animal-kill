"""房间管理：房间码、WebSocket 通信、回合计时、游戏生命周期。

引擎是同步纯逻辑，本模块用 asyncio 任务实现 5 秒猜拳/15 秒行动限时，
并通过一把锁串行化引擎操作，保证一个房间内的结算原子性。
"""

from __future__ import annotations

import asyncio
import random
import time

from . import constants as C
from . import stats as stats_mod
from . import storage
from .engine import GameEngine
from .models import PHASE_RPS, PHASE_ACTION, PHASE_PICK, PHASE_DEATH_RPS


class Room:
    def __init__(self, code: str, socket0):
        self.code = code
        self.sockets = [socket0, None]
        self.ready = [False, False]
        self.restart_requester: int | None = None  # 发起「再来一局」的玩家；None 表示无挂起请求
        self.engine: GameEngine | None = None
        self.phase_task: asyncio.Task | None = None
        self.lock = asyncio.Lock()
        self.over = False

    # ---------- 消息收发 ----------
    async def _safe_send(self, socket, msg) -> None:
        if socket is None:
            return
        try:
            await socket.send_json(msg)
        except Exception:
            pass

    async def broadcast(self, msg) -> None:
        for s in self.sockets:
            await self._safe_send(s, msg)

    def add_player(self, index: int, socket) -> None:
        self.sockets[index] = socket

    # ---------- 计时器 ----------
    def _now_ms(self) -> int:
        return int(time.time() * 1000)

    def _cancel_timer(self) -> None:
        if self.phase_task:
            self.phase_task.cancel()
            self.phase_task = None

    def _schedule_rps(self) -> None:
        self._cancel_timer()
        self.phase_task = asyncio.create_task(self._run_rps_timeout(C.RPS_TIMEOUT))

    def _schedule_action(self) -> None:
        self._cancel_timer()
        self.phase_task = asyncio.create_task(self._run_action_timeout(C.ACTION_TIMEOUT))

    def _schedule_pick(self) -> None:
        self._cancel_timer()
        self.phase_task = asyncio.create_task(self._run_pick_timeout(C.PICK_TIMEOUT))

    async def _run_pick_timeout(self, delay: float) -> None:
        try:
            await asyncio.sleep(delay)
            await self.dispatch(self.engine.timeout_pick)
        except asyncio.CancelledError:
            pass

    async def _run_rps_timeout(self, delay: float) -> None:
        try:
            await asyncio.sleep(delay)
            await self.dispatch(self.engine.timeout_rps)
        except asyncio.CancelledError:
            pass

    async def _run_action_timeout(self, delay: float) -> None:
        try:
            await asyncio.sleep(delay)
            await self.dispatch(self.engine.timeout_action)
        except asyncio.CancelledError:
            pass

    # ---------- 统一引擎入口 ----------
    async def dispatch(self, func, *args):
        """持锁串行执行一次引擎操作，并按结果广播日志/阶段/状态/胜负。"""
        async with self.lock:
            if self.engine is None or self.over:
                return
            result = func(*args)
            await self._apply_turn(result)

    async def _apply_turn(self, result) -> None:
        if result.new_log:
            await self.broadcast({"type": "log", "entries": result.new_log})
        if result.rps_result:
            await self.broadcast({"type": "rps_result", **result.rps_result})

        state = self.engine.get_state().to_dict()

        if result.phase:
            if result.phase["phase"] == PHASE_PICK:
                self._schedule_pick()
                await self.broadcast(
                    {
                        "type": "pick_phase",
                        "pick_pool": result.pick_pool,
                        "deadline": self._now_ms() + C.PICK_TIMEOUT * 1000,
                    }
                )
            elif result.phase["phase"] == PHASE_DEATH_RPS:
                # 帝皇虾死亡决斗：复用 5 秒猜拳计时，超时双方自动出拳
                self._schedule_rps()
                await self.broadcast(
                    {"type": "death_rps", "deadline": self._now_ms() + C.RPS_TIMEOUT * 1000}
                )
            elif result.phase["phase"] == PHASE_RPS:
                self._schedule_rps()
                await self.broadcast(
                    {"type": "rps_phase", "deadline": self._now_ms() + C.RPS_TIMEOUT * 1000}
                )
            elif result.phase["phase"] == PHASE_ACTION:
                self._schedule_action()
                await self.broadcast(
                    {
                        "type": "action_phase",
                        "actor_index": result.phase["actor_index"],
                        "deadline": self._now_ms() + C.ACTION_TIMEOUT * 1000,
                    }
                )

        await self.broadcast({"type": "state_update", "state": state})

        if result.game_over:
            self.over = True
            self._cancel_timer()
            await self.broadcast({"type": "game_over", **result.game_over})
            self._record_stats()

    # ---------- 游戏生命周期 ----------
    async def start_game(self) -> None:
        try:
            self.engine = GameEngine(
                storage.load_characters(), storage.load_skill_cards(), random.Random()
            )
        except ValueError as e:
            await self.broadcast({"type": "error", "msg": str(e)})
            return
        self.over = False
        result = self.engine.start()
        state = self.engine.get_state().to_dict()
        for i, s in enumerate(self.sockets):
            await self._safe_send(s, {"type": "game_start", "self_index": i, "state": state})
        await self._apply_turn(result)

    async def handle_taunt(self, index: int, text) -> None:
        """转发嘲讽给双方（仅预设台词，白名单外忽略，不涉及引擎状态）。"""
        text = str(text or "").strip()
        if text not in C.TAUNTS:
            return
        await self.broadcast({"type": "taunt", "player_index": index, "text": text})

    async def handle_ready(self, index: int) -> None:
        self.ready[index] = True
        await self.broadcast({"type": "player_ready", "player_index": index})
        if self.ready[0] and self.ready[1]:
            await self.broadcast({"type": "both_ready"})
            await self.start_game()

    def _record_stats(self) -> None:
        """对局结束时记录统计（每局一次，失败不影响对局）。"""
        if self.engine is None:
            return
        state = self.engine.get_state()
        p0, p1 = state.players
        c0 = p0.character.id if p0.character else None
        c1 = p1.character.id if p1.character else None
        stats_mod.record_match(c0, c1, state.winner_index)

    async def handle_restart(self, index: int) -> None:
        """再来一局：一方先请求挂起并广播给对方确认，对方同意（或也已点）即自动开局。

        对局未结束时忽略，避免对局中误触；拒绝路径由 handle_restart_response 处理。
        """
        if not self.over or self.engine is None:
            return
        if self.restart_requester is None:
            self.restart_requester = index
            await self.broadcast({"type": "restart_request", "player_index": index})
            return
        if self.restart_requester == index:
            return  # 重复请求
        # 对方已请求 → 本次点击视同同意
        self.restart_requester = None
        await self._start_again()

    async def handle_restart_response(self, index: int, accept: bool) -> None:
        """对方对再来一局请求的回复：同意即开局，拒绝则双方退回大厅。"""
        if self.restart_requester is None or self.restart_requester == index:
            return
        self.restart_requester = None
        if accept:
            await self.broadcast({"type": "restart_accepted", "player_index": index})
            await self._start_again()
        else:
            await self.broadcast({"type": "restart_rejected", "player_index": index})

    async def _start_again(self) -> None:
        """双方同意后重置房间直接开局（跳过大厅准备阶段）。"""
        self.ready = [False, False]
        await self.start_game()

    async def player_disconnected(self, index: int) -> None:
        self._cancel_timer()
        await self.broadcast({"type": "player_left", "player_index": index})


class RoomManager:
    def __init__(self):
        self.rooms: dict[str, Room] = {}

    def create_room(self, socket) -> Room:
        while True:
            code = f"{random.randint(0, 9999):04d}"
            if code not in self.rooms:
                break
        room = Room(code, socket)
        self.rooms[code] = room
        return room

    def join_room(self, code: str, socket):
        room = self.rooms.get(code)
        if room is None:
            return None, "房间不存在"
        if room.sockets[1] is not None:
            return None, "房间已满"
        room.add_player(1, socket)
        return room, None

    def remove_room(self, room: Room) -> None:
        self.rooms.pop(room.code, None)
