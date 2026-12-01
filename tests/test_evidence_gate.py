"""证据闸门的回归测试（对应 docs/specs/evidence-gate.md）。

审计 P0-1：空引文曾经直接放行；A02：定位不到字幕时曾经返回章节起点冒充证据秒数；
P0-5：模型全批失败仍返回空成功，被标成 deepseek 结果。
"""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import llm  # noqa: E402
from pipeline import run  # noqa: E402


# ---------------------------------------------------------------- 引文闸门

def test_claim_without_quote_is_dropped():
    items = [{"statement": "月亮是奶酪做的", "quote": ""}]
    assert llm.clean_claims("相机曝光讲的是进光量", items) == []


def test_claim_with_foreign_quote_is_dropped():
    items = [{"statement": "月亮是奶酪做的", "quote": "这段字幕里没有这句话"}]
    assert llm.clean_claims("相机曝光讲的是进光量", items) == []


def test_claim_with_real_quote_survives():
    items = [{"statement": "曝光决定进光量", "quote": "相机曝光讲的是进光量"}]
    kept = llm.clean_claims("相机曝光讲的是进光量", items)
    assert len(kept) == 1
    assert kept[0]["quote"] == "相机曝光讲的是进光量"


# ---------------------------------------------------------------- 时间定位

def test_locate_returns_none_when_no_line_matches():
    chapter = {"start": 10.0, "cues": [{"text": "光圈优先是常用模式", "start": 12.5}]}
    assert run._locate(chapter, "月亮是奶酪做的") is None


def test_locate_returns_none_without_cues():
    assert run._locate({"start": 10.0, "cues": []}, "光圈优先") is None


def test_locate_returns_the_matching_line_time():
    chapter = {"start": 10.0, "cues": [{"text": "光圈优先是常用模式", "start": 12.5}]}
    assert run._locate(chapter, "光圈优先") == 12.5


# ---------------------------------------------------------------- 分析器身份

def test_analyze_full_raises_when_every_batch_fails(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(llm, "chat", boom)
    chapters = [{"idx": 0, "start": 0, "end": 10, "text": "光" * 200}]
    with pytest.raises(RuntimeError):
        llm.analyze_full({"title": "x"}, chapters)


def test_analyze_full_drops_claim_that_lost_its_quote(monkeypatch):
    payload = {
        "chapters": [{
            "idx": 0, "title": "曝光", "summary": "讲进光量",
            "knowledge": [{"name": "曝光", "statement": "月亮是奶酪做的", "kind": "method", "quote": ""}],
        }],
    }
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps(payload, ensure_ascii=False))
    chapters = [{"idx": 0, "start": 0, "end": 10, "text": "相机曝光讲的是进光量" * 6}]
    out = llm.analyze_full({"title": "x"}, chapters)
    assert out["stats"]["claims"] == 0
    assert out["stats"]["dropped"] == 1
    assert out["chapters"][0]["knowledge"] == []
