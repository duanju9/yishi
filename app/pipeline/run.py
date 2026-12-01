"""一条视频从链接到知识节点的完整流水线。

    bili → 元数据 → 视频流 → 音轨 → ASR 字幕 → 章节 → 关键帧 → 知识单元 → 智慧树

每一步的真实状态都写进 SQLite，前端轮询即可看到进度。
"""

from __future__ import annotations

import hashlib
import json
import os
import traceback

from . import asr, bili, chapters as chap, extract, llm, media
import store

ROOT = store.ROOT


def _locate(chapter: dict, statement: str) -> float | None:
    """把一句知识放回它最可能被说出来的那条字幕上，拿到真实秒数。

    找不到任何字面重合就返回 None：宁可这条不入库，也不拿章节起点冒充证据秒数。
    """
    def grams(s):
        t = "".join(c for c in s if c.isalnum())
        return {t[i:i + 2] for i in range(len(t) - 1)}
    target = grams(statement)
    best, best_t = None, chapter.get("start", 0.0)
    score = 0.0
    for cue in chapter.get("cues") or []:
        g = grams(cue.get("text", ""))
        if not g:
            continue
        s = len(g & target) / len(target or {1})
        if s > score:
            best, score, best_t = cue, s, cue.get("start", best_t)
    if best is None:
        return None
    return round(best_t, 2)


def _dir(rid: str) -> str:
    d = os.path.join(store.RES_DIR, rid)
    os.makedirs(os.path.join(d, "frames"), exist_ok=True)
    return d


def _stage(rid: str, stage: str, progress: int) -> None:
    store.update_resource(rid, stage=stage, progress=progress)


def _pick_frame(clip: str, rid: str, idx: int, t: float, cuts: list[float],
                chosen: dict | None = None) -> str | None:
    """优先用预分析挑出来的帧（切镜/画面突变），退回最近切点，再退回起点后 2 秒。"""
    at = None
    if chosen and chosen.get("t") is not None:
        at = float(chosen["t"])
    if at is None:
        cand = [c for c in cuts if abs(c - t) <= 12]
        at = min(cand, key=lambda c: abs(c - t)) if cand else t + 2.0
    name = f"frames/ch{idx:02d}_{int(at):05d}.jpg"
    dest = os.path.join(_dir(rid), name)
    r = media.frame_at(clip, at, dest, width=880)
    return name if r.get("ok") else None


def _demo_chapters(chs: list[dict], pb: dict, cues: list[dict],
                   min_gap: float = 5.0) -> list[dict]:
    """把「没人说话但画面在动」的空白段单独成章。

    教学视频里信息密度最高的往往是演示段：老师在操作，一句话不说。
    以前这些段落被并进相邻章节，等于把它们藏起来了。
    """
    if not chs or len(cues) < 3:
        return chs
    gaps = []
    for prev, cur in zip(cues, cues[1:]):
        gap = cur["start"] - prev["end"]
        if gap >= min_gap:
            gaps.append((round(prev["end"], 1), round(cur["start"], 1)))
    if not gaps:
        return chs

    motion = pb.get("motion") or []
    idle = max(0.8, (pb.get("motion_p95") or 1.0) * 0.25)
    out = list(chs)
    for a, b in gaps:
        vals = [m["y"] for m in motion if a <= m["t"] <= b]
        if not vals or sum(vals) / len(vals) < idle:
            continue  # 静止画面，不是演示
        # 演示段要独占自己的时间窗：把父章里和它重叠的部分裁掉，
        # 否则两个章节会在时间轴上重叠（章节 20–44 与演示 26–40 并存）。
        trimmed = []
        for ch in out:
            s0, e0 = ch["start"], ch["end"]
            if e0 <= a or s0 >= b:          # 完全不重叠
                trimmed.append(ch)
                continue
            if s0 < a:                      # 左半段
                left = dict(ch)
                left["end"] = a
                left["cues"] = [c for c in ch.get("cues") or [] if c["end"] <= a]
                trimmed.append(left)
            if e0 > b:                      # 右半段
                right = dict(ch)
                right["start"] = b
                right["cues"] = [c for c in ch.get("cues") or [] if c["start"] >= b]
                trimmed.append(right)
        out = trimmed
        out.append({
            "idx": -1, "kind": "demo",
            "title": "演示（无讲解）",
            "start": a, "end": b,
            "summary": "这一段没有讲解，但画面一直在变——多半是操作或演示。",
            "text": "", "keywords": [], "knowledge": [], "cues": [],
        })
    out.sort(key=lambda c: c["start"])
    for i, c in enumerate(out):
        c["idx"] = i
    return out


def process(rid: str, max_seconds: float = 420) -> None:
    try:
        _run(rid, max_seconds)
    except Exception as exc:
        store.update_resource(rid, status="error", stage="失败", error=f"{type(exc).__name__}: {exc}")
        store.log("error", f"处理失败：{exc}", {"resource": rid})
        traceback.print_exc()


def _run(rid: str, max_seconds: float) -> None:
    res = store.get_resource(rid)
    if not res:
        raise RuntimeError("资源不存在")
    meta = json.loads(res.get("meta") or "{}")
    bvid, cid, page = res["bvid"], res["cid"], res["page"]
    store.update_resource(rid, status="running", stage="读取视频信息", progress=4)
    clip = os.path.join(_dir(rid), "clip.mp4")
    wav = os.path.join(_dir(rid), "audio16k.wav")
    is_file = (meta or {}).get("source") == "file"

    cues, tsource = [], None
    if is_file:
        # 本地文件：不走 B 站字幕与 playurl，clip.mp4 就是上传的那份
        _stage(rid, "读取本地视频", 10)
        if not os.path.exists(clip) or os.path.getsize(clip) < 1024:
            raise RuntimeError("上传文件不存在或小于 1KB，可能没传完")
        probe = media.probe(clip)
        full = probe["duration"] or 0
        dur = min(full or max_seconds, max_seconds)
        store.update_resource(rid, has_video=1, duration=int(dur))
        if full and full > dur + 1:
            store.log("warn", f"本地视频 {full:.0f}s，本次只处理前 {dur:.0f}s（CPU 转写），"
                              f"后面可以再补", {"resource": rid})
    else:
        # 1. 字幕：优先平台 CC
        subs = bili.subtitles(bvid, cid)
        if subs.get("ok"):
            _stage(rid, "读取成片字幕", 10)
            item = subs["items"][0]
            try:
                cues = bili.fetch_subtitle_json(item["url"])
                tsource = "bilibili-cc:" + (item.get("lan") or "zh")
            except Exception:
                cues = []

        # 2. 视频流 + 音轨
        _stage(rid, "拉取视频流", 18)
        stream = bili.playurl(bvid, cid, qn=32)
        if not os.path.exists(clip) or os.path.getsize(clip) < 1024:
            media.grab(stream["url"], clip, max_seconds, headers=bili.STREAM_HEADERS)
        probe = media.probe(clip)
        dur = min(probe["duration"] or max_seconds, max_seconds)
        store.update_resource(rid, has_video=1, duration=int(dur))

        # 充电/付费视频的公开流常常只有一段试看，如实标出来，不假装读完整片
        reported = float(meta.get("part_duration") or meta.get("duration") or 0)
        if reported and dur < reported * 0.75 and abs(dur - max_seconds) > 5:
            store.log("warn", f"只拿到 {int(dur)} 秒公开片段（原片 {int(reported)} 秒），"
                              f"后面的内容无法访问", {"resource": rid})

    if not cues:
        _stage(rid, "抽取音轨", 26)
        if not os.path.exists(wav):
            media.to_wav(clip, wav)
        _stage(rid, "本地识别（SenseVoice）", 32)
        cues = asr.transcribe(wav, on_progress=lambda p: _stage(rid, "本地识别（SenseVoice）", 32 + int(p * 0.34)))
        tsource = "local-asr:sensevoice-small"
    if not cues:
        raise RuntimeError("没有拿到任何字幕，也识别不出语音内容")

    store.update_resource(rid, transcript_source=tsource)
    with open(os.path.join(_dir(rid), "transcript.json"), "w", encoding="utf-8") as fh:
        json.dump({"source": tsource, "cues": cues}, fh, ensure_ascii=False, indent=1)


    # 4. 章节
    _stage(rid, "切分章节", 76)
    chs = chap.build(cues, dur)

    # 4.2 视觉预分析：ffmpeg 量测全片（零 token），给每章挑有信息量的帧
    _stage(rid, "预分析画面", 78)
    clip_cuts: list[float] = []
    picked: dict[int, list[dict]] = {}
    vp = None
    try:
        from . import vision
        vp = vision.probe(clip)
        # 章节边界先对到镜头切点，再挑帧——否则每章第一帧可能还停在上一个画面
        chs = chap.snap(chs, [c["t"] for c in vp["cuts"]])
        # 没人说话但画面在动的地方，单独成章（演示段现在被并进相邻章了）
        chs = _demo_chapters(chs, vp, cues)
        vplan = vision.plan_with(vp, [{"title": c.get("title"), "start": c.get("start", 0.0),
                                       "end": c.get("end", dur)} for c in chs], budget=2)
        clip_cuts = [f["t"] for ch in vplan["chapters"] for f in ch["frames"]]
        for i, ch in enumerate(vplan["chapters"]):
            picked[i] = ch["frames"]
        with open(os.path.join(_dir(rid), "vision.json"), "w", encoding="utf-8") as fh:
            json.dump(vplan, fh, ensure_ascii=False)
        store.log("vision", f"预分析：量测 {vplan['frames_measured']} 帧，挑出 {vplan['picked_frames']} 帧"
                            f"（均匀抽帧需 {vplan['uniform_frames']} 张，省 {vplan['saving'] * 100:.0f}%）",
                  {"resource": rid})
    except Exception as exc:
        store.log("vision", f"视觉预分析不可用：{exc}", {"resource": rid})

    # 4.5 用 DeepSeek 理解内容：一次调用产出章节 + claim（含内核/层级）+ 体系主干
    #     不可用时退回规则抽取（不阻断流水线）
    llm_info = None
    llm_ok = False
    if llm.available():
        _stage(rid, "DeepSeek 理解内容", 78)
        try:
            llm_info = llm.analyze_full(meta, chs)
            st = (llm_info or {}).get("stats") or {}
            if st:
                store.log("understand",
                          f"理解：送 {st.get('sent', 0)} 章，跳过 {st.get('skipped', 0)} 章，"
                          f"得 {st.get('claims', 0)} 条 claim，丢弃 {st.get('dropped', 0)} 条编造",
                          {"resource": rid})
        except Exception as exc:
            llm_info = None
            store.log("warn", f"DeepSeek 理解失败，回退规则抽取：{exc}", {"resource": rid})
        if llm_info:
            for ch in chs:
                got = (llm_info.get("chapters") or {}).get(ch["idx"])
                if not got:
                    continue
                if got.get("title"):
                    ch["title"] = str(got["title"])[:18]
                if got.get("summary"):
                    ch["summary"] = str(got["summary"])[:80]
                items = []
                for k in (got.get("knowledge") or [])[:3]:
                    stmt = str(k.get("statement") or "").strip()
                    if not stmt:
                        continue
                    t = _locate(ch, stmt)
                    if t is None:
                        continue      # 字幕里找不到对应句子：证据不足，不入库
                    items.append({"name": str(k.get("name") or stmt[:10])[:14],
                                  "statement": stmt[:80],
                                  "kind": k.get("kind") if k.get("kind") in
                                  ("concept", "method", "principle", "point") else "point",
                                  "t": t,
                                  # 同一次理解产出的结构标注，随 claim 一起带走
                                  "core": k.get("core") or "",
                                  "level": k.get("level") or "",
                                  "scene": k.get("scene") or ""})
                ch["knowledge"] = items
            if llm_info.get("overview"):
                store.update_resource(rid, overview=llm_info["overview"],
                                      tags=json.dumps(llm_info.get("tags") or [], ensure_ascii=False))
            label = analyzer_label(llm_info)
            store.update_resource(rid, analyzer=label)
            if label == "deepseek":
                store.log("llm", f"DeepSeek 完成理解：{len(llm_info.get('chapters') or {})} 章",
                          {"resource": rid})
            else:
                # 模型没产出任何章节理解（例如全部章节过短被跳过）：不能标成模型结果
                store.log("warn", "模型未产出任何章节理解，按规则抽取记录", {"resource": rid})
            llm_ok = label == "deepseek"

    if not llm_ok:
        # 模型不可用或调用失败：如实标成规则抽取，不冒充分析器结果
        store.update_resource(rid, analyzer="rules")

    # 5. 关键帧 + 知识单元
    _stage(rid, "抽取关键帧", 82)
    total = max(1, len(chs))
    for i, ch in enumerate(chs):
        frame = _pick_frame(clip, rid, i, ch["start"], clip_cuts, (picked.get(i) or [None])[0])
        ch["frame"] = frame
        sb = None
        if vp is not None:
            try:
                from . import vision
                name = f"frames/sb_{ch['idx']:02d}.jpg"
                r = vision.storyboard(clip, vp, ch["start"], ch["end"], max_frames=6,
                                      dest=os.path.join(_dir(rid), name))
                if r.get("ok"):
                    sb = name
            except Exception:
                sb = None
        sid = store.add_segment(rid, ch["idx"], ch["title"], ch["start"], ch["end"],
                                ch["summary"], ch["text"], ch["keywords"], frame, sb)
        ch["sid"] = sid
        if ch.get("kind") == "demo":
            items = []          # 演示段没有台词，不硬抽知识
        else:
            items = ch.get("knowledge") or extract.extract(ch, limit=3)
        for k in items:
            store.add_knowledge(rid, sid, k["name"], k["statement"], k["kind"], k["t"],
                                ch["keywords"][:4], [meta.get("tname") or ""], None)
        _stage(rid, "抽取关键帧", 82 + int((i + 1) / total * 12))

    # 6. 入树
    _stage(rid, "并入智慧树", 96)
    grafted = graft(rid, meta, chs, dur, overview=(llm_info or {}).get("overview", ""),
                    tags=(llm_info or {}).get("tags") or [],
                    system=(llm_info or {}).get("system") or {})

    # 7. 通用层 / 特化场景 + 变体（规则，不调用模型；失败不影响摄入）
    try:
        from . import stratify
        stratify.apply(rid)
        stratify.link_variants()
        store.log("stratify", "已标注通用层/特化场景并重建变体关系", {"resource": rid})
    except Exception as exc:  # noqa: BLE001
        store.log("error", f"分层失败（不阻断）：{type(exc).__name__}: {exc}",
                  {"resource": rid})

    store.update_resource(rid, status="done", stage="完成", progress=100,
                          chapters=len(chs),
                          knowledge=len(store.knowledge_of(rid)),
                          added=grafted["added"], merged=grafted["merged"],
                          conflicts=grafted["conflicts"],
                          quality=quality_of(meta, len(store.knowledge_of(rid))))
    store.log("ingest", f"《{res['title']}》P{page} 拆成 {len(chs)} 章；"
                        f"新增 {grafted['added']} · 补充 {grafted['merged']} · "
                        f"冲突 {grafted['conflicts']}", {"resource": rid})
    with open(os.path.join(_dir(rid), "chapters.json"), "w", encoding="utf-8") as fh:
        json.dump([{k: v for k, v in c.items() if k != "cues"} for c in chs], fh,
                  ensure_ascii=False, indent=1)


PALETTE = ["#6FE3C4", "#F5B455", "#8FB7FF", "#FF8FA3", "#B69CFF",
           "#7FD1FF", "#9FE870", "#FFD36E", "#FFA07A", "#8CE0D6"]

# ───────────────────────────── 知识关系判定：相同 / 补充 / 冲突
_POS = ("要", "应该", "必须", "建议", "最好", "记得", "一定要", "需要")
_NEG = ("不要", "别", "避免", "千万别", "不能", "不必", "禁止", "慎用")
_APERTURE = __import__("re").compile(r"f/(\d+(?:\.\d+)?)", __import__("re").I)
_DIM = __import__("re").compile(r"(\d+(?:\.\d+)?)\s*(mm|cm|米|m|档|秒|分钟|小时|天|%|倍|ev)")


_SYN = {"沙": "砂", "公分": "厘米", "呎": "英尺", "ｆ": "f", "／": "/"}


def _grams(text: str) -> set[str]:
    t = text or ""
    for a, b in _SYN.items():
        t = t.replace(a, b)
    t = "".join(ch for ch in t if ch.isalnum())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _similar(a: str, b: str) -> float:
    ga, gb = _grams(a), _grams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def _polarity(text: str) -> int:
    t = text or ""
    neg = 0
    for k in _NEG:
        neg += t.count(k)
        t = t.replace(k, " ")
    pos = sum(t.count(k) for k in _POS)
    return -1 if neg > pos else (1 if pos > neg else 0)


def _numbers(text: str) -> set[tuple[str, float]]:
    out: set[tuple[str, float]] = set()
    for v in _APERTURE.findall(text or ""):
        out.add(("f", float(v)))
    for v, u in _DIM.findall(text or ""):
        if u == "米":
            u = "m"
        out.add((u, float(v)))
    return out


def relation(a: str, b: str) -> str:
    """same / complement / conflict / unrelated"""
    sim = _similar(a, b)
    if sim < 0.28:
        # 字面很不像，但如果是同一个可量化属性、取值互斥，仍然算冲突。
        # 例：「光圈开到 f/2.8 虚化背景」vs「光圈收到 f/8 保证景深」
        na, nb = _numbers(a), _numbers(b)
        if na and nb and _same_attribute(a, b, na, nb) and sim >= 0.10:
            for kind in {k for k, _ in na} & {k for k, _ in nb}:
                va = {v for k, v in na if k == kind}
                vb = {v for k, v in nb if k == kind}
                if va and vb and not (va & vb):
                    return "conflict"
        return "unrelated"
    pa, pb = _polarity(a), _polarity(b)
    if pa * pb < 0 and sim >= 0.35:
        return "conflict"
    na, nb = _numbers(a), _numbers(b)
    if sim >= 0.40 and na and nb:
        for kind in {k for k, _ in na} & {k for k, _ in nb}:
            va = {v for k, v in na if k == kind}
            vb = {v for k, v in nb if k == kind}
            if va and vb and not (va & vb):
                return "conflict"
    if sim >= 0.62:
        return "same"
    return "complement"


# 可量化属性各自的「明确信号词」：两边都出现，才认定在说同一个属性。
# 键必须与 _numbers() 返回的 kind 一致（f / mm / m / cm / 天 / 秒 …）
ATTR_WORDS = {
    "f": ("f/", "光圈", "光圈值"),
    "mm": ("mm", "毫米", "焦段", "焦距"),
    "m": ("米", "距离", "远", "近"),
    "cm": ("厘米", "公分"),
    "天": ("天", "日"), "小时": ("小时",), "分钟": ("分钟",), "秒": ("秒",),
    "ev": ("ev", "曝光补偿"),
    "iso": ("iso", "感光度"),
}


def _same_attribute(a: str, b: str, na: set, nb: set) -> bool:
    """两条陈述是不是在说同一个可量化属性。"""
    la, lb = (a or "").lower(), (b or "").lower()
    for kind in {k for k, _ in na} & {k for k, _ in nb}:
        words = ATTR_WORDS.get(kind, ())
        if any(w in la and w in lb for w in words):
            return True
    return False


def quality_of(meta: dict, claims: int) -> float:
    """来源质量分：传播 + 信息密度 + 新鲜度。只用来排序和默认倾向，不判对错。"""
    import math
    import time
    view = float(meta.get("view") or 0)
    v = min(1.0, math.log10(max(view, 1)) / 7.0)
    dur_min = max(0.5, float(meta.get("part_duration") or meta.get("duration") or 60) / 60.0)
    density = min(1.0, (claims / dur_min) / 2.5)
    raw_pub = meta.get("pubdate") or 0
    if isinstance(raw_pub, str) and not raw_pub.replace(".", "").isdigit():
        # 兼容 ISO 日期（本地文件、其它平台会这么给）
        try:
            pub = time.mktime(time.strptime(raw_pub[:10], "%Y-%m-%d"))
        except Exception:
            pub = 0.0
    else:
        pub = float(raw_pub or 0)
    if pub:
        years = max(0.0, (time.time() - pub) / 86400 / 365)
        fresh = 1.0 if years <= 1 else max(0.2, 1.0 - (years - 1) * 0.18)
    else:
        fresh = 0.6
    return round(0.42 * v + 0.38 * density + 0.20 * fresh, 2)


def _title_words(title: str, n: int = 4) -> list[str]:
    """从视频标题里取几个词当触发词，让「古法缸」这种口语说法也能命中。"""
    import re as _re
    from collections import Counter
    s = _re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", title or "")
    grams = [s[i:i + 2] for i in range(len(s) - 1)]
    stop = {"那么", "这个", "我们", "什么", "怎么", "一个", "如何", "可以", "教程", "视频"}
    return [g for g, _ in Counter([g for g in grams if g not in stop]).most_common(n)]


def ensure_branch(state: dict, name: str) -> str:
    """树上没有这个领域，就开一根新枝。"""
    name = (name or "").strip() or "其他"
    for b in state["branches"]:
        if b.get("name") == name:
            return b["id"]
    bid = "b_" + hashlib.md5(name.encode("utf-8")).hexdigest()[:6]
    used = {b.get("color") for b in state["branches"]}
    color = next((c for c in PALETTE if c not in used), PALETTE[0])
    state["branches"].append({
        "id": bid, "name": name[:8], "icon": "◈", "color": color,
        "desc": f"从视频里长出来的新枝：{name}", "mastery": 30, "tags": [name],
    })
    return bid


def _cid(text: str) -> str:
    return "c_" + hashlib.md5(text.encode("utf-8")).hexdigest()[:8]


def _claim(k: dict, meta: dict, src: dict, why: str = "", status: str = "ok") -> dict:
    """一条 claim：文本 + 支持它的所有来源。"""
    return {
        "cid": _cid(k["statement"]),
        "t": k["statement"],
        "why": why,
        "t_sec": k["t"],
        "from": meta.get("up") or "",
        "q": src["quality"],
        "status": status,
        "sources": [{"up": meta.get("up") or "", "url": src["url"], "t": k["t"],
                     "title": src.get("title") or "", "q": src["quality"]}],
        "support": 1,
    }


def _attach(move: dict, meta: dict, src: dict, t: float) -> None:
    """同一件事又出现了一次：只加来源，不新增 claim。"""
    move.setdefault("cid", _cid(move.get("t") or ""))
    srcs = move.setdefault("sources", [])
    srcs.append({"up": meta.get("up") or "", "url": src["url"], "t": t,
                 "title": src.get("title") or "", "q": src["quality"]})
    move["support"] = len(srcs)
    if src["quality"] > (move.get("q") or 0):
        move["q"] = src["quality"]
        move["from"] = meta.get("up") or ""


def _relations(claims: list[dict], pool: list[tuple]) -> dict:
    """每条 claim 在候选池里的最佳对手 + 关系判定。pool = [(node, move)]"""
    plan = []
    for k in claims:
        scored = sorted(((_similar(k["statement"], m["t"]), n, m) for n, m in pool),
                        key=lambda x: -x[0])
        plan.append((k, [s for s in scored if s[0] > 0.05][:1]))
    to_judge, idx = [], []
    for i, (k, tops) in enumerate(plan):
        for sim, n, m in tops:
            idx.append(i)
            to_judge.append((k["statement"], m["t"]))
    verdicts = llm.judge_pairs(to_judge[:8]) if (llm.available() and to_judge) else []
    vmap = {idx[i]: verdicts[i] for i in range(min(len(verdicts), len(idx)))}
    out = {}
    for i, (k, tops) in enumerate(plan):
        if tops:
            sim, node, move = tops[0]
            out[i] = (node, move, vmap.get(i) or {})
    return out


def _conflict_entry(k: dict, node: dict, move: dict, v: dict, meta: dict, src: dict) -> dict:
    return {"a": k["statement"], "aFrom": meta.get("up") or "", "aQuality": src["quality"],
            "aUrl": src["url"], "b": move.get("t"),
            "bFrom": move.get("from") or node.get("title") or "已有",
            "bQuality": move.get("q") or 0, "bNode": node["id"],
            "why": v.get("why") or "同一件事的两种说法"}


def analyzer_label(llm_info: dict | None) -> str:
    """这次摄取该记成哪个分析器。

    QA r2 F5：全部章节都短于 MIN_CHAPTER_CHARS 时，`analyze_full` 一个批次都没发，
    返回的是"空成功"；旧代码只要 llm_info 是真值就写 `analyzer=deepseek`，
    于是"模型从没被调用"也被标成模型结果。只有真的产出章节理解才算 deepseek。
    """
    return "deepseek" if (llm_info or {}).get("chapters") else "rules"


def _conflict_snapshot(state: dict, home: str, limit: int = 24) -> list[tuple]:
    """冲突候选快照：必须在写入本片知识之前取。

    2026-12-01 H6 实测的坑：原来在写完之后按"节点来源 URL 是否含本片"排除，
    merged 节点头上会挂上本片来源，于是**整批被当成自己跳过**，old_pool 为空，
    一条冲突都判不出来。改为提前取快照，不再看 URL。

    同枝优先，再补其它枝（跨枝碰撞本来就是产品要的能力），总数封顶。
    """
    moves = [(n, m) for n in state.get("nodes") or []
             for m in (n.get("moves") or []) if m.get("t")]
    same = [(n, m) for n, m in moves if n.get("branch") == home]
    other = [(n, m) for n, m in moves if n.get("branch") != home]
    return (same + other)[:limit]


def _conflict_pairs(new_claims: list[tuple[dict, str]], old_pool: list[tuple],
                    max_news: int = 6, max_olds: int = 6) -> list[tuple[list[tuple[str, str]], list[tuple]]]:
    """把"新 claim × 旧知识"铺成成对候选，按新 claim 分组。

    2026-12-01 实测：`find_conflicts` 让模型一次性从 5×3 里找矛盾，返回空；
    同一对句子单独判却能正确判成冲突（why：「一个扔掉底砂，一个推荐保留底砂」）。
    批越大越容易漏，所以每条新 claim 单独一组（≤6 对）判断。
    """
    groups = []
    for k, nid in new_claims[:max_news]:
        stmt = (k.get("statement") or "").strip()
        if not stmt:
            continue
        pairs, index = [], []
        seen: set[str] = set()
        for onode, omove in old_pool[:max_olds]:
            old = (omove.get("t") or "").strip()
            if not old or old in seen:
                continue
            seen.add(old)
            pairs.append((stmt, old))
            index.append(((k, nid), (onode, omove)))
        if pairs:
            groups.append((pairs, index))
    return groups


def graft(rid: str, meta: dict, chs: list[dict], dur: float,
          overview: str = "", tags: list[str] | None = None,
          system: dict | None = None) -> dict:
    """把章节写进树：能合并就合并，合并不了才新开一枝。"""
    import engine

    state = engine.load_state()
    idx = engine.Index(state)

    # 先定这条视频整体属于哪根枝，避免同一支视频被拆到四五个枝上
    all_kw = [k for ch in chs for k in (ch.get("keywords") or [])][:24]
    res_text = {"title": meta.get("title") or "",
                "desc": " ".join([overview or ""] + all_kw),
                "tags": list(tags or []) + all_kw}
    home, home_score = engine.detect_branch(state, res_text)
    if home == "b_inbox" or home_score < 0.3:
        from collections import Counter
        top_kw = [w for w, _ in Counter([k for k in all_kw if len(k) >= 2]).most_common(3)]
        cand = meta.get("tname") or (top_kw[0] if top_kw else "其他")
        if len(cand) < 2 or cand.isdigit():
            cand = "其他"
        home = ensure_branch(state, cand)

    added = 0
    merged = 0
    conflict_n = 0
    # 先取快照：下面的写入会给 merged 节点挂上本片来源，之后再取就取不到了
    conflict_pool = _conflict_snapshot(state, home)
    fresh_nodes: dict[str, dict] = {}
    new_claims: list[tuple[dict, str]] = []
    for ch in chs:
        text = ch["title"] + " " + ch["summary"] + " " + " ".join(ch["keywords"])
        branch = home
        best, best_score = None, 0.0
        for n, s in idx.score(text)[:4]:
            if s > best_score:
                best, best_score = n, s

        claims = [k for k in store.knowledge_of(rid) if k.get("segment_id") == ch.get("sid")]
        src = {
            "title": f"{meta.get('title', '')[:34]} · P{meta.get('page', 1)} {ch['title']}",
            "up": meta.get("up"),
            "url": f"{meta.get('url')}?p={meta.get('page', 1)}&t={int(ch['start'])}",
            "duration": int(ch["end"] - ch["start"]),
            "cover": meta.get("cover"),
            "quality": quality_of(meta, len(claims)),
            "ts": [],
        }
        if best and best_score >= 0.55:
            best.setdefault("sources", []).append(src)
            best.setdefault("moves", [])
            pool = [(n, m) for n in state["nodes"] if n.get("branch") == home and n is not best
                    for m in (n.get("moves") or []) if m.get("t")]
            rel = _relations(claims, pool + [(best, m) for m in best.get("moves") or []])
            for i, k in enumerate(claims):
                got = rel.get(i)
                if not got:
                    if len(best["moves"]) < 12:
                        best["moves"].append(_claim(k, meta, src))
                        merged += 1
                    continue
                node, move, v = got
                final = v.get("relation") or relation(k["statement"], move["t"])
                if final == "same":
                    _attach(move, meta, src, k["t"])
                    merged += 1
                elif final == "conflict":
                    conflict_n += 1
                    claim = _claim(k, meta, src, why=v.get("why") or "", status="conflict")
                    claim["conflictWith"] = [_cid(move.get("t") or "")]
                    if len(best["moves"]) < 12:
                        best["moves"].append(claim)
                    best.setdefault("conflicts", [])
                    if len(best["conflicts"]) < 6:
                        best["conflicts"].append(_conflict_entry(k, node, move, v, meta, src))
                elif len(best["moves"]) < 12:
                    best["moves"].append(_claim(k, meta, src))
                    merged += 1
            node_id = best["id"]
        else:
            # 新节点之前先跟同枝已有 claim 对一遍：
            # 已经说过的就不重复建 claim，只把来源挂上去（这才是压缩）
            pool = [(n, m) for n in state["nodes"] if n.get("branch") == home
                    for m in (n.get("moves") or []) if m.get("t")]
            rel = _relations(claims, pool)
            kept = []
            for i, k in enumerate(claims):
                got = rel.get(i)
                if not got:
                    kept.append(_claim(k, meta, src))
                    continue
                other, move, v = got
                final = v.get("relation") or relation(k["statement"], move["t"])
                if final == "same":
                    _attach(move, meta, src, k["t"])
                    merged += 1
                elif final == "conflict":
                    claim = _claim(k, meta, src, why=v.get("why") or "", status="conflict")
                    claim["conflictWith"] = [_cid(move.get("t") or "")]
                    kept.append(claim)
                    # 计数在下面的冲突记录处统一做，这里不重复 +1
                else:
                    kept.append(_claim(k, meta, src))
            if not kept and not any(m.get("status") == "conflict" for m in kept):
                # 这一章没有新知识，全部并进已有 claim 了
                continue
            node = {
                "id": "n_" + hashlib.md5(f"{rid}{ch['idx']}".encode()).hexdigest()[:8],
                "branch": branch,
                "title": ch["title"],
                "essence": ch["summary"],
                "keywords": list(dict.fromkeys(
                    (ch["keywords"] or []) + list(tags or []) +
                    [k for k in _title_words(meta.get("title") or "")]))[:10],
                "triggers": [ch["title"], f"{meta.get('title', '')[:12]} {ch['title']}"]
                            + [f"我想{kw}" for kw in (tags or [])[:2]],
                "moves": kept or [{"t": ch["summary"], "why": "", "from": meta.get("up") or ""}],
                "prereq": [],
                "mastery": 0,
                "usedCount": 0,
                "lastUsed": None,
                "layer": "surface",
                "sources": [src],
            }
            if system and system.get("trunks"):
                stmts = [k.get("statement") or "" for k in claims]
                node["system"] = str(system.get("name") or "")[:14]
                trunks = []
                for t in system["trunks"][:4]:
                    picked = [stmts[i - 1] for i in (t.get("claims") or [])
                              if isinstance(i, int) and 0 < i <= len(stmts)]
                    if picked:
                        trunks.append({"name": str(t.get("name") or "")[:12], "claims": picked})
                if trunks:
                    node["trunks"] = trunks
            state["nodes"].append(node)
            node_id = node["id"]
            added += 1
            for i, k in enumerate(claims):
                got = rel.get(i)
                if not got:
                    continue
                other, move, v = got
                final = v.get("relation") or relation(k["statement"], move["t"])
                if final == "conflict":
                    conflict_n += 1
                    node.setdefault("conflicts", [])
                    if len(node["conflicts"]) < 6:
                        node["conflicts"].append(_conflict_entry(k, other, move, v, meta, src))
        for k in claims:
            if not k.get("node_id"):
                store.set_node(k["id"], node_id)
            new_claims.append((k, node_id))

    # 全片冲突扫描：这条视频的所有新 claim 一次性对撞**本片写入前**的旧知识
    if llm.available() and new_claims:
        old_pool = conflict_pool
        if old_pool:
            groups = _conflict_pairs(new_claims, old_pool)
            byid = {n["id"]: n for n in state["nodes"]}
            for pairs, index in groups:
                verdicts = llm.judge_pairs(pairs)
                for ((k, nid), (onode, omove)), v in zip(index, verdicts):
                    if (v or {}).get("relation") != "conflict":
                        continue
                    target = byid.get(nid)
                    if not target:
                        continue
                    target.setdefault("conflicts", [])
                    if len(target["conflicts"]) >= 6:
                        continue
                    conflict_n += 1
                    target["conflicts"].append({
                        "a": k["statement"], "aFrom": meta.get("up") or "",
                        "aQuality": quality_of(meta, len(new_claims)),
                        "b": omove["t"], "bFrom": omove.get("from") or onode.get("title") or "已有",
                        "bQuality": omove.get("q") or 0, "bNode": onode["id"],
                        "why": v.get("why") or "同一件事的两种说法",
                    })

    # 新节点和旧知识的关系
    for n in state["nodes"]:
        if not n.get("sources"):
            continue
        if any(s.get("url", "").startswith(meta.get("url", "x")) for s in n["sources"]):
            for other, s in idx.score(n.get("title", ""))[:3]:
                if other["id"] != n["id"] and s > 0.42 and other.get("branch") != n.get("branch"):
                    state.setdefault("links", []).append({
                        "a": n["id"], "b": other["id"], "w": round(min(0.9, s), 2),
                        "why": "同一个动作在另一个领域里出现过",
                    })
                    break
    engine.save_state(state)
    return {"added": added, "merged": merged, "conflicts": conflict_n}
