"""实验用：同姿 / 近姿 / 不同姿 三组配对判定 + 「裁到人体框再送图」的召回对比。"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image  # noqa: E402

from bench import frame_at  # noqa: E402
import vlm  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
SCANS = os.path.join(ROOT, "pose_scans")
FRAMES = os.path.join(ROOT, "frames")

PAIRS = [
    ("same", "res_00df447592", 164.0, "res_dd92c1ea01", 44.0,
     "V2 白裙叉腰站姿（样张，画面里还烧着同一句话）/ V4 叉腰站姿（现场示范）"),
    ("near", "res_dd92c1ea01", 44.0, "res_dd92c1ea01", 54.0,
     "同为站姿叉腰，后者膝盖微曲、重心更低"),
    ("different", "res_dd92c1ea01", 44.0, "res_dd92c1ea01", 38.0,
     "站姿叉腰 vs 坐姿伸腿"),
    ("same", "res_00df447592", 176.0, "res_dd92c1ea01", 44.0,
     "同一对来源，但证据帧换成 176s（对比：结论随取帧变化）"),
]


def row_near(rid: str, t: float) -> dict | None:
    p = os.path.join(SCANS, f"{rid}.json")
    if not os.path.exists(p):
        return None
    rows = json.load(open(p, encoding="utf-8"))
    ok = [r for r in rows if r.get("ok")]
    return min(ok, key=lambda r: abs(r["t"] - t)) if ok else None


def crop_person(rid: str, t: float, out_dir: str) -> str | None:
    """按姿态框裁到人，四周留 12% 边。"""
    r = row_near(rid, t)
    if not r:
        return None
    src = frame_at(rid, t)
    im = Image.open(src).convert("RGB")
    W, H = im.size
    x0, y0, x1, y1 = r["bbox"]
    mx, my = (x1 - x0) * 0.12, (y1 - y0) * 0.12
    box = (max(0, int((x0 - mx) * W)), max(0, int((y0 - my) * H)),
           min(W, int((x1 + mx) * W)), min(H, int((y1 + my) * H)))
    if box[2] - box[0] < 40 or box[3] - box[1] < 40:
        return None
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, f"{rid}_{int(t)}.jpg")
    im.crop(box).save(dst, quality=92)
    return dst


def main():
    out = {"pairs": [], "crop": None}
    for kind, rid_a, ta, rid_b, tb, note in PAIRS:
        fa, fb = frame_at(rid_a, ta), frame_at(rid_b, tb)
        r = vlm.call("pair", vlm.PAIR_PROMPT, [fa, fb])
        j = vlm.parse_json(r.get("text", ""))
        u = r.get("usage") or {}
        out["pairs"].append({"gt": kind, "a": [rid_a, ta], "b": [rid_b, tb],
                             "note": note, "verdict": j.get("verdict"),
                             "why": j.get("why"), "diff": j.get("diff"),
                             "prompt_tokens": u.get("prompt_tokens"),
                             "latency": r.get("latency")})
        print(f"{kind:>9} -> {j.get('verdict')}  {j.get('why')}", flush=True)

    # 裁切对照：对人工标注为 D/P 的样本，原图 vs 人体框裁切
    points = json.load(open(os.path.join(ROOT, "labels", "points.json"), encoding="utf-8"))
    labels = json.load(open(os.path.join(ROOT, "labels", "labels.json"), encoding="utf-8"))["labels"]
    rows = []
    for p in points:
        gt = labels[str(p["idx"])]
        if gt == "T":
            continue
        c = crop_person(p["rid"], p["t"], os.path.join(FRAMES, "crops"))
        if not c:
            rows.append({"idx": p["idx"], "gt": gt, "crop": None})
            continue
        r = vlm.call("gate", vlm.GATE_PROMPT, [c])
        j = vlm.parse_json(r.get("text", ""))
        u = r.get("usage") or {}
        rows.append({"idx": p["idx"], "gt": gt, "crop": c,
                     "pred": bool(j.get("subject")) and bool(j.get("full_body")),
                     "desc": j.get("desc"), "prompt_tokens": u.get("prompt_tokens")})
    hit_crop = sum(1 for r in rows if r.get("crop") and r["pred"])
    have = sum(1 for r in rows if r.get("crop"))
    out["crop"] = {"n_pos": len(rows), "with_crop": have, "detected": hit_crop,
                   "recall_crop": round(hit_crop / max(1, have), 3), "rows": rows}
    print("crop recall:", out["crop"]["recall_crop"], f"({hit_crop}/{have})")
    json.dump(out, open(os.path.join(ROOT, "pairs.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
