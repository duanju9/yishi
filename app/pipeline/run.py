"""一条视频从链接到知识节点的完整流水线。

    bili → 元数据 → 视频流 → 音轨 → ASR 字幕 → 章节 → 关键帧 → 知识单元 → 智慧树

每一步的真实状态都写进 SQLite，前端轮询即可看到进度。
"""

from __future__ import annotations

import hashlib
import json
import os
import traceback

from . import asr, bili, chapters as chap, extract, media
import store

ROOT = store.ROOT


def _dir(rid: str) -> str:
    d = os.path.join(store.RES_DIR, rid)
    os.makedirs(os.path.join(d, "frames"), exist_ok=True)
    return d


def _stage(rid: str, stage: str, progress: int) -> None:
    store.update_resource(rid, stage=stage, progress=progress)


def _pick_frame(clip: str, rid: str, idx: int, t: float, cuts: list[float]) -> str | None:
    """优先取章节内最近的画面切换点，否则取章节起点后 2 秒。"""
    cand = [c for c in cuts if abs(c - t) <= 12]
    at = min(cand, key=lambda c: abs(c - t)) if cand else t + 2.0
    name = f"frames/ch{idx:02d}_{int(at):05d}.jpg"
    dest = os.path.join(_dir(rid), name)
    r = media.frame_at(clip, at, dest, width=880)
    return name if r.get("ok") else None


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

    # 1. 字幕：优先平台 CC
    cues, tsource = [], None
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

    # 3. 画面：场景切点
    _stage(rid, "分析画面切点", 70)
    try:
        cuts = [c["t"] for c in media.scene_cuts(clip, threshold=0.32, max_seconds=dur)]
    except Exception:
        cuts = []

    # 4. 章节
    _stage(rid, "切分章节", 76)
    chs = chap.build(cues, dur)

    # 5. 关键帧 + 知识单元
    _stage(rid, "抽取关键帧", 82)
    total = max(1, len(chs))
    for i, ch in enumerate(chs):
        frame = _pick_frame(clip, rid, i, ch["start"], cuts)
        ch["frame"] = frame
        sid = store.add_segment(rid, ch["idx"], ch["title"], ch["start"], ch["end"],
                                ch["summary"], ch["text"], ch["keywords"], frame)
        ch["sid"] = sid
        for k in extract.extract(ch, limit=3):
            store.add_knowledge(rid, sid, k["name"], k["statement"], k["kind"], k["t"],
                                ch["keywords"][:4], [meta.get("tname") or ""], None)
        _stage(rid, "抽取关键帧", 82 + int((i + 1) / total * 12))

    # 6. 入树
    _stage(rid, "并入智慧树", 96)
    grafted = graft(rid, meta, chs, dur)

    store.update_resource(rid, status="done", stage="完成", progress=100,
                          chapters=len(chs), knowledge=sum(len(extract.extract(c)) for c in chs))
    store.log("ingest", f"《{res['title']}》P{page} 拆成 {len(chs)} 章，{grafted} 个知识点入树",
              {"resource": rid})
    with open(os.path.join(_dir(rid), "chapters.json"), "w", encoding="utf-8") as fh:
        json.dump([{k: v for k, v in c.items() if k != "cues"} for c in chs], fh,
                  ensure_ascii=False, indent=1)


def graft(rid: str, meta: dict, chs: list[dict], dur: float) -> int:
    """把章节写进树：能合并就合并，合并不了才新开一枝。"""
    import engine

    state = engine.load_state()
    idx = engine.Index(state)
    added = 0
    for ch in chs:
        text = ch["title"] + " " + ch["summary"] + " " + " ".join(ch["keywords"])
        branch, _ = engine.detect_branch(state, {"title": ch["title"], "desc": ch["summary"],
                                                 "tags": ch["keywords"]})
        best, best_score = None, 0.0
        for n, s in idx.score(text)[:4]:
            if s > best_score:
                best, best_score = n, s

        src = {
            "title": f"{meta.get('title', '')[:34]} · P{meta.get('page', 1)} {ch['title']}",
            "up": meta.get("up"),
            "url": f"{meta.get('url')}?p={meta.get('page', 1)}&t={int(ch['start'])}",
            "duration": int(ch["end"] - ch["start"]),
            "cover": meta.get("cover"),
            "ts": [],
        }
        if best and best_score >= 0.55:
            best.setdefault("sources", []).append(src)
            best.setdefault("moves", [])
            for k in store.knowledge_of(rid):
                if k.get("segment_id") == ch.get("sid") and len(best["moves"]) < 8:
                    best["moves"].append({"t": k["statement"], "why": "", "t_sec": k["t"]})
            node_id = best["id"]
        else:
            moves = [{"t": k["statement"], "why": "", "t_sec": k["t"]}
                     for k in store.knowledge_of(rid) if k.get("segment_id") == ch.get("sid")]
            node = {
                "id": "n_" + hashlib.md5(f"{rid}{ch['idx']}".encode()).hexdigest()[:8],
                "branch": branch,
                "title": ch["title"],
                "essence": ch["summary"],
                "keywords": ch["keywords"],
                "triggers": [ch["title"], f"{meta.get('title', '')[:12]} {ch['title']}"],
                "moves": moves or [{"t": ch["summary"], "why": ""}],
                "prereq": [],
                "mastery": 0,
                "usedCount": 0,
                "lastUsed": None,
                "layer": "surface",
                "sources": [src],
            }
            state["nodes"].append(node)
            node_id = node["id"]
            added += 1
        for k in store.knowledge_of(rid):
            if k.get("segment_id") == ch.get("sid") and not k.get("node_id"):
                store.set_node(k["id"], node_id)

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
    return added
