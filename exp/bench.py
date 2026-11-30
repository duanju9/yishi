"""实验用：四种抽帧策略的成本 / 准确率对照（同一模型、同一批样本）。

策略：
  U  uniform      —— 每 4 秒一帧（基线，覆盖有保证但贵）
  S  scene+dedup  —— 复用 app/pipeline/vision.probe 的切点 + 30 秒兜底，再按姿态描述子去重
  P  pose-gated   —— 本地 2fps 姿态检测判「有完整主体」，与上一张姿态差 >= tau 才送
  R  pose-occ     —— 推荐方案：按「主体出现段」取证据（每次出现最多 2 张）+ 30 秒兜底

记录：送图张数、prompt tokens、费用、延迟、证据覆盖（由 labels.json 人工标注评测）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pose  # noqa: E402
from app.pipeline import media, vision  # noqa: E402
import vlm  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "bench")
RES = os.path.join(os.path.dirname(ROOT), "data", "resources")

PRICE_IN = 0.15 / 1_000_000      # deepseek-flash 输入 cache-miss（off-peak, USD/token）
PRICE_OUT = 0.60 / 1_000_000     # 输出（off-peak）
PRICE_IN_PEAK = 0.30 / 1_000_000


def clip_of(rid: str) -> str:
    return os.path.join(RES, rid, "clip.mp4")


def frame_at(rid: str, t: float, width: int = 640) -> str:
    d = os.path.join(ROOT, "frames", rid)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f"t{int(round(t)):05d}.jpg")
    if not os.path.exists(p):
        media.frame_at(clip_of(rid), t, p, width=width)
    return p


def subject(row: dict) -> bool:
    """完整主体：膝、踝关键点在画面内且检测可信（360p 上比 bbox 几何判据可靠）。

    主播特写里膝盖脚踝根本不可见，可见度会掉到 0.1 以下。
    """
    if not row.get("ok"):
        return False
    v = row["vis"]
    return (v[25] + v[26]) / 2 >= 0.30 and (v[27] + v[28]) / 2 >= 0.20


def motion_at(pb: dict, t: float) -> float:
    best = min(pb["motion"], key=lambda m: abs(m["t"] - t)) if pb.get("motion") else None
    return float(best["y"]) if best else 0.0


def segments(rows: list[dict], min_dur: float = 0.8) -> list[dict]:
    """连续「有完整主体」的采样点并成一次出现。"""
    segs, cur = [], None
    for r in rows:
        if subject(r):
            cur = {"start": r["t"], "end": r["t"]} if cur is None else \
                  {"start": cur["start"], "end": r["t"]}
        else:
            if cur and cur["end"] - cur["start"] >= min_dur:
                segs.append(cur)
            cur = None
    if cur and cur["end"] - cur["start"] >= min_dur:
        segs.append(cur)
    return segs


def strat_uniform(rows: list[dict], dur: float, every: float = 4.0) -> list[dict]:
    ts, t = [], every / 2
    while t < dur:
        ts.append(round(t, 2))
        t += every
    return [{"t": t, "why": "uniform"} for t in ts]


def _nearest(rows: list[dict], t: float, win: float = 1.0) -> dict | None:
    best, bd = None, 9.9
    for r in rows:
        if not r.get("ok"):
            continue
        d = abs(r["t"] - t)
        if d <= win and d < bd:
            best, bd = r, d
    return best


def strat_scene(rows: list[dict], pb: dict) -> list[dict]:
    cuts = [c["t"] for c in pb["cuts"]]
    anchors, t = [], 15.0
    while t < pb["duration"]:
        anchors.append(round(t, 2))
        t += 30.0
    cand = sorted({round(c, 2) for c in cuts + anchors})
    kept, last = [], None
    for t in cand:
        r = _nearest(rows, t)
        if r and last is not None and pose.dist(last, r) < 0.10:
            continue
        kept.append({"t": round(t, 2), "why": "scene"})
        if r:
            last = r
    return kept


def strat_pose(rows: list[dict], pb: dict, tau: float = 0.22,
               refresh: float = 10.0, min_gap: float = 1.5) -> list[dict]:
    """轻量姿态门控：有完整主体才考虑送图；与上一张姿态差 >= tau 才送；
    同一姿势超过 refresh 秒补一张。"""
    kept, last, last_t = [], None, -99.0
    for r in rows:
        if not subject(r):
            continue
        if last is not None:
            d = pose.dist(last, r)
            if d < tau and r["t"] - last_t < refresh:
                continue
        if kept and r["t"] - kept[-1]["t"] < min_gap:
            continue
        why = "first_subject"
        if last is not None:
            why = "hold_refresh" if pose.dist(last, r) < tau else "pose_change"
        kept.append({"t": r["t"], "why": why})
        last, last_t = r, r["t"]
    return kept


def strat_occ(rows: list[dict], pb: dict, per_seg: int = 2, every: float = 8.0,
              floor: float = 30.0) -> list[dict]:
    """推荐方案 R：按「主体出现段」取证据，而不是按姿势去重。

    1) 连续有完整主体的采样点并成一段（一次出现）；
    2) 每段取开头 0.8s 与中段各一张（per_seg 张封顶）——同一种姿势出现两次，
       仍然保留两条时间戳（回跳定位不丢）；
    3) 兜底：每 floor 秒检查一次，若 6 秒内没有已选帧，补一张。
    """
    kept: list[dict] = []
    for s in segments(rows):
        picks = [round(s["start"] + 0.8, 2)]
        if s["end"] - s["start"] > every:
            picks.append(round((s["start"] + s["end"]) / 2, 2))
        for t in picks[:per_seg]:
            if kept and t - kept[-1]["t"] < 1.5:
                continue
            kept.append({"t": t, "why": f"occ {s['start']:.0f}-{s['end']:.0f}s"})
    t = floor / 2
    while t < pb["duration"]:
        if not any(abs(t - k["t"]) <= 6.0 for k in kept):
            kept.append({"t": round(t, 2), "why": "floor"})
        t += floor
    kept.sort(key=lambda k: k["t"])
    return kept


def strat_union(rows: list[dict], pb: dict) -> list[dict]:
    """推荐方案 R2：姿态出现段 ∪ 镜头切点 ∪ 30 秒兜底，按时间合并去重。

    姿态负责「有人的地方」，切点负责「画面换了但可能没检测到人」，兜底负责「长静头」。
    """
    a = strat_occ(rows, pb)
    b = strat_scene(rows, pb)
    merged = sorted(a + b, key=lambda k: k["t"])
    kept: list[dict] = []
    for k in merged:
        if kept and abs(k["t"] - kept[-1]["t"]) < 3.0:
            continue
        kept.append(k)
    return kept


def gate_one(rid: str, c: dict) -> dict:
    p = frame_at(rid, c["t"])
    r = vlm.call("gate", vlm.GATE_PROMPT, [p])
    j = vlm.parse_json(r.get("text", ""))
    u = r.get("usage") or {}
    return {"t": c["t"], "why": c["why"], "frame": p,
            "subject": bool(j.get("subject")), "full_body": bool(j.get("full_body")),
            "static": bool(j.get("static")), "desc": j.get("desc", ""),
            "ptok": u.get("prompt_tokens", 0), "ctok": u.get("completion_tokens", 0),
            "latency": r.get("latency", 0), "text": r.get("text", ""),
            "error": r.get("error")}


def run_strategy(rid: str, name: str, cands: list[dict], workers: int = 8) -> dict:
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        gated = list(ex.map(lambda c: gate_one(rid, c), cands))
    wall = time.time() - t0
    ptok = sum(g["ptok"] for g in gated)
    ctok = sum(g["ctok"] for g in gated)
    lat = sorted(g["latency"] for g in gated if g["latency"])
    return {
        "strategy": name, "images": len(gated),
        "prompt_tokens": ptok, "completion_tokens": ctok,
        "cost_usd": round(ptok * PRICE_IN + ctok * PRICE_OUT, 6),
        "cost_usd_peak": round(ptok * PRICE_IN_PEAK + ctok * PRICE_OUT * 2, 6),
        "wall_seconds": round(wall, 1),
        "latency_p50": round(lat[len(lat) // 2], 2) if lat else 0,
        "latency_p95": round(lat[int(len(lat) * 0.95) - 1], 2) if lat else 0,
        "frames": gated,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rids", nargs="+", required=True)
    ap.add_argument("--fps", type=float, default=2.0)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "pose_scans"), exist_ok=True)
    all_res = {}
    for rid in a.rids:
        clip = clip_of(rid)
        pb = vision.probe(clip)
        scan_path = os.path.join(ROOT, "pose_scans", f"{rid}.json")
        if os.path.exists(scan_path):
            with open(scan_path, encoding="utf-8") as fh:
                rows = json.load(fh)
        else:
            t0 = time.time()
            rows = pose.scan(clip, a.fps, 0, pb["duration"], scan_path)
            print(f"{rid} pose scan {len(rows)} in {time.time()-t0:.1f}s", flush=True)
        cands = {"U": strat_uniform(rows, pb["duration"]),
                 "U8": strat_uniform(rows, pb["duration"], 8.0),
                 "S": strat_scene(rows, pb),
                 "P": strat_pose(rows, pb),
                 "R": strat_occ(rows, pb),
                 "R2": strat_union(rows, pb)}
        res = {"rid": rid, "duration": pb["duration"], "pose_samples": len(rows),
               "subject_frames": sum(1 for r in rows if subject(r)),
               "segments": segments(rows), "strategies": {}}
        for name, cs in cands.items():
            r = run_strategy(rid, name, cs)
            res["strategies"][name] = r
            print(f"  {rid} {name}: {r['images']} imgs, {r['prompt_tokens']} tok, "
                  f"${r['cost_usd']:.5f}, {r['wall_seconds']}s, p50 {r['latency_p50']}s",
                  flush=True)
        all_res[rid] = res
        with open(os.path.join(OUT, f"{rid}.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(all_res, fh, ensure_ascii=False, indent=1)
    print("done")


if __name__ == "__main__":
    main()
