"""已上线功能的补漏测试：切分链路 + claim 归并 + 冲突判定 + 质量分。

每条都对应一个真实行为，不是凑数。
"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import chapters as chap  # noqa: E402
from pipeline import run  # noqa: E402


# ---------------------------------------------------------------- 章节切分

def _cues(pairs):
    return [{"start": a, "end": b, "text": t} for a, b, t in pairs]


def test_build_splits_on_long_pause():
    """长停顿处必须切开。"""
    cues = _cues([
        (0, 4, "先说第一件事关于通知的时机"),
        (4, 9, "通知的时机很重要要提前想清楚"),
        (9, 14, "提前想清楚才能不出事"),
        (20, 24, "现在说第二件事怎么写清单"),
        (24, 29, "清单要写清楚谁负责什么"),
        (29, 34, "负责人要具体到人"),
    ])
    chs = chap.build(cues, duration=40)
    assert len(chs) >= 2, "长停顿没有切章"


def test_build_respects_max_length():
    """超长章节必须被强制切开。"""
    cues = _cues([(i * 5, i * 5 + 4.5, f"第{i}段讲的是完全不同的话题{i}号") for i in range(30)])
    chs = chap.build(cues, duration=160, max_len=60)
    assert all(ch["end"] - ch["start"] <= 75 for ch in chs), "存在超长章节"


def test_build_keeps_all_cues():
    """切章不能丢字幕。"""
    cues = _cues([(i * 4, i * 4 + 3, f"内容{i}") for i in range(20)])
    chs = chap.build(cues, duration=90)
    total = sum(len(ch["cues"]) for ch in chs)
    assert total == 20


def test_demo_chapters_inserted_when_silent_and_moving():
    """没人说话但画面在动 → 独立成章。"""
    chs = [{"idx": 0, "title": "讲解", "start": 0.0, "end": 10.0},
           {"idx": 1, "title": "继续", "start": 22.0, "end": 40.0}]
    cues = _cues([(0, 10, "讲解内容"), (22, 30, "继续讲"), (30, 40, "接着讲")])
    pb = {"motion": [{"t": float(t), "y": 5.0} for t in range(0, 41)],
          "motion_p95": 8.0}
    out = run._demo_chapters(chs, pb, cues, min_gap=5.0)
    demos = [c for c in out if c.get("kind") == "demo"]
    assert len(demos) == 1, "空白且画面在动的段落没有成章"
    assert demos[0]["start"] == pytest.approx(10.0)
    assert demos[0]["end"] == pytest.approx(22.0)


def test_demo_chapters_skipped_when_picture_still():
    """没人说话、画面也静止 → 不该成章（那不是演示）。"""
    chs = [{"idx": 0, "title": "讲解", "start": 0.0, "end": 10.0},
           {"idx": 1, "title": "继续", "start": 22.0, "end": 40.0}]
    cues = _cues([(0, 10, "讲解"), (22, 30, "继续"), (30, 40, "接着")])
    pb = {"motion": [{"t": float(t), "y": 0.2} for t in range(0, 41)],
          "motion_p95": 8.0}
    out = run._demo_chapters(chs, pb, cues, min_gap=5.0)
    assert not [c for c in out if c.get("kind") == "demo"]


# ---------------------------------------------------------------- 关系判定

def test_relation_same_for_identical():
    assert run.relation("底砂难清理时可全部捞出", "底砂难清理时可全部捞出") == "same"


def test_relation_conflict_on_opposite_polarity():
    a = "镜头要离窗一点五米"
    b = "不要离窗一点五米"
    assert run.relation(a, b) == "conflict"


def test_relation_conflict_on_mutually_exclusive_numbers():
    assert run.relation("光圈开到 f/2.8 虚化背景", "光圈收到 f/8 保证景深") == "conflict"


def test_relation_unrelated_for_different_topics():
    assert run.relation("底砂难清理时可以捞出", "剪辑先搭结构再抠细节") == "unrelated"


def test_polarity_negation_not_counted_as_positive():
    """「不要」里的「要」不能被算成肯定。"""
    assert run._polarity("不要这么做") < 0
    assert run._polarity("要这么做") > 0


# ---------------------------------------------------------------- claim 归并

META = {"up": "测试UP", "title": "测试视频", "url": "https://x/y", "duration": 300,
        "cover": "", "pubdate": "2026-11-01"}
SRC = {"url": "https://x/y?t=10", "quality": 0.8, "title": "t"}


def test_claim_has_cid_and_single_source():
    m = run._claim({"statement": "一条断言", "t": 10.0}, META, SRC)
    assert m["cid"].startswith("c_")
    assert m["support"] == 1
    assert len(m["sources"]) == 1
    assert m["status"] == "ok"


def test_attach_adds_source_instead_of_new_claim():
    m = run._claim({"statement": "一条断言", "t": 10.0}, META, SRC)
    run._attach(m, META, {"url": "https://x/z?t=20", "quality": 0.9}, 20.0)
    assert m["support"] == 2
    assert len(m["sources"]) == 2
    assert m["q"] == pytest.approx(0.9), "合并后应取更高质量"


def test_attach_keeps_best_quality_attribution():
    m = run._claim({"statement": "断言", "t": 1.0}, META, {"url": "u", "quality": 0.3})
    run._attach(m, {"up": "更好的UP"}, {"url": "u2", "quality": 0.95}, 2.0)
    assert m["from"] == "更好的UP"


# ---------------------------------------------------------------- 质量分

def test_quality_monotonic_in_views():
    low = run.quality_of({"view": 1000, "pubdate": "2026-11-01"}, 3)
    high = run.quality_of({"view": 10_000_000, "pubdate": "2026-11-01"}, 3)
    assert high > low


def test_quality_monotonic_in_claim_density():
    thin = run.quality_of({"view": 100000, "pubdate": "2026-11-01"}, 1)
    dense = run.quality_of({"view": 100000, "pubdate": "2026-11-01"}, 8)
    assert dense > thin


def test_quality_decays_with_age():
    fresh = run.quality_of({"view": 100000, "pubdate": "2026-11-01"}, 3)
    old = run.quality_of({"view": 100000, "pubdate": "2020-01-01"}, 3)
    assert fresh > old


def test_demo_chapter_does_not_overlap_parent():
    """演示段要独占时间窗：父章被裁开，不能与演示段重叠。"""
    chs = [{"idx": 0, "title": "讲解", "start": 0.0, "end": 48.0}]
    cues = _cues([(0, 20, "讲解内容"), (40, 44, "中段两句"), (44, 48, "结尾两句话")])
    pb = {"motion": [{"t": float(t), "y": 6.0} for t in range(0, 49)],
          "motion_p95": 8.0}
    out = run._demo_chapters(chs, pb, cues, min_gap=5.0)
    demo = [c for c in out if c.get("kind") == "demo"]
    assert len(demo) == 1, out
    a, b = demo[0]["start"], demo[0]["end"]
    for c in out:
        if c.get("kind") == "demo":
            continue
        assert c["end"] <= a or c["start"] >= b, (
            f"章节 {c['start']}–{c['end']} 和演示段 {a}–{b} 重叠了")


def test_demo_chapter_keeps_total_coverage():
    """裁开父章后，时间轴仍然被完整覆盖，不留空洞。"""
    chs = [{"idx": 0, "title": "讲解", "start": 0.0, "end": 48.0}]
    cues = _cues([(0, 20, "讲解内容"), (40, 44, "中段"), (44, 48, "结尾")])
    pb = {"motion": [{"t": float(t), "y": 6.0} for t in range(0, 49)],
          "motion_p95": 8.0}
    out = run._demo_chapters(chs, pb, cues, min_gap=5.0)
    out = sorted(out, key=lambda c: c["start"])
    assert out[0]["start"] == pytest.approx(0.0)
    assert out[-1]["end"] == pytest.approx(48.0)
    for prev, cur in zip(out, out[1:]):
        assert prev["end"] == pytest.approx(cur["start"]), "时间轴出现空洞或重叠"
