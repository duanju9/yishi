"""通用层 / 特化场景分层 + 跨视频变体判定（纯规则，可离线测试）。

为什么要规则而不是模型：
  1) 每条视频摄入时都要跑，模型调用会让成本线性上升；
  2) 分层结果要能解释（每条都带 reason），否则用户不知道为什么这条被归成"通用"；
  3) 测试必须能离线跑（`pytest` 不联网）。

模型只做增量润色（v2.1），不在本模块里。
"""

from __future__ import annotations

import json
import re
import time

# ---------------------------------------------------------------- 场景词表

SCENES: dict[str, list[str]] = {
    "场地": ["咖啡店", "咖啡馆", "地铁", "街头", "公园", "海边", "雪山", "室内", "餐厅",
             "花树", "稻田", "小酒馆", "博物馆", "浴室", "超市", "车里", "天台", "楼道",
             "楼梯", "泳池", "雨天", "草坪", "鱼缸", "花墙", "大斜坡", "批发市场", "展馆",
             "吃饭", "一人食", "咖啡"],
    "光线": ["阴天", "逆光", "晴天", "雨天", "蓝调", "夜景", "顶光", "侧光", "窗边",
             "自然光", "室内光", "顺光", "硬光", "柔光", "光线"],
    "风格": ["松弛", "自然", "甜美", "复古", "清冷", "日系", "电影感", "氛围", "生活感",
             "高级", "御姐", "俏皮", "氧气", "治愈", "干净", "僵硬", "紧绷", "放松"],
    "姿态": ["站姿", "坐姿", "蹲姿", "回眸", "叉腰", "比心", "举手", "靠墙", "插兜",
             "弯腰", "仰头", "低头", "侧身", "半身", "全身", "走路", "转身"],
    "部位": ["手", "眼神", "眼睛", "腿", "头", "肩", "腰", "脸", "下巴", "脚"],
    "主体": ["人像", "静物", "食物", "美食", "情侣", "闺蜜", "自拍", "对镜", "团体",
             "单人", "女生", "男生", "儿童", "宠物"],
    "器材": ["手机", "长焦", "广角", "三脚架", "补光", "闪光灯", "反光板", "定焦"],
}

# 这些类别一旦出现，就说明这条 claim 被绑在具体场景上 → scenario
# 注意「器材」不算：很多人像 claim 会提到手机/长焦，那只是工具，不是场景。
_CONCRETE = ("场地", "姿态", "主体")

# 因果 / 规律词：只影响解释与置信度，不单独决定层级
_CAUSAL = ("因为", "所以", "原理", "本质", "规律", "取决于", "影响", "越", "一定",
           "必须", "其实", "反而", "而是", "需要", "才能", "否则")

_PUNCT = re.compile(r"[\s，。！？、；：,.!?;:\"'“”‘’（）()\[\]【】…—\-]+")

# 轻度同义归一：只收「同一个东西的不同说法」，不改语义方向
_SYN = {"拍摄": "拍", "拍照": "拍", "拍片": "拍", "摄影": "拍",
        "姿势": "姿势", "动作": "姿势", "摆姿": "姿势", "摆拍": "姿势",
        "人物": "人像", "妹子": "人像", "女生": "人像",
        "照片": "照片", "图片": "照片", "画面": "照片"}


def norm(text: str) -> str:
    s = (text or "").lower()
    for a, b in _SYN.items():
        s = s.replace(a, b)
    return _PUNCT.sub("", s)


_FILLER = ("对，", "对。", "嗯", "123", "啊对")
_LATIN = re.compile(r"[a-zA-Z]{3,}")


def looks_noisy(text: str) -> str:
    """ASR 在强背景音乐/多人现场时会把口令念成句子，这类 claim 不入知识层。

    只在**能明确判断**时返回原因，宁可漏判也不误杀正常短句。
    """
    s = text or ""
    zh = len(re.findall(r"[\u4e00-\u9fff]", s))
    if zh < 4:
        return "太短"
    if zh / max(1, len(s)) < 0.55:
        return "中英混杂"
    if sum(s.count(f) for f in _FILLER) >= 2:
        return "ASR 口令/复述"
    if "123" in s:
        return "ASR 数拍子"
    if _LATIN.search(s) and zh / max(1, len(s)) < 0.8:
        return "中英混杂"
    return ""


def bigrams(text: str) -> set[str]:
    s = norm(text)
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def scenes_of(text: str) -> list[dict]:
    """抽出所有场景标签（词表顺序，去重）。"""
    out, seen = [], set()
    for group, words in SCENES.items():
        for w in words:
            if w in (text or "") and w not in seen:
                seen.add(w)
                out.append({"group": group, "word": w})
    return out


def classify(text: str, context: str = "") -> dict:
    """把一条 claim 判成 foundation / scenario / noise，并给可解释的理由。

    `context`（章节标题 + 视频标题）只用来**补场景标签**，不改变层级判定：
    "趴在窗边看向镜头"这句话本身没写"咖啡店"，但视频标题写了，
    变体匹配和场景召回都需要这个标签。
    """
    nois = looks_noisy(text)
    if nois:
        return {"level": "noise", "scene_tags": sorted({t["word"] for t in scenes_of(text + context)}),
                "groups": [], "confidence": 0.1, "why": f"疑似 {nois}，不进知识层"}
    tags = scenes_of(text)
    ctx_tags = [t for t in scenes_of(context) if t["word"] not in {x["word"] for x in tags}]
    all_tags = tags + ctx_tags
    groups = {t["group"] for t in tags}
    concrete = [t for t in tags if t["group"] in _CONCRETE]
    causal = [w for w in _CAUSAL if w in (text or "")]

    if concrete:
        level = "scenario"
        why = "绑定了具体场景：" + "、".join(sorted({t["word"] for t in concrete}))[:40]
        conf = 0.9 if "场地" in groups else 0.8
    else:
        level = "foundation"
        why = ("讲的是跨场景的规律" if causal else "没有绑定任何具体场地/姿态/主体") \
            + (f"（含因果词：{causal[0]}）" if causal else "")
        conf = 0.7 if causal else 0.55

    return {"level": level, "scene_tags": sorted({t["word"] for t in all_tags}),
            "groups": sorted(groups), "confidence": round(conf, 2), "why": why}


def similarity(a: str, b: str) -> float:
    """字 bigram 的余弦相似度，0–1。"""
    x, y = bigrams(a), bigrams(b)
    if not x or not y:
        return 0.0
    inter = len(x & y)
    return round(inter / ((len(x) ** 0.5) * (len(y) ** 0.5)), 4)


def pair_kind(a: str, b: str, tags_a: list[str] | None = None,
              tags_b: list[str] | None = None) -> tuple[str, float, str]:
    """两条 claim 的关系：same / near / different，附分数与理由。

    纯字面相似度会把「站姿…」和「蹲姿…」判成 same（只差一个字），
    所以先用场景标签做硬约束：场地不同 → different；姿态不同 → 最多 near。
    `tags_a/tags_b` 传入库里存好的 scene_tags（含标题补全的上下文标签）时优先用它们。
    """
    sim = similarity(a, b)
    group_of = {w: g for g, ws in SCENES.items() for w in ws}
    ta = {w: group_of.get(w, "其他") for w in (tags_a if tags_a is not None else
                                               [t["word"] for t in scenes_of(a)])}
    tb = {w: group_of.get(w, "其他") for w in (tags_b if tags_b is not None else
                                               [t["word"] for t in scenes_of(b)])}
    shared = set(ta) & set(tb)
    place_a = {w for w, g in ta.items() if g == "场地"}
    place_b = {w for w, g in tb.items() if g == "场地"}
    pose_a = {w for w, g in ta.items() if g == "姿态"}
    pose_b = {w for w, g in tb.items() if g == "姿态"}
    if place_a and place_b and not (place_a & place_b):
        return "different", sim, "场景不同"
    if pose_a and pose_b and not (pose_a & pose_b):
        # 只差姿势（站姿 vs 蹲姿）：只有说法也接近时才算「近似变体」
        if sim >= 0.35:
            return "near", sim, "只差姿势"
        return "different", sim, "姿势不同，说法也不像"
    if sim >= 0.72:
        return "same", sim, "字面几乎一致"
    if place_a & place_b:
        # 同一个场地下的不同做法 = 同一个知识点的变体（说法可以差很远）
        return "near", round(0.2 + sim, 4), \
            f"同场景的不同做法（{'、'.join(sorted(place_a & place_b))}）"
    if (pose_a & pose_b) and sim >= 0.45:
        return "near", sim, "同一姿势的不同说法"
    if sim >= 0.55:
        return "near", sim, "说法相近"
    return "different", sim, "不像同一条知识"


def uses_of(scenario_text: str, foundations: list[dict], limit: int = 2) -> list[str]:
    """特化依赖哪些通用层：**必须有共享场景标签**，字面相近只用来排序。

    只按字面相似度连会连到"你有没有发现…"这种泛泛而谈的句子，
    那是噪声，不是地基。
    """
    ta = {t["word"]: t["group"] for t in scenes_of(scenario_text)}
    scored = []
    for f in foundations:
        fb = {t["word"]: t["group"] for t in scenes_of(f["statement"])}
        # 只认同「具体场景」的共享标签（场地/姿态/主体），风格词不算地基
        shared = {w for w in set(ta) & set(fb)
                  if ta[w] in ("场地", "姿态", "主体")}
        if not shared:
            continue
        sim = similarity(scenario_text, f["statement"])
        scored.append((len(shared) * 0.5 + sim, f["id"]))
    scored.sort(key=lambda x: -x[0])
    return [fid for _, fid in scored[:limit]]


# ---------------------------------------------------------------- 落库

def apply(rid: str) -> dict:
    """给一个资源的 claim 写 level / scene_tags / uses。幂等。"""
    import store  # 延迟导入，避免与 app 顶层的循环依赖

    rows = store.knowledge_of(rid)
    if not rows:
        return {"ok": True, "rid": rid, "updated": 0}
    res = store.get_resource(rid) or {}
    segs = {s["id"]: s for s in store.segments_of(rid)}
    graded = []
    for r in rows:
        seg = segs.get(r.get("segment_id")) or {}
        context = " ".join([res.get("title") or "", seg.get("title") or ""])
        c = classify(r["statement"] or r["name"] or "", context)
        graded.append((r, c))
    foundation = [{"id": r["id"], "statement": r["statement"]}
                  for r, c in graded if c["level"] == "foundation"]
    counts = {"foundation": 0, "scenario": 0, "noise": 0}
    for r, c in graded:
        uses = uses_of(r["statement"] or "", foundation) if c["level"] == "scenario" else []
        store.set_strata(r["id"], c["level"], c["scene_tags"], uses, c["confidence"])
        counts[c["level"]] = counts.get(c["level"], 0) + 1
    return {"ok": True, "rid": rid, "updated": len(graded), **counts}


def link_variants(max_per_claim: int = 2) -> dict:
    """全库两两判变体，幂等重建 claim_variants。噪声 claim 不参与。

    只保留每条 claim 最像的 `max_per_claim` 个对象：两两判定容易把
    "同场景的所有做法"连成一张网，保留最近邻才有信息量。
    """
    import store

    rows = [r for r in store.knowledge_all() if (r.get("level") or "") != "noise"]
    store.clear_variants()
    cand: list[tuple[float, str, str, str, str]] = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if a["resource_id"] == b["resource_id"]:
                continue                       # 同一条视频内部不判变体
            kind, sim, why = pair_kind(a["statement"] or "", b["statement"] or "",
                                        a.get("scene_tags") or [], b.get("scene_tags") or [])
            if kind == "different":
                continue
            cand.append((sim, a["id"], b["id"], kind, why))
    cand.sort(key=lambda x: -x[0])
    per: dict[str, int] = {}
    kept = 0
    for sim, aid, bid, kind, why in cand:
        if per.get(aid, 0) >= max_per_claim or per.get(bid, 0) >= max_per_claim:
            continue
        store.add_variant(aid, bid, kind, sim, why)
        per[aid] = per.get(aid, 0) + 1
        per[bid] = per.get(bid, 0) + 1
        kept += 1
    return {"ok": True, "pairs": kept, "claims": len(rows)}


if __name__ == "__main__":
    import sys
    for text in sys.argv[1:]:
        print(json.dumps(classify(text), ensure_ascii=False))
