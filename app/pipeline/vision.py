"""视频预分析：先用 ffmpeg 零成本量测全片，再挑真正有信息量的几帧。

灵感来自 video-watch-plus 的 probe/plan 思路：
ffmpeg 看全部帧（不花 token），模型只看被挑出来的几十帧。这里更进一步——
我们的理解模型是纯文本的（DeepSeek），所以「看」分成两条：
  1) 量测 → 挑帧（本文件，零 token）
  2) 挑出来的帧 → 本地 OCR / 关键帧给用户看；文字进模型

对外只有三个函数：
    probe(path)            量测全片，返回逐帧指标与切点
    keyframes(pb, s, e)    在 [s,e) 区间里挑有信息量的帧
    sheet(path, times, ..) 拼一张联系表（给人看，也给后续 OCR）
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile

from . import media

# 关键帧挑选的默认预算：一章最多几张
BUDGET = 3
MIN_GAP = 2.5


def _run(args: list[str], timeout: int = 600, cwd: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd)


def probe(path: str, scdet: float = 0.30, width: int = 320) -> dict:
    """逐帧量测：切点分数、冻结、亮度、帧间差异（运动）。

    一条 ffmpeg 命令跑完，不产生任何模型调用。
    注意：Windows 路径里的冒号会破坏 filter 参数，所以切到临时目录用相对文件名。
    """
    ff = media.ffmpeg()
    tmpdir = tempfile.mkdtemp(prefix="yishi-probe-")
    chain = (
        f"scale={width}:-2,"
        f"scdet=t={scdet},"
        "freezedetect=n=-60dB:d=2,"
        "tblend=all_mode=difference,"
        "signalstats,"
        "metadata=mode=print:file=analysis.txt"
    )
    _run([ff, "-v", "error", "-i", os.path.abspath(path), "-an", "-vf", chain, "-f", "null", "-"],
         cwd=tmpdir)
    txt = os.path.join(tmpdir, "analysis.txt")
    raw = ""
    if os.path.exists(txt):
        with open(txt, encoding="utf-8", errors="replace") as fh:
            raw = fh.read()

    frames = []
    cur: dict = {}
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("frame:"):
            if cur.get("t") is not None:
                frames.append(cur)
            cur = {}
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                cur["t"] = float(m.group(1))
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        try:
            cur[k] = float(v)
        except ValueError:
            cur[k] = v
    if cur.get("t") is not None:
        frames.append(cur)

    cuts, freeze, motion = [], [], []
    for f in frames:
        t = f.get("t")
        if t is None:
            continue
        sc = f.get("lavfi.scd.score") or 0.0
        if isinstance(sc, (int, float)) and sc >= scdet:
            cuts.append({"t": round(t, 2), "score": round(float(sc), 3)})
        yavg = f.get("lavfi.signalstats.YAVG")
        diff = f.get("lavfi.signalstats.YAVG")
        # tblend 之后 signalstats 统计的是差值画面：YAVG 就是平均帧间差异
        motion.append({"t": round(t, 2),
                       "y": round(float(diff), 2) if isinstance(diff, (int, float)) else 0.0,
                       "yavg": round(float(yavg), 1) if isinstance(yavg, (int, float)) else 0.0})
        st = f.get("lavfi.freezedetect.freeze_start")
        if isinstance(st, (int, float)):
            freeze.append(round(float(st), 2))

    dur = media.duration(path)

    # 切点太多没意义（镜头一动就触发）。只保留真正突变的：分数进入前 15%，且至少间隔 1.5 秒。
    cuts.sort(key=lambda c: -c["score"])
    keep_n = max(8, len(cuts) // 7)
    strong = []
    for c in cuts[:keep_n]:
        if all(abs(c["t"] - s["t"]) >= 1.5 for s in strong):
            strong.append(c)
    strong.sort(key=lambda c: c["t"])

    ys = sorted(m["y"] for m in motion)
    p95 = ys[int(len(ys) * 0.95)] if ys else 1.0
    return {
        "duration": round(dur, 2),
        "frames": len(frames),
        "cuts": strong[:120],
        "cut_count_raw": len(cuts),
        "freeze": sorted(set(freeze))[:40],
        "motion": motion[:4000],
        "motion_mean": round(sum(m["y"] for m in motion) / len(motion), 2) if motion else 0.0,
        "motion_p95": round(max(0.5, p95), 2),
    }


def _score_at(pb: dict, t: float, win: float = 1.0) -> tuple[float, str]:
    """某个时间点的信息量：切点分 + 附近帧间差异，都按本片分布归一化。"""
    cut = next((c for c in pb["cuts"] if abs(c["t"] - t) <= win), None)
    ms = [m["y"] for m in pb["motion"] if abs(m["t"] - t) <= win]
    mot = sum(ms) / len(ms) if ms else 0.0
    cut_norm = min(1.0, (cut["score"] if cut else 0.0) / 1.2)
    mot_norm = min(1.0, mot / max(0.5, pb.get("motion_p95") or 1.0))
    score = cut_norm * 0.5 + mot_norm * 0.5
    why = "切镜" if cut and cut_norm > 0.35 else ("画面变化大" if mot_norm > 0.6 else "内容变化")
    return score, why


def keyframes(pb: dict, start: float, end: float, budget: int = BUDGET) -> list[dict]:
    """在一个章节区间里挑帧：先保覆盖，再挑高分。"""
    span = max(0.5, end - start)
    cands: list[tuple[float, str]] = []
    # 覆盖锚点：开头、中段、结尾
    for frac, why in ((0.04, "章节开头"), (0.5, "章节中段"), (0.92, "章节结尾")):
        cands.append((start + span * frac, why))
    for c in pb["cuts"]:
        if start <= c["t"] <= end:
            cands.append((c["t"], "切镜"))

    scored = []
    for t, base_why in cands:
        sc, why = _score_at(pb, t)
        scored.append({"t": round(min(t, max(start, end - 0.3)), 2),
                       "score": round(sc + (0.25 if base_why.startswith("章节") else 0), 3),
                       "why": why})
    scored.sort(key=lambda x: -x["score"])

    picked: list[dict] = []
    for cand in scored:
        if len(picked) >= budget:
            break
        if all(abs(cand["t"] - p["t"]) >= MIN_GAP for p in picked):
            picked.append(cand)
    if not picked:
        picked = [{"t": round(start + 0.5, 2), "score": 0.0, "why": "章节开头"}]
    picked.sort(key=lambda x: x["t"])
    return picked


def plan(path: str, chapters: list[dict], budget: int = BUDGET) -> dict:
    """整片规划：量测一次，给每章挑帧，并统计「省了多少」。"""
    return plan_with(probe(path), chapters, budget)


def plan_with(pb: dict, chapters: list[dict], budget: int = BUDGET) -> dict:
    """用已有量测结果做规划（章节对齐后可以复用，不必重跑 ffmpeg）。"""
    total = max(1, int(pb["duration"]))
    # 均匀抽帧（传统做法）每 2 秒一张
    uniform = max(1, total // 2)
    out = {"duration": pb["duration"], "cuts": len(pb["cuts"]),
           "frames_measured": pb["frames"], "uniform_frames": uniform,
           "chapters": []}
    picked_total = 0
    for ch in chapters:
        s, e = ch.get("start", 0.0), ch.get("end", pb["duration"])
        ks = keyframes(pb, s, e, budget)
        picked_total += len(ks)
        out["chapters"].append({"title": ch.get("title"), "start": s, "end": e, "frames": ks})
    out["picked_frames"] = picked_total
    out["saving"] = round(1 - picked_total / uniform, 3) if uniform else 0
    return out


def sheet(path: str, times: list[float], dest: str, cols: int = 3, width: int = 480) -> str:
    """把若干帧拼成一张联系表（一行看完一章）。"""
    from PIL import Image, ImageDraw

    tmpdir = tempfile.mkdtemp(prefix="yishi-frames-")
    images = []
    for i, t in enumerate(times):
        p = os.path.join(tmpdir, f"f{i}.jpg")
        r = media.frame_at(path, t, p, width=width)
        if r.get("path") and os.path.exists(p):
            images.append((t, Image.open(p).convert("RGB")))
    if not images:
        return ""

    rows = (len(images) + cols - 1) // cols
    w, h = images[0][1].size
    pad, label_h = 6, 18
    canvas = Image.new("RGB", (cols * w + pad * (cols + 1),
                               rows * (h + label_h) + pad * (rows + 1)), (10, 12, 16))
    draw = ImageDraw.Draw(canvas)
    for i, (t, im) in enumerate(images):
        c, r = i % cols, i // cols
        x = pad + c * (w + pad)
        y = pad + r * (h + label_h + pad)
        canvas.paste(im, (x, y))
        mm, ss = divmod(int(t), 60)
        draw.text((x + 3, y + h + 3), f"{mm:02d}:{ss:02d}", fill=(120, 200, 180))

    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    canvas.save(dest, quality=88)
    return dest
