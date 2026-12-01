"""种子数据隔离（对应 docs/specs/seed-isolation.md 与审计 P0-2 / Issue #31）。

默认环境下用户第一次打开不该"拥有"别人的经历；演示模式必须显式开启，
且不能携带伪造的使用次数与使用日期。
"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import engine  # noqa: E402


@pytest.fixture(autouse=True)
def _no_demo_env(monkeypatch):
    monkeypatch.delenv(engine.DEMO_SEED_ENV, raising=False)
    monkeypatch.setattr(engine, "save_state", lambda state: None)


def test_default_build_has_no_seed_nodes():
    state = engine.build_initial()
    assert state["nodes"] == []
    # 只有"待分类"这一枝是系统自己的
    assert [b["id"] for b in state["branches"]] == ["b_inbox"]


def test_default_build_profile_has_no_history():
    state = engine.build_initial()
    habits = state["profile"]["habits"]
    assert habits["collects"] == 0
    assert habits["used"] == 0
    assert habits["sunk"] == 0


def test_demo_seed_resets_personal_history(monkeypatch):
    monkeypatch.setenv(engine.DEMO_SEED_ENV, "1")
    state = engine.build_initial()
    assert len(state["nodes"]) >= 41, "演示模式应加载全部种子节点"
    for n in state["nodes"]:
        assert n.get("usedCount") == 0, f"{n['id']} 仍带使用次数"
        assert n.get("lastUsed") is None, f"{n['id']} 仍带使用日期"
        assert n.get("demo") is True, f"{n['id']} 未标记为示例"


def test_mark_demo_only_touches_seed_nodes():
    ids = engine._seed_node_ids()
    assert ids, "种子文件应能被读到（它们保留为 fixture）"
    seed_id = sorted(ids)[0]
    state = {"nodes": [{"id": seed_id, "mastery": 80, "usedCount": 6},
                       {"id": "n_real_user_node", "mastery": 0, "usedCount": 0}]}
    out = engine._mark_demo(state)
    by_id = {n["id"]: n for n in out["nodes"]}
    assert by_id[seed_id].get("demo") is True
    assert by_id[seed_id]["mastery"] == 80, "标记不能改掌握度"
    assert "demo" not in by_id["n_real_user_node"]
