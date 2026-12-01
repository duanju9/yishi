"""记忆体系的补漏测试：掌握度分层、认可/场景、艾宾浩斯复习、日历导出、内核对检索的影响。"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import engine  # noqa: E402


@pytest.fixture(autouse=True)
def no_persist(monkeypatch):
    """别把测试状态写进真实库。"""
    monkeypatch.setattr(engine, "save_state", lambda _s: None)


def make_state(mastery: int = 0) -> dict:
    return {
        "branches": [{"id": "b1", "name": "测试枝", "color": "#6fe3c4"}],
        "nodes": [{
            "id": "n1", "branch": "b1", "title": "半夜传通知四要素",
            "essence": "打哪个号、怎么说、没接通咋办、清单咋写",
            "keywords": ["通知", "值班"], "triggers": [],
            "mastery": mastery, "layer": engine.layer_of(mastery),
            "moves": [{"cid": "c_1", "t": "短信发出只代表通知了，对方没回就等于没接", "why": ""}],
            "sources": [{"url": "https://x/y?t=10", "up": "测试UP", "t": 10, "title": "t"}],
            "core": "多通道触达与超时升级", "transfers": ["系统故障告警", "急救呼叫分级"],
            "surface": "值班通知",
        }, {
            "id": "n2", "branch": "b1", "title": "调色先看示波器",
            "essence": "示波器是绝对标尺", "keywords": ["调色"], "triggers": [],
            "mastery": 80, "layer": "deep",
            "moves": [{"cid": "c_2", "t": "别信显示器", "why": ""}],
            "sources": [{"url": "https://x/z?t=5", "up": "测试UP", "t": 5, "title": "t"}],
        }],
        "events": [],
    }


# ---------------------------------------------------------------- 分层

def test_layer_thresholds():
    assert engine.layer_of(0) == "surface"
    assert engine.layer_of(49) == "surface"
    assert engine.layer_of(50) == "mid"
    assert engine.layer_of(67) == "mid"
    assert engine.layer_of(68) == "deep"


# ---------------------------------------------------------------- 认可 / 场景 / 复习排期

def test_practical_first_review_is_tomorrow():
    st = make_state()
    r = engine.set_commitment(st, "n1", agree="yes", scenario="公司值班", kind="practical")
    assert r["ok"]
    c = st["nodes"][0]["commitment"]
    assert c["kind"] == "practical"
    assert c["scenario"] == "公司值班"
    assert c["stage"] == 0
    assert c["due"] is not None, "实用型知识必须排第一次复习"


def test_curiosity_first_review_is_far_away():
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes", kind="curiosity")
    a = st["nodes"][0]["commitment"]["due"]
    st2 = make_state()
    engine.set_commitment(st2, "n1", agree="yes", kind="practical")
    b = st2["nodes"][0]["commitment"]["due"]
    assert a > b, "「想知道」的第一次复习应该排得更晚"


def test_disagree_means_no_review():
    st = make_state()
    engine.set_commitment(st, "n1", agree="no")
    c = st["nodes"][0]["commitment"]
    assert c["due"] is None
    assert c["done"] is True


def test_agree_records_confirmation_without_touching_mastery():
    """认可 = 认知确认，不是掌握（审计 P0-3 / #32）。

    旧用例名 `test_agree_adjusts_mastery_up_disagree_down`，断言"认可 +4 掌握度"，
    正是把 bug 锁成预期的写法。17 次认可就能把 0 抬到 68 并清空复习排期，
    而一次实践都没做过。
    """
    st = make_state(mastery=10)
    engine.set_commitment(st, "n1", agree="yes")
    node = st["nodes"][0]
    assert node["mastery"] == 10, "认可不得推进掌握度"
    assert node["confirm"]["count"] == 1
    assert node["confirm"]["yes"] == 1

    st2 = make_state(mastery=10)
    engine.set_commitment(st2, "n1", agree="no")
    assert st2["nodes"][0]["mastery"] == 5, "否认是负向证据，仍然扣分"
    assert st2["nodes"][0]["confirm"]["no"] == 1


def test_seventeen_agreements_do_not_make_a_node_mastered():
    """旧行为：17 次认可 → mastery=68、usedCount=0、复习排期被清空。"""
    st = make_state()
    for _ in range(17):
        engine.set_commitment(st, "n1", agree="yes")
    node = st["nodes"][0]
    assert node["mastery"] == 0, "没有一次实践，掌握度不得上涨"
    assert node.get("usedCount", 0) == 0
    assert node["confirm"]["count"] == 17
    assert node["commitment"]["due"] is not None, "仍然要排复习，不能判'内化'"


def test_practice_still_advances_mastery():
    """掌握度只能由实践证据推进：复习"记得"仍然加分。"""
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes")
    engine.review(st, "n1", remembered=True)
    assert st["nodes"][0]["mastery"] == 4


# ---------------------------------------------------------------- 复习反馈

def test_remember_moves_to_next_stage():
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes", kind="practical")
    before = st["nodes"][0]["mastery"]
    engine.review(st, "n1", remembered=True)
    c = st["nodes"][0]["commitment"]
    assert c["stage"] == 1
    assert st["nodes"][0]["mastery"] == before + 4


def test_forget_resets_to_stage_zero():
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes", kind="practical")
    engine.review(st, "n1", remembered=True)
    engine.review(st, "n1", remembered=True)
    engine.review(st, "n1", remembered=False)
    c = st["nodes"][0]["commitment"]
    assert c["stage"] == 0, "忘了必须回到起点"
    assert c["due"] is not None


def test_internalized_stops_reminding():
    st = make_state(mastery=66)
    engine.set_commitment(st, "n1", agree="yes")
    engine.review(st, "n1", remembered=True)      # 66+4 = 70 → 内化
    c = st["nodes"][0]["commitment"]
    assert st["nodes"][0]["mastery"] >= 68
    assert c["done"] is True and c["due"] is None


# ---------------------------------------------------------------- 到期清单

def test_due_reminders_only_returns_today_or_past():
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes")
    c = st["nodes"][0]["commitment"]
    c["due"] = engine.today()
    due = engine.due_reminders(st)
    assert [d["nodeId"] for d in due] == ["n1"]

    c["due"] = "2999-01-01"
    assert engine.due_reminders(st) == []


def test_due_reminders_skips_deep_nodes():
    st = make_state(mastery=80)
    st["nodes"][0]["commitment"] = {"agree": "yes", "kind": "practical",
                                    "due": engine.today(), "done": False}
    assert engine.due_reminders(st) == []


# ---------------------------------------------------------------- 日历

def test_calendar_has_event_for_active_review():
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes", scenario="公司值班")
    ics = engine.calendar_ics(st)
    assert "BEGIN:VCALENDAR" in ics
    assert ics.count("BEGIN:VEVENT") >= 1
    assert "公司值班" in ics or "\\n场景：" in ics


def test_calendar_empty_when_internalized():
    st = make_state(mastery=90)
    st["nodes"][0]["commitment"] = {"agree": "yes", "kind": "practical",
                                    "due": engine.today(), "done": False}
    assert st and "BEGIN:VEVENT" not in engine.calendar_ics(st)


# ---------------------------------------------------------------- 内核进索引

def test_index_matches_transfer_targets_across_domains():
    """问「系统故障告警」这种跨领域词，能命中内核/可迁移层里的节点。"""
    st = make_state()
    idx = engine.Index(st)
    hits = idx.score("系统故障了怎么通知客户")
    ids = [n["id"] for n, _ in hits[:3]]
    assert "n1" in ids, "内核/可迁移没有进入检索"


def test_index_ignores_inbox_branch():
    st = make_state()
    st["nodes"].append({"id": "n_inbox", "branch": "b_inbox", "title": "收件箱里的东西",
                        "moves": [], "keywords": [], "triggers": [], "essence": ""})
    idx = engine.Index(st)
    assert "n_inbox" not in [n["id"] for n in idx.nodes]


# ---------------------------------------------------------------- 补漏：重复表态与档位走完

def test_recommit_keeps_review_progress():
    """只想改场景时，不能把已有复习进度清零。"""
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes", kind="practical")
    engine.review(st, "n1", remembered=True)          # stage -> 1
    engine.set_commitment(st, "n1", agree="yes", kind="practical", scenario="公司值班")
    c = st["nodes"][0]["commitment"]
    assert c["stage"] == 1, "重复表态把复习进度清零了"
    assert c["scenario"] == "公司值班"


def test_recommit_after_kind_change_restarts():
    """换知识类型（实用↔想知道）要重新排期，不能沿用旧档位。"""
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes", kind="practical")
    engine.review(st, "n1", remembered=True)
    engine.set_commitment(st, "n1", agree="yes", kind="curiosity")
    assert st["nodes"][0]["commitment"]["stage"] == 0


def test_schedule_finished_is_not_reported_as_internalized():
    """档位走完但掌握度没到深层：不能谎称"内化"。"""
    st = make_state(mastery=0)
    engine.set_commitment(st, "n1", agree="yes", kind="curiosity")   # 3 档
    for _ in range(3):
        engine.review(st, "n1", remembered=True)
    c = st["nodes"][0]["commitment"]
    assert c["done"] is True
    assert c.get("stopReason") == "schedule-finished"
    assert st["nodes"][0]["mastery"] < 68


def test_internalized_has_its_own_reason():
    st = make_state(mastery=66)
    engine.set_commitment(st, "n1", agree="yes")
    engine.review(st, "n1", remembered=True)
    assert st["nodes"][0]["commitment"].get("stopReason") == "internalized"


# ---------------------------------------------------------------- 补漏：iCalendar 转义与折行

def test_ics_escapes_special_chars():
    st = make_state()
    st["nodes"][0]["title"] = "通知,流程;清单"
    engine.set_commitment(st, "n1", agree="yes", scenario="公司,值班")
    ics = engine.calendar_ics(st)
    assert "\\," in ics or "\\;" in ics, "逗号/分号没有转义"


def test_ics_lines_fold_within_75_octets():
    st = make_state()
    st["nodes"][0]["essence"] = "很长的要点" * 60
    engine.set_commitment(st, "n1", agree="yes")
    ics = engine.calendar_ics(st)
    for line in ics.split("\r\n"):
        assert len(line.encode("utf-8")) <= 76, f"有超长行：{line[:40]}"


def test_ics_has_no_relative_alarm_on_all_day_event():
    """全天事件不该带 -PT2H 的 VALARM（会在前一天 22:00 响）。"""
    st = make_state()
    engine.set_commitment(st, "n1", agree="yes")
    ics = engine.calendar_ics(st)
    assert "TRIGGER:-PT2H" not in ics
