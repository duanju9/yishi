"""意图召回测试：顺序、证据、变体、缺口。全部离线，喂 rows 不碰数据库。"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import intent  # noqa: E402
from pipeline import stratify  # noqa: E402


def row(kid, statement, rid="res_a", t=10.0, level=None, node="n1", uses=None):
    c = stratify.classify(statement)
    return {
        "id": kid, "statement": statement, "name": statement[:6], "keywords": [],
        "resource_id": rid, "t": t, "level": level or c["level"],
        "scene_tags": c["scene_tags"], "uses": uses or [], "node_id": node,
        "frame": "frames/ch00_00010.jpg", "seg_title": "章节", "res_title": "咖啡店拍照",
        "res_up": "UP", "res_url": "https://www.bilibili.com/video/BV1xx",
        "res_quality": 0.6, "mastery": "unknown",
    }


ROWS = [
    row("f1", "姿态放松时重心放在一条腿上，肩膀自然下沉", rid="res_f", node="nf", t=5.0),
    row("f2", "阴天要提亮曝光补偿，脸才不会发灰", rid="res_f", node="nf2", t=8.0),
    row("s1", "咖啡店拍照让人坐在窗边，重心放在一条腿上，手拿杯子", rid="res_s", node="ns", t=30.0,
        uses=["f1"]),
    row("s2", "咖啡店拍照要选靠窗的位置，用窗边的自然光打脸", rid="res_s", node="ns2", t=44.0,
        uses=["f2"]),
    row("d1", "地铁站拍照可以靠着柱子，一只手扶栏杆回头看镜头", rid="res_d", t=12.0),
]

VARIANTS = {"s1": [{"id": "v1", "kind": "near", "score": 0.51, "why": "同场景换说法",
                    "statement": "窗边坐着拍照时把重心放一条腿", "rid": "res_x", "t": 20.0}]}

STATE = {"nodes": [{"id": "nf", "mastery": 10}, {"id": "nf2", "mastery": 70},
                   {"id": "ns", "mastery": 5}, {"id": "ns2", "mastery": 5}]}


def test_parse_intent_tags():
    i = intent.parse_intent("明天下午去咖啡店拍人像，想要松弛自然的感觉")
    assert "咖啡店" in i["scenes"]
    assert "松弛" in i["styles"]
    assert "人像" in i["subjects"]


def test_foundation_comes_before_its_scenario():
    out = intent.recall_intent(STATE, "明天下午去咖啡店拍人像，想要松弛自然", ROWS, VARIANTS)
    kinds = [s["kind"] for s in out["steps"]]
    assert "scenario" in kinds
    first_scenario = kinds.index("scenario")
    assert "foundation" in kinds[:first_scenario], "通用层必须排在它支撑的特化之前"


def test_low_mastery_foundation_first_and_high_mastery_skipped():
    out = intent.recall_intent(STATE, "明天下午去咖啡店拍人像", ROWS, VARIANTS)
    f_ids = [s["id"] for s in out["steps"] if s["kind"] == "foundation"]
    assert "f1" in f_ids
    assert "f2" not in f_ids, "掌握度 70 的通用层不该再占一步"


def test_evidence_points_to_real_second():
    out = intent.recall_intent(STATE, "咖啡店拍照", ROWS, VARIANTS)
    s = out["steps"][-1]
    assert s["evidence"]["t"] > 0
    assert s["evidence"]["frame"].startswith("/media/res_")
    assert s["evidence"]["clip"].endswith("clip.mp4")
    assert "?t=" in s["evidence"]["bili"]


def test_variant_is_shown_not_merged():
    out = intent.recall_intent(STATE, "咖啡店拍照", ROWS, VARIANTS)
    step = next(s for s in out["steps"] if s["id"] == "s1")
    assert step["variants"] and step["variants"][0]["kind"] == "near"
    assert all(s["id"] != "v1" for s in out["steps"]), "变体不能变成主排序里的一步"


def test_gap_when_scenario_has_no_foundation_in_library():
    rows = [row("s9", "雪山拍照动作要大，张开手臂走在雪地里", rid="res_snow", t=3.0,
                uses=["f_missing"])]
    out = intent.recall_intent(STATE, "去雪山拍照", rows, {})
    assert out["gaps"], "缺通用层时必须显式说出来"
    assert any("通用层" in g["need"] for g in out["gaps"])


def test_no_scene_hit_still_returns_something_with_gap():
    out = intent.recall_intent(STATE, "怎么给猫拍证件照", ROWS, VARIANTS)
    assert out["steps"]
    assert any(g["need"] == "场景未命中" for g in out["gaps"])
