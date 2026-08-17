"""《动物杀》服务端入口。

- 静态页面：/ 对战页、/admin 管理后台
- 管理后台 REST：/api/characters、/api/skill-cards 增删改查
- 联机：/ws WebSocket（房间码模式）
"""

from __future__ import annotations

import os

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from game import stats as stats_mod
from game import storage
from game.room import RoomManager

app = FastAPI(title="动物杀", version="1.0.0")
manager = RoomManager()

app.mount("/static", StaticFiles(directory="static"), name="static")


# ---------------- 页面 ----------------
@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.get("/admin")
async def admin():
    return FileResponse("static/admin.html")


@app.get("/stats")
async def stats_page():
    return FileResponse("static/stats.html")


# ---------------- 对局统计 ----------------
@app.get("/api/stats")
def api_stats():
    return stats_mod.stats_summary()


@app.delete("/api/stats")
def api_reset_stats():
    stats_mod.reset_stats()
    return {"ok": True}


# ---------------- 管理后台 REST ----------------
def _value_error(e: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(e))


@app.get("/api/characters")
def api_list_characters():
    return storage.list_characters()


@app.get("/api/characters/{char_id}")
def api_get_character(char_id: str):
    c = storage.get_character(char_id)
    if c is None:
        raise HTTPException(status_code=404, detail=f"角色「{char_id}」不存在")
    return c


@app.post("/api/characters")
def api_create_character(body: dict):
    try:
        return storage.create_character(body)
    except ValueError as e:
        raise _value_error(e)


@app.put("/api/characters/{char_id}")
def api_update_character(char_id: str, body: dict):
    try:
        return storage.update_character(char_id, body)
    except ValueError as e:
        raise _value_error(e)


@app.delete("/api/characters/{char_id}")
def api_delete_character(char_id: str):
    try:
        storage.delete_character(char_id)
    except ValueError as e:
        raise _value_error(e)
    return {"ok": True}


@app.get("/api/skill-cards")
def api_list_skill_cards():
    return storage.list_skill_cards()


@app.get("/api/skill-cards/{card_id}")
def api_get_skill_card(card_id: str):
    c = storage.get_skill_card(card_id)
    if c is None:
        raise HTTPException(status_code=404, detail=f"技能手牌「{card_id}」不存在")
    return c


@app.post("/api/skill-cards")
def api_create_skill_card(body: dict):
    try:
        return storage.create_skill_card(body)
    except ValueError as e:
        raise _value_error(e)


@app.put("/api/skill-cards/{card_id}")
def api_update_skill_card(card_id: str, body: dict):
    try:
        return storage.update_skill_card(card_id, body)
    except ValueError as e:
        raise _value_error(e)


@app.delete("/api/skill-cards/{card_id}")
def api_delete_skill_card(card_id: str):
    try:
        storage.delete_skill_card(card_id)
    except ValueError as e:
        raise _value_error(e)
    return {"ok": True}


# ---------------- WebSocket 联机 ----------------
@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    room = None
    index = None

    async def send_error(msg: str):
        await websocket.send_json({"type": "error", "msg": msg})

    try:
        while True:
            msg = await websocket.receive_json()
            mtype = msg.get("type")

            if mtype == "create_room":
                if room is not None:
                    await send_error("你已在一个房间中")
                    continue
                room = manager.create_room(websocket)
                index = 0
                await websocket.send_json({"type": "room_created", "code": room.code, "self_index": 0})

            elif mtype == "join_room":
                if room is not None:
                    await send_error("你已在一个房间中")
                    continue
                r, err = manager.join_room(str(msg.get("code", "")).strip(), websocket)
                if err:
                    await send_error(err)
                    continue
                room = r
                index = 1
                await websocket.send_json({"type": "join_ok", "code": room.code, "self_index": 1})
                await room.broadcast({"type": "player_joined"})

            elif mtype == "ready":
                if room is None:
                    await send_error("请先创建或加入房间")
                    continue
                await room.handle_ready(index)

            elif mtype == "choose_character":
                if room is None or room.engine is None:
                    await send_error("对局尚未开始")
                    continue
                await room.dispatch(room.engine.pick_character, index, msg.get("choice"))

            elif mtype == "choose_rps":
                if room is None or room.engine is None:
                    await send_error("对局尚未开始")
                    continue
                await room.dispatch(room.engine.submit_rps, index, msg.get("choice"))

            elif mtype == "act":
                if room is None or room.engine is None:
                    await send_error("对局尚未开始")
                    continue
                await room.dispatch(room.engine.submit_action, index, msg.get("action"))

            elif mtype == "surrender":
                if room is None or room.engine is None:
                    await send_error("对局尚未开始")
                    continue
                await room.dispatch(room.engine.surrender, index)

            elif mtype == "taunt":
                if room is None:
                    await send_error("请先创建或加入房间")
                    continue
                await room.handle_taunt(index, msg.get("text"))

            elif mtype == "restart":
                if room is None:
                    continue
                await room.handle_restart(index)

            elif mtype == "restart_response":
                if room is None:
                    continue
                await room.handle_restart_response(index, msg.get("accept") is True)

            elif mtype == "leave":
                break

    except WebSocketDisconnect:
        pass
    finally:
        if room is not None:
            await room.player_disconnected(index)
            manager.remove_room(room)


if __name__ == "__main__":
    # 0.0.0.0 允许局域网内其他设备（手机/另一台电脑）通过本机 IP 接入对局
    # 云端平台（如 Render）通过 PORT 环境变量指定监听端口，本地默认 8000
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
