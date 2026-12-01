"""召回结果的来源标注（QA r2 #6）。

实测缺陷：一步召回里 `source.title` 取的是 `best_timestamp(node)` 的标题（视频 1），
而 `up` / `url` 取的是 claim 级来源（视频 2），同一条结果里两个视频混在一起。
前端 `app.js:389` 直接渲染这个 title，用户会看到"点开是 A 视频、标题写着 B 视频"。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import engine  # noqa: E402


def _state():
    return {
        "profile": {"name": "你", "habits": {}, "dimensions": [], "evalRounds": 0},
        "branches": [{"id": "b1", "name": "养鱼", "color": "#6FE3C4", "mastery": 0}],
        "nodes": [{
            "id": "n1", "branch": "b1", "title": "底沙植物古法养鱼", "essence": "底砂与植物",
            "keywords": ["底砂", "养鱼"], "triggers": ["底砂"], "mastery": 0, "layer": "surface",
            "sources": [{"title": "视频1 · P1 底沙植物古法养鱼",
                         "url": "https://www.bilibili.com/video/BV1Fs4y1i7qN?p=1&t=0",
                         "up": "UP1", "t": 0}],
            "moves": [{"t": "底砂要全部捞出换石板", "sources": [{
                "title": "视频2 · P1 底砂全扔", "url": "https://www.bilibili.com/video/BV1sDK1zqEQs?p=1&t=0",
                "up": "UP2", "t": 30, "q": 0.9}], "support": 1}],
        }],
        "links": [], "events": [],
    }


def test_recall_source_title_matches_url_provider():
    r = engine.recall(_state(), "底砂 扔掉")
    steps = [s for s in r.get("steps") or [] if s.get("source")]
    assert steps, "应当至少返回一步带来源的结果"
    src = steps[0]["source"]
    assert "视频2" in (src.get("title") or ""), f"title 应跟随 claim 级来源，实际：{src.get('title')}"
    assert "BV1sDK1zqEQs" in (src.get("url") or ""), "url 应当是 claim 级来源"
    assert src.get("up") == "UP2"


def test_legacy_source_without_title_falls_back_to_bv_not_wrong_video():
    """旧数据的 claim 来源没有 title：宁可显示 BV 号，也不能写另一个视频的标题。"""
    st = _state()
    st["nodes"][0]["moves"][0]["sources"][0].pop("title")
    r = engine.recall(st, "底砂 扔掉")
    src = [s for s in r["steps"] if s.get("source")][0]["source"]
    assert src["title"] == "BV1sDK1zqEQs · P1", f"实际：{src['title']}"
    assert "古法养鱼" not in src["title"], "不能张冠李戴成视频1的标题"
