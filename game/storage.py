"""JSON 持久化：角色与技能手牌的读取、写入、播种、CRUD。

数据文件 data/characters.json 与 data/skill_cards.json 首次缺失时自动播种默认数据。
所有写入采用「临时文件 + 原子替换」，避免中途崩溃损坏文件。
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from . import constants as C
from .models import Character, SkillCard

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CHARACTERS_FILE = DATA_DIR / "characters.json"
SKILL_CARDS_FILE = DATA_DIR / "skill_cards.json"

# 技能行为白名单：自定义角色的 skill_id / 手牌 effect_id 必须落在引擎已实现的范围内
from .skills import CHARACTER_SKILLS, CARD_EFFECTS  # noqa: E402

KNOWN_CHARACTER_SKILLS = set(CHARACTER_SKILLS)
KNOWN_CARD_EFFECTS = set(CARD_EFFECTS)

DEFAULT_CHARACTERS = [
    {
        "id": "stinky_bear",
        "name": "臭狗熊",
        "max_hp": 100,
        "base_attack": 30,
        "skill_id": C.SKILL_BEAR_PAW,
        "skill_name": "熊掌",
        "skill_description": "主动技能熊掌需满3层蓄力；猜拳获胜后可在行动阶段选择「蓄力跳过」主动蓄力+1（获胜不再自动蓄力）；满3层前无法普通攻击或释放熊掌，普通攻击或释放熊掌后蓄力清零",
        "skill_params": {"charge_required": 3},
    },
    {
        "id": "big_pig",
        "name": "大猪",
        "max_hp": 50,
        "base_attack": 5,
        "skill_id": C.SKILL_GREEDY,
        "skill_name": "贪吃",
        "skill_description": "获得护盾，护盾数值等于自身当前生命值向下取整一半",
    },
    {
        "id": "old_dog",
        "name": "老狗",
        "max_hp": 40,
        "base_attack": 6,
        "skill_id": C.SKILL_BLOODTHIRST,
        "skill_name": "嗜血",
        "skill_description": "自身当前攻击力永久增加当前攻击力向下取整一半，可无限叠加",
    },
    {
        "id": "weige",
        "name": "伟哥",
        "max_hp": 45,
        "base_attack": 6,
        "skill_id": C.SKILL_WEAR_HAT,
        "skill_name": "戴帽",
        "skill_description": "被动技能：每一次猜拳平局自动叠加一层帽子状态，每层帽子可抵挡5点伤害，可无限叠加；受到任意一次攻击后清空所有帽子层数（无需主动释放）",
    },
    {
        "id": "emperor_shrimp",
        "name": "帝皇虾",
        "max_hp": 20,
        "base_attack": 5,
        "skill_id": C.SKILL_LAST_WORD,
        "skill_name": "亡语",
        "skill_description": "被动技能：血量归零死亡时自动触发猜拳，猜拳获胜则复活；复活后攻击力+5、最大生命-5（最低锁定5）、当前血量恢复为新最大生命值的一半（无需主动释放）",
    },
    {
        "id": "king_xiang",
        "name": "翔王",
        "max_hp": 50,
        "base_attack": 4,
        "skill_id": C.SKILL_SPREAD,
        "skill_name": "扩散",
        "skill_description": "对敌方施加脏东西负面Debuff，敌方攻击力永久减1、当前生命值减3，该效果可无限叠加",
    },
    {
        "id": "chen_daosheng",
        "name": "陈道生",
        "max_hp": 20,
        "base_attack": 3,
        "skill_id": C.SKILL_HYPNOSIS,
        "skill_name": "催眠",
        "skill_description": "主动技能催眠：使敌方获得嗜睡效果，攻击力减半（向下取整），可无限叠加，攻击力最低不低于1；被动斩杀：敌方当前血量低于20时，发动普通攻击直接斩杀",
        "skill_params": {"execute_threshold": C.EXECUTE_HP_THRESHOLD},
    },
    {
        "id": "zhao_shijun",
        "name": "找史君",
        "max_hp": 30,
        "base_attack": 7,
        "skill_id": C.SKILL_DRAG_CLASS,
        "skill_name": "拖堂",
        "skill_description": "猜拳获胜时拖堂蓄力+1；蓄力满3次后可在行动阶段释放拖堂，使对方陷入狂躁（攻击力+5、当前血量减少70%），整局仅能使用一次",
        "skill_params": {"charge_required": 3},
    },
    {
        "id": "da_jiao",
        "name": "大椒",
        "max_hp": 40,
        "base_attack": 5,
        "skill_id": C.SKILL_FIREY_CHILI,
        "skill_name": "火爆辣椒",
        "skill_description": "被动技能：每一次猜拳平局都能对敌方造成 2 点伤害（可被护盾/帽子抵挡，无需主动释放）",
        "skill_params": {},
    },
    {
        "id": "big_sword",
        "name": "大宝剑",
        "max_hp": 15,
        "base_attack": 25,
        "skill_id": C.SKILL_GOLD_SWORD,
        "skill_name": "金剑不倒",
        "skill_description": "被动技能：普通攻击无视护盾与帽子直击生命；免疫脏东西/嗜睡/狂躁等负面效果（只攻不防，金剑不倒）",
        "skill_params": {},
    },
]

DEFAULT_SKILL_CARDS = [
    {
        "id": "counter_bite",
        "name": "反咬",
        "effect_id": C.CARD_COUNTER_BITE,
        "description": "持有者死亡时触发，对敌方造成自身当前攻击力等额伤害。若该伤害直接击杀敌方，持有者直接判定对局胜利。整局仅可触发一次。",
    },
    {
        "id": "peach",
        "name": "桃子",
        "effect_id": C.CARD_PEACH,
        "description": "立即恢复自身最大生命值一半血量，血量不可超出上限。",
    },
    {
        "id": "draw_sword",
        "name": "拔剑",
        "effect_id": C.CARD_DRAW_SWORD,
        "description": "立即清除敌方所有护盾值。",
    },
    {
        "id": "purify",
        "name": "净化",
        "effect_id": C.CARD_PURIFY,
        "description": "立即清除自身所有负面Debuff状态。",
    },
]


# ---------------- 通用 IO ----------------

def _read_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(DATA_DIR), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _ensure_seeded() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not CHARACTERS_FILE.exists():
        _write_json(CHARACTERS_FILE, {"characters": DEFAULT_CHARACTERS})
    if not SKILL_CARDS_FILE.exists():
        _write_json(SKILL_CARDS_FILE, {"skill_cards": DEFAULT_SKILL_CARDS})


# ---------------- 角色 CRUD ----------------

def _char_to_dict(c: Character) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "max_hp": c.max_hp,
        "base_attack": c.base_attack,
        "skill_id": c.skill_id,
        "skill_name": c.skill_name,
        "skill_description": c.skill_description,
        "skill_params": dict(c.skill_params),
    }


def _char_from_dict(d: dict) -> Character:
    return Character(
        id=d["id"],
        name=d["name"],
        max_hp=d["max_hp"],
        base_attack=d["base_attack"],
        skill_id=d["skill_id"],
        skill_name=d["skill_name"],
        skill_description=d["skill_description"],
        skill_params=d.get("skill_params", {}) or {},
    )


def load_characters() -> list[Character]:
    _ensure_seeded()
    data = _read_json(CHARACTERS_FILE)
    return [_char_from_dict(c) for c in data.get("characters", [])]


def save_characters(chars: list[Character]) -> None:
    _write_json(CHARACTERS_FILE, {"characters": [_char_to_dict(c) for c in chars]})


def list_characters() -> list[dict]:
    return [_char_to_dict(c) for c in load_characters()]


def get_character(char_id: str) -> Optional[dict]:
    for c in list_characters():
        if c["id"] == char_id:
            return c
    return None


def create_character(data: dict) -> dict:
    data = dict(data)
    validate_character(data)
    chars = load_characters()
    if any(c.id == data["id"] for c in chars):
        raise ValueError(f"角色 id「{data['id']}」已存在")
    chars.append(_char_from_dict(data))
    save_characters(chars)
    return _char_to_dict(chars[-1])


def update_character(char_id: str, data: dict) -> dict:
    data = dict(data)
    data.setdefault("id", char_id)
    if data["id"] != char_id:
        raise ValueError("不允许修改角色 id")
    validate_character(data)
    chars = load_characters()
    for i, c in enumerate(chars):
        if c.id == char_id:
            chars[i] = _char_from_dict(data)
            save_characters(chars)
            return _char_to_dict(chars[i])
    raise ValueError(f"角色「{char_id}」不存在")


def delete_character(char_id: str) -> None:
    chars = load_characters()
    new_chars = [c for c in chars if c.id != char_id]
    if len(new_chars) == len(chars):
        raise ValueError(f"角色「{char_id}」不存在")
    save_characters(new_chars)


def _missing_fields(data: dict, required: list) -> list:
    missing = []
    for k in required:
        v = data.get(k)
        if v is None or v == "":
            missing.append(k)
    return missing


def validate_character(data: dict) -> None:
    required = ["id", "name", "max_hp", "base_attack", "skill_id", "skill_name", "skill_description"]
    missing = _missing_fields(data, required)
    if missing:
        raise ValueError(f"缺少必填字段：{', '.join(missing)}")
    if not isinstance(data["id"], str) or not data["id"].strip():
        raise ValueError("id 不能为空")
    if not isinstance(data["name"], str) or not data["name"].strip():
        raise ValueError("name 不能为空")
    if not isinstance(data["max_hp"], int) or isinstance(data["max_hp"], bool) or data["max_hp"] < 1:
        raise ValueError("max_hp 必须为不小于 1 的整数")
    if not isinstance(data["base_attack"], int) or isinstance(data["base_attack"], bool) or data["base_attack"] < 0:
        raise ValueError("base_attack 必须为不小于 0 的整数")
    if data["skill_id"] not in KNOWN_CHARACTER_SKILLS:
        raise ValueError(f"skill_id 必须为已实现技能之一：{sorted(KNOWN_CHARACTER_SKILLS)}")
    if "skill_params" in data and data["skill_params"] is not None:
        if not isinstance(data["skill_params"], dict):
            raise ValueError("skill_params 必须为对象")


# ---------------- 技能手牌 CRUD ----------------

def _card_to_dict(c: SkillCard) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "effect_id": c.effect_id,
        "description": c.description,
        "params": dict(c.params),
    }


def _card_from_dict(d: dict) -> SkillCard:
    return SkillCard(
        id=d["id"],
        name=d["name"],
        effect_id=d["effect_id"],
        description=d["description"],
        params=d.get("params", {}) or {},
    )


def load_skill_cards() -> list[SkillCard]:
    _ensure_seeded()
    data = _read_json(SKILL_CARDS_FILE)
    return [_card_from_dict(c) for c in data.get("skill_cards", [])]


def save_skill_cards(cards: list[SkillCard]) -> None:
    _write_json(SKILL_CARDS_FILE, {"skill_cards": [_card_to_dict(c) for c in cards]})


def list_skill_cards() -> list[dict]:
    return [_card_to_dict(c) for c in load_skill_cards()]


def get_skill_card(card_id: str) -> Optional[dict]:
    for c in list_skill_cards():
        if c["id"] == card_id:
            return c
    return None


def create_skill_card(data: dict) -> dict:
    data = dict(data)
    validate_skill_card(data)
    cards = load_skill_cards()
    if any(c.id == data["id"] for c in cards):
        raise ValueError(f"技能手牌 id「{data['id']}」已存在")
    cards.append(_card_from_dict(data))
    save_skill_cards(cards)
    return _card_to_dict(cards[-1])


def update_skill_card(card_id: str, data: dict) -> dict:
    data = dict(data)
    data.setdefault("id", card_id)
    if data["id"] != card_id:
        raise ValueError("不允许修改技能手牌 id")
    validate_skill_card(data)
    cards = load_skill_cards()
    for i, c in enumerate(cards):
        if c.id == card_id:
            cards[i] = _card_from_dict(data)
            save_skill_cards(cards)
            return _card_to_dict(cards[i])
    raise ValueError(f"技能手牌「{card_id}」不存在")


def delete_skill_card(card_id: str) -> None:
    cards = load_skill_cards()
    new_cards = [c for c in cards if c.id != card_id]
    if len(new_cards) == len(cards):
        raise ValueError(f"技能手牌「{card_id}」不存在")
    save_skill_cards(new_cards)


def validate_skill_card(data: dict) -> None:
    required = ["id", "name", "effect_id", "description"]
    missing = _missing_fields(data, required)
    if missing:
        raise ValueError(f"缺少必填字段：{', '.join(missing)}")
    if not isinstance(data["id"], str) or not data["id"].strip():
        raise ValueError("id 不能为空")
    if not isinstance(data["name"], str) or not data["name"].strip():
        raise ValueError("name 不能为空")
    if data["effect_id"] not in KNOWN_CARD_EFFECTS:
        raise ValueError(f"effect_id 必须为已实现效果之一：{sorted(KNOWN_CARD_EFFECTS)}")
    if "params" in data and data["params"] is not None:
        if not isinstance(data["params"], dict):
            raise ValueError("params 必须为对象")
