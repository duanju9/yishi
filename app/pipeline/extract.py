"""从章节字幕里抽出可以独立调用的知识单元。

没有大模型，规则版：按「可执行 / 有判断 / 有因果」的信号句打分，
保留原句和时间戳，所以每一条都能回到视频里的那一秒。
"""

from __future__ import annotations

import re
from collections import Counter

ACTION = ("要", "不要", "应该", "必须", "记住", "注意", "别", "先", "然后", "接着",
          "最好", "建议", "关键是", "其实", "重点是", "一定要", "记得", "第一步", "第二步")
DEFN = ("就是", "叫做", "是指", "指的是", "所谓", "定义为", "意味着")
CAUSE = ("因为", "所以", "导致", "原因", "结果", "如果", "只要", "一旦")
FILLER = ("三连", "点赞", "关注", "转发", "投币", "收藏", "白嫖", "免费", "评论区",
          "公众号", "加微信", "666", "谢啦", "本期", "视频开始")


def _split(text: str) -> list[str]:
    parts = re.split(r"(?<=[。？！?!；;])", text)
    return [p.strip(" ，、") for p in parts if p.strip(" ，、")]


def _score(s: str) -> float:
    if not (10 <= len(s) <= 70):
        return -1
    if any(f in s for f in FILLER):
        return -1
    score = 0.0
    if any(k in s for k in ACTION):
        score += 1.4
    if any(k in s for k in DEFN):
        score += 0.9
    if any(k in s for k in CAUSE):
        score += 0.5
    if re.search(r"\d", s):
        score += 0.5
    if s.endswith(("吗？", "吗?", "对不对")):
        score -= 0.8
    score += min(len(s), 40) / 100
    return score


def _kind(s: str) -> str:
    if any(k in s for k in DEFN):
        return "concept"
    if any(k in s for k in ACTION):
        return "method"
    if any(k in s for k in CAUSE):
        return "principle"
    return "point"


def _name(s: str) -> str:
    for sep in ("就是", "叫做", "是指", "指的是", "所谓"):
        if sep in s:
            left = s.split(sep)[0]
            if 3 <= len(left) <= 16:
                return left.strip("，。、 ")
    head = re.sub(r"^(那么|那|好|所以|其实|首先|然后|我们|你|大家)+", "", s)
    head = re.sub(r"[，。、；：].*$", "", head)
    return (head or s)[:16]


def _grams(s: str) -> set[str]:
    t = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", s)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def extract(chapter: dict, limit: int = 3) -> list[dict]:
    """一章 → 若干知识单元，带原句和起始时间。"""
    pool = []
    for cue in chapter.get("cues") or []:
        for s in _split(cue["text"]):
            sc = _score(s)
            if sc > 0:
                pool.append((sc, s, cue["start"]))
    pool.sort(key=lambda x: -x[0])

    picked, used = [], []
    for sc, s, t in pool:
        g = _grams(s)
        if any(len(g & u) / max(1, len(g)) > 0.6 for u in used):
            continue
        used.append(g)
        picked.append({"name": _name(s), "statement": s, "kind": _kind(s),
                       "t": round(t, 2), "score": round(sc, 2)})
        if len(picked) >= limit:
            break
    return picked


def topic_of(text: str) -> list[str]:
    grams = [g for g in re.findall(r"[\u4e00-\u9fa5]{2}", text or "")]
    return [g for g, _ in Counter(grams).most_common(6)]
