"""分层与变体判定的测试：全部离线、确定性，不调用模型。

标注样本来自真实摄入的收藏夹视频（claim 原文见 STATEMENTS），期望层级由人工判定；
若规则改动导致一致率跌破 80%，这里会红。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import stratify  # noqa: E402

# (claim 原文, 人工判定的层级)
LABELED = [
    ("机位越低越容易拍出大长腿，但脸会显大", "foundation"),
    ("阴天要提亮曝光补偿，脸才不会发灰", "foundation"),
    ("构图不要把人放在正中间，留白要留在视线方向", "foundation"),
    ("手不知道放哪时，让手肘弯曲搭在腰上会自然很多", "foundation"),
    ("光线的方向决定脸的立体感，侧光比正面光更显轮廓", "foundation"),
    ("蹲姿拍照时一条腿伸向镜头，另一条腿收起来显腿长", "scenario"),
    ("地铁站拍照可以靠着柱子，一只手扶栏杆回头看镜头", "scenario"),
    ("雪山拍照动作要大，张开手臂走在雪地里最有故事感", "scenario"),
    ("咖啡店拍照让人坐在窗边，手拿杯子挡住半张脸", "scenario"),
    ("在花树下拍照记得仰头看花，让花瓣落在肩上", "scenario"),
    ("吃饭拍照把手机放在桌面上，用杯子当前景", "scenario"),
    ("比心动作要放在脸旁边，不要挡住眼睛", "scenario"),
]


def test_labeled_agreement_at_least_80pct():
    hit = 0
    misses = []
    for text, want in LABELED:
        got = stratify.classify(text)["level"]
        if got == want:
            hit += 1
        else:
            misses.append((text, want, got))
    rate = hit / len(LABELED)
    assert rate >= 0.8, f"一致率 {rate:.2f} 低于 80%，误判：{misses}"


def test_classify_is_explainable():
    c = stratify.classify("蹲姿拍照时一条腿伸向镜头")
    assert c["level"] == "scenario"
    assert "蹲姿" in c["scene_tags"]
    assert c["why"]
    assert 0 < c["confidence"] <= 1


def test_no_scene_means_foundation():
    c = stratify.classify("动作走向越往上，对表现力要求越高")
    assert c["level"] == "foundation"


def test_pair_kind_same_near_different():
    a = "站姿拍照时把重心放到一条腿上，另一条腿微微向前"
    same = "站姿拍照时把重心放在一条腿上，另一条腿微微往前"
    near = "蹲姿拍照时把重心放到一条腿上，另一条腿伸向镜头"
    far = "阴天要提亮曝光补偿，脸才不会发灰"
    k1, s1, _ = stratify.pair_kind(a, same)
    k2, s2, _ = stratify.pair_kind(a, near)
    k3, s3, _ = stratify.pair_kind(a, far)
    assert k1 == "same" and s1 >= 0.72
    assert k2 == "near"
    assert k3 == "different"
    assert s1 > s2 > s3


def test_uses_picks_shared_scene_foundation():
    foundation = [{"id": "f1", "statement": "坐姿拍照时重心放在一条腿上更自然"},
                  {"id": "f2", "statement": "阴天要提亮曝光补偿"}]
    uses = stratify.uses_of("咖啡店坐姿拍照时重心放在一条腿上", foundation)
    assert uses and uses[0] == "f1"


def test_variant_link_is_idempotent(tmp_path, monkeypatch):
    import store

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "v.db"))
    monkeypatch.setattr(store, "DATA", str(tmp_path))
    r1 = store.create_resource({"title": "A", "bvid": "BV1", "url": "u1", "up": "up",
                                "duration": 30, "cover": ""}, 1)
    r2 = store.create_resource({"title": "B", "bvid": "BV2", "url": "u2", "up": "up",
                                "duration": 30, "cover": ""}, 1)
    s1 = store.add_segment(r1, 0, "章", 0.0, 30.0, "", "", [], None)
    s2 = store.add_segment(r2, 0, "章", 0.0, 30.0, "", "", [], None)
    store.add_knowledge(r1, s1, "站姿", "站姿拍照时把重心放到一条腿上", "method", 1.0, [], [], None)
    store.add_knowledge(r2, s2, "站姿", "站姿拍照的时候把重心放在一条腿上", "method", 1.0, [], [], None)
    a = stratify.link_variants()
    b = stratify.link_variants()
    assert a["pairs"] == b["pairs"] == 1
    assert len(store.variants_all(10)) == 1
