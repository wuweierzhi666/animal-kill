"""对局统计模块单测：聚合、平局、未选角、清空。"""

import pytest

from game import stats as stats_mod


@pytest.fixture(autouse=True)
def _isolated_stats_file(tmp_path, monkeypatch):
    """把统计写到临时目录，避免污染真实 data/stats.json。"""
    monkeypatch.setattr(stats_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(stats_mod, "STATS_FILE", tmp_path / "stats.json")
    yield
    if stats_mod.STATS_FILE.exists():
        stats_mod.STATS_FILE.unlink()


def test_empty_summary():
    s = stats_mod.stats_summary()
    assert s["total_matches"] == 0
    assert s["ties"] == 0
    assert s["characters"] == []
    assert s["recent"] == []


def test_record_match_aggregates():
    stats_mod.record_match("old_dog", "big_pig", 0)          # 老狗胜
    stats_mod.record_match("old_dog", "emperor_shrimp", 1)   # 帝皇虾胜
    stats_mod.record_match("big_pig", "old_dog", None)       # 平局

    s = stats_mod.stats_summary()
    assert s["total_matches"] == 3
    assert s["ties"] == 1
    assert s["total_picks"] == 6

    chars = {c["id"]: c for c in s["characters"]}
    assert chars["old_dog"]["picked"] == 3
    assert chars["old_dog"]["wins"] == 1
    assert chars["big_pig"]["picked"] == 2
    assert chars["big_pig"]["wins"] == 0
    assert chars["emperor_shrimp"]["picked"] == 1
    assert chars["emperor_shrimp"]["wins"] == 1
    assert chars["old_dog"]["win_rate"] == round(1 / 3 * 100, 1)


def test_record_match_null_character():
    # 选角阶段投降：一方未选角，不参与出场统计
    stats_mod.record_match("old_dog", None, 0)
    s = stats_mod.stats_summary()
    assert s["total_matches"] == 1
    assert s["total_picks"] == 1
    assert len(s["characters"]) == 1


def test_recent_limited():
    for i in range(25):
        stats_mod.record_match("old_dog", "big_pig", i % 2)
    s = stats_mod.stats_summary()
    assert s["total_matches"] == 25
    assert len(s["recent"]) == 20   # 只保留最近 20 条


def test_reset_stats():
    stats_mod.record_match("old_dog", "big_pig", 0)
    stats_mod.reset_stats()
    s = stats_mod.stats_summary()
    assert s["total_matches"] == 0
    assert s["characters"] == []
