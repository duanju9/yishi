"""把一条连续字幕切成有意义的章节：靠停顿、时长、话题漂移，而不是固定切片。"""

from __future__ import annotations

import re
from collections import Counter

STOP = set("""我们 你们 他们 这个 那个 一个 就是 然后 所以 因为 但是 如果 可以 什么 怎么 这样 那样
现在 时候 大家 今天 其实 就是 还是 已经 需要 应该 觉得 知道 没有 不是 这些 那些 一样 一点 非常
比如 这个 那个 先看 我们 来看 下面 上面 这里 那里""".split())

TITLE_HINTS = ("我们来看", "接下来", "首先", "第一", "第二", "第三", "叫做", "定义",
               "注意", "重点", "总结", "步骤", "方法", "为什么", "怎么", "什么")


def _bigrams(text: str) -> list[str]:
    s = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", text or "")
    return [s[i:i + 2] for i in range(len(s) - 1)]


def keywords(text: str, n: int = 6) -> list[str]:
    grams = [g for g in _bigrams(text) if g not in STOP and not g.isdigit()]
    return [g for g, _ in Counter(grams).most_common(n)]


def _novelty(chapter_grams: Counter, text: str) -> float:
    grams = [g for g in _bigrams(text) if g not in STOP]
    if not grams:
        return 0.0
    hit = sum(1 for g in grams if chapter_grams[g])
    return 1 - hit / len(grams)


def build(cues: list[dict], duration: float, max_len: float = 110.0) -> list[dict]:
    if not cues:
        return []
    chapters = []
    cur = {"cues": [cues[0]], "start": cues[0]["start"], "end": cues[0]["end"]}
    grams = Counter(g for g in _bigrams(cues[0]["text"]) if g not in STOP)

    for prev, c in zip(cues, cues[1:]):
        gap = c["start"] - prev["end"]
        span = c["end"] - cur["start"]
        nov = _novelty(grams, c["text"])
        turn = any(h in c["text"][:12] for h in TITLE_HINTS)
        cut = (gap >= 2.2 and span > 25) or span >= max_len or (nov > 0.82 and span > 20)
        if cut and len(cur["cues"]) >= 2:
            chapters.append(cur)
            cur = {"cues": [c], "start": c["start"], "end": c["end"]}
            grams = Counter(g for g in _bigrams(c["text"]) if g not in STOP)
        else:
            cur["cues"].append(c)
            cur["end"] = c["end"]
            grams.update(g for g in _bigrams(c["text"]) if g not in STOP)
        if turn and len(cur["cues"]) >= 4 and span > 30:
            pass
    chapters.append(cur)

    out = []
    for i, ch in enumerate(chapters):
        text = "".join(c["text"] for c in ch["cues"])
        title = _title(ch["cues"], text)
        out.append({
            "idx": i,
            "title": title,
            "start": round(ch["start"], 2),
            "end": round(ch["end"], 2),
            "text": text,
            "summary": _summary(ch["cues"]),
            "keywords": keywords(text),
            "cues": ch["cues"],
        })
    return out


def _title(cues: list[dict], text: str) -> str:
    # 1. 定义句：「分为 A 和 B」取右半
    for c in cues[:6]:
        t = c["text"]
        for sep in ("分为", "分成", "包括", "叫做", "指的是"):
            if sep in t:
                right = t.split(sep, 1)[1].strip("，。、 ")
                right = re.sub(r"[。，、；：].*$", "", right)
                if 4 <= len(right) <= 18:
                    return right
    # 2. 挑一句最像主题句的
    kws = keywords(text, 6)
    best, best_score = "", 0.0
    for c in cues:
        for s in re.split(r"(?<=[。？！?!])", c["text"]):
            s = s.strip("，。、 ")
            if not (6 <= len(s) <= 26):
                continue
            hits = sum(1 for k in kws if k in s)
            bonus = 1.2 if any(k in s for k in ("特点", "区别", "方法", "关键", "就是", "原理", "为什么")) else 0
            score = hits + bonus - abs(len(s) - 16) / 30
            if score > best_score:
                best, best_score = s, score
    if best:
        return _clip(best, 18)
    if len(kws) >= 2:
        return f"{kws[0]}{kws[1]}"[:16]
    return _clip(cues[0]["text"], 18)


def _clip(s: str, n: int = 20) -> str:
    s = re.sub(r"\s+", "", s).strip("，。、：:；;")
    return s if len(s) <= n else s[:n - 1] + "…"


def _summary(cues: list[dict], n: int = 96) -> str:
    blob = "".join(c["text"] for c in cues[:2]).strip()
    return blob if len(blob) <= n else blob[:n - 1] + "…"


def snap(chapters: list[dict], cuts: list[float], window: float = 1.8,
         min_len: float = 9.0) -> list[dict]:
    """把章节边界对到镜头切点上。

    语音停顿给出的边界只是「他开始说话」，画面可能还停在上一镜；
    对到最近的切点之后，章节的第一帧才是真正的画面起点。
    顺带合并过短的章节，避免出现 5 秒的碎片章。
    """
    if not chapters or not cuts:
        return chapters

    out = [dict(ch) for ch in chapters]
    for i in range(1, len(out)):
        start = out[i]["start"]
        near = [c for c in cuts if abs(c - start) <= window]
        if near:
            target = min(near, key=lambda c: abs(c - start))
            # 只往后挪一点点，别把上一章吃掉
            if out[i - 1]["end"] <= target < out[i].get("end", 1e9):
                out[i]["start"] = target
                out[i - 1]["end"] = target

    merged: list[dict] = []
    for ch in out:
        if merged and (ch["end"] - ch["start"]) < min_len:
            prev = merged[-1]
            prev["end"] = ch["end"]
            prev["cues"] = (prev.get("cues") or []) + (ch.get("cues") or [])
            continue
        merged.append(ch)
    if len(merged) >= 2 and (merged[-1]["end"] - merged[-1]["start"]) < min_len:
        last = merged.pop()
        merged[-1]["end"] = last["end"]
        merged[-1]["cues"] = (merged[-1].get("cues") or []) + (last.get("cues") or [])
    return merged
