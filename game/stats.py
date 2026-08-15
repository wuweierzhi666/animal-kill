"""对局数据统计：角色胜率、使用率等，持久化到 data/stats.json。

- record_match()：每局结束时调用一次，累加出场/胜场，写入最近对局。
- stats_summary()：聚合各角色使用率 / 胜率供前端展示。
- reset_stats()：清空全部统计。

统计写入为「临时文件 + 原子替换」，且任何失败都不影响对局本身。
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
STATS_FILE = DATA_DIR / "stats.json"
RECENT_LIMIT = 20


def _empty() -> dict:
    return {"total_matches": 0, "ties": 0, "characters": {}, "recent": []}


def _write(data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(DATA_DIR), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATS_FILE)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def load_stats() -> dict:
    if STATS_FILE.exists():
        try:
            data = json.loads(STATS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("total_matches", 0)
                data.setdefault("ties", 0)
                data.setdefault("characters", {})
                data.setdefault("recent", [])
                return data
        except Exception:
            pass
    return _empty()


def record_match(p0_cid: Optional[str], p1_cid: Optional[str],
                 winner_index: Optional[int]) -> None:
    """记录一局结果。winner_index 为 None 表示平局；角色 id 可为空（选角阶段投降未选角）。"""
    try:
        data = load_stats()
        data["total_matches"] += 1

        for cid in (p0_cid, p1_cid):
            if cid:
                data["characters"].setdefault(cid, {"picked": 0, "wins": 0})["picked"] += 1

        if winner_index is None:
            data["ties"] += 1
        else:
            wcid = p0_cid if winner_index == 0 else p1_cid
            if wcid:
                data["characters"].setdefault(wcid, {"picked": 0, "wins": 0})["wins"] += 1

        data["recent"].append({
            "t": int(time.time()),
            "p0": p0_cid,
            "p1": p1_cid,
            "winner": winner_index,
        })
        data["recent"] = data["recent"][-RECENT_LIMIT:]
        _write(data)
    except Exception:
        pass  # 统计失败绝不影响对局


def stats_summary() -> dict:
    """聚合统计：总对局、平局、总出场、各角色使用率/胜率、最近对局。"""
    data = load_stats()
    chars = data.get("characters", {})
    total_picks = sum(c.get("picked", 0) for c in chars.values())

    char_list = []
    for cid, rec in chars.items():
        picked = rec.get("picked", 0)
        wins = rec.get("wins", 0)
        char_list.append({
            "id": cid,
            "picked": picked,
            "wins": wins,
            "usage_rate": round(picked * 100 / total_picks, 1) if total_picks else 0,
            "win_rate": round(wins * 100 / picked, 1) if picked else 0,
        })
    char_list.sort(key=lambda c: (c["picked"], c["win_rate"]), reverse=True)

    return {
        "total_matches": data.get("total_matches", 0),
        "ties": data.get("ties", 0),
        "total_picks": total_picks,
        "characters": char_list,
        "recent": list(reversed(data.get("recent", []))),
    }


def reset_stats() -> None:
    _write(_empty())
