"""冲突候选与成对判断（H6 实测缺陷的回归）。

两个坑都实测过：
1. 候选在执行写入后才按"节点来源 URL 含本片"排除，merged 节点被整批跳过 → old_pool 恒空。
2. 让模型一次性从 5×3 里找矛盾，返回空；同一对单独判却能正确判成冲突。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import run  # noqa: E402


# ---------------------------------------------------------------- 候选快照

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


# ---------------------------------------------------------------- 成对候选

def _pool(*texts):
    return [({"id": f"n{i}", "title": "旧节点"}, {"t": t, "sec": i})
            for i, t in enumerate(texts)]


def test_pairs_grouped_per_new_claim():
    news = [({"statement": "底砂要全部捞出"}, "n_new1"),
            ({"statement": "底砂能培养硝化细菌"}, "n_new2")]
    groups = run._conflict_pairs(news, _pool("推荐铺火山石底沙"))
    assert len(groups) == 2, "每条新 claim 一组，避免大批量漏判"
    assert groups[0][0] == [("底砂要全部捞出", "推荐铺火山石底沙")]
    assert groups[0][1][0][0][1] == "n_new1"


def test_pairs_dedupe_and_skip_blank():
    news = [({"statement": "同一句"}, "n1")]
    groups = run._conflict_pairs(news, _pool("旧说法", "旧说法", ""))
    pairs, index = groups[0]
    assert pairs == [("同一句", "旧说法")]
    assert len(index) == 1


def test_pairs_cap_news_and_olds():
    news = [({"statement": f"新{i}"}, f"n{i}") for i in range(10)]
    groups = run._conflict_pairs(news, _pool(*[f"旧{i}" for i in range(10)]), max_news=3, max_olds=2)
    assert len(groups) == 3
    assert all(len(pairs) == 2 for pairs, _ in groups)


def test_pairs_empty_when_no_old_knowledge():
    news = [({"statement": "新说法"}, "n1")]
    assert run._conflict_pairs(news, []) == []
