"""理解层回归测试：预筛、引文校验、schema 容错。

对应 docs/UNDERSTANDING.md 的三条硬约束：
1. quote 必须逐字出现在字幕里（空引文同样丢弃），否则丢弃
2. statement 有长度上限
3. 太短的章节不送模型

注意：2026-12-01 审计 P0-1 之前，这里有一条 `test_clean_claims_allows_empty_quote`
把「空引文放行」当成了正确行为锁住；那正是假知识入库的闸门缺口，已按
docs/specs/evidence-gate.md 改为拒绝。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import llm  # noqa: E402


def test_prefilter_skips_short_chapters():
    chapters = [
        {"idx": 0, "text": "好" * 10},
        {"idx": 1, "text": "这一段有足够的内容可以送模型分析，讲的是鱼缸换水的具体步骤：先抽掉三分之一的水，再加入静置过的新水，注意水温要和缸里接近，最后补一点硝化细菌。"},
    ]
    send, skip = llm._prefilter(chapters)
    assert [c["idx"] for c in skip] == [0]
    assert [c["idx"] for c in send] == [1]


def test_clean_claims_drops_fabricated_quote():
    text = "难关前插存档点，死了半秒原地重来。"
    items = [
        {"statement": "难关前要插存档点", "kind": "method", "quote": "难关前插存档点"},
        {"statement": "编造的断言", "kind": "point", "quote": "这句话根本不在字幕里"},
    ]
    out = llm.clean_claims(text, items)
    assert len(out) == 1
    assert out[0]["statement"] == "难关前要插存档点"


def test_clean_claims_rejects_empty_quote():
    """空引文等于没有证据：不能入库（审计 P0-1）。"""
    out = llm.clean_claims("任意字幕", [{"statement": "一条断言", "quote": ""}])
    assert out == []


def test_clean_claims_caps_length_and_count():
    text = "内容" * 40
    items = [{"statement": "很长的断言" * 20, "quote": "内容"} for _ in range(5)]
    out = llm.clean_claims(text, items)
    assert len(out) == 3, "一章最多保留 3 条"
    assert all(len(x["statement"]) <= 60 for x in out)


def test_clean_claims_normalizes_kind_and_level():
    out = llm.clean_claims("字幕", [{"statement": "x", "kind": "胡写", "level": "乱写",
                                     "quote": "字幕"}])
    assert out[0]["kind"] == "point"
    assert out[0]["level"] == ""


def test_clean_claims_keeps_scenario_metadata():
    out = llm.clean_claims("湖边逆光要 f/8，别开太大", [{"statement": "湖边逆光要 f/8", "kind": "method",
                                                       "level": "scenario", "scene": "湖边逆光",
                                                       "core": "景深与主体分离", "quote": "湖边逆光要 f/8"}])
    assert out[0]["level"] == "scenario"
    assert out[0]["scene"] == "湖边逆光"
    assert out[0]["core"] == "景深与主体分离"
