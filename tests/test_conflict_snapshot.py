"""冲突候选快照（H6 实测缺陷的回归）。

原实现：写完本片知识后，按"节点来源 URL 含本片"排除候选。
merged 节点会被挂上本片来源，于是整批被当成自己跳过，old_pool 恒为空，
跨视频的真实冲突一条都判不出来（实测 resources.conflicts=0）。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import run  # noqa: E402


def test_snapshot_keeps_moves_from_nodes_that_will_be_merged():
    state = {"nodes": [
        {"id": "a", "branch": "x", "moves": [{"t": "推荐铺火山石底沙", "sec": 29.13}]},
        {"id": "b", "branch": "x", "moves": [{"t": "底砂要全部捞出扔掉", "sec": 13.62}]},
    ]}
    pool = run._conflict_snapshot(state, "x")
    assert [m["t"] for _, m in pool] == ["推荐铺火山石底沙", "底砂要全部捞出扔掉"]


def test_snapshot_prefers_same_branch_then_others():
    state = {"nodes": [
        {"id": "a", "branch": "other", "moves": [{"t": "别的枝的说法", "sec": 1}]},
        {"id": "b", "branch": "x", "moves": [{"t": "同枝的说法", "sec": 2}]},
    ]}
    pool = run._conflict_snapshot(state, "x")
    assert [m["t"] for _, m in pool] == ["同枝的说法", "别的枝的说法"]


def test_snapshot_skips_moves_without_text():
    state = {"nodes": [{"id": "a", "branch": "x", "moves": [{"t": ""}, {"sec": 3}]}]}
    assert run._conflict_snapshot(state, "x") == []


def test_snapshot_respects_limit():
    moves = [{"t": f"说法{i}", "sec": i} for i in range(30)]
    state = {"nodes": [{"id": "a", "branch": "x", "moves": moves}]}
    assert len(run._conflict_snapshot(state, "x", limit=24)) == 24
