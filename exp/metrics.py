"""实验用：用人工标注的 36 个点，评三种策略的证据覆盖、门控可靠性与成本。"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bench import frame_at  # noqa: E402
import vlm  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    summary = json.load(open(os.path.join(ROOT, "bench", "summary.json"), encoding="utf-8"))
    points = json.load(open(os.path.join(ROOT, "labels", "points.json"), encoding="utf-8"))
    labels = json.load(open(os.path.join(ROOT, "labels", "labels.json"), encoding="utf-8"))["labels"]

    # 1) 门控可靠性：对我标注的 36 帧跑 VLM，看它能不能判对「这是不是姿势证据」
    def gate(p):
        r = vlm.call("gate", vlm.GATE_PROMPT, [p["frame"]])
        j = vlm.parse_json(r.get("text", ""))
        return {"idx": p["idx"], "rid": p["rid"], "t": p["t"],
                "pred": bool(j.get("subject")) and bool(j.get("full_body")),
                "subject": bool(j.get("subject")), "full_body": bool(j.get("full_body")),
                "desc": j.get("desc", ""), "gt": labels[str(p["idx"])],
                "ptok": (r.get("usage") or {}).get("prompt_tokens", 0),
                "latency": r.get("latency", 0)}
    with ThreadPoolExecutor(max_workers=8) as ex:
        gated = list(ex.map(gate, points))

    pos = [g for g in gated if g["gt"] in ("D", "P")]
    neg = [g for g in gated if g["gt"] == "T"]
    tp = sum(1 for g in pos if g["pred"])
    fn = len(pos) - tp
    fp = sum(1 for g in neg if g["pred"])
    tn = len(neg) - fp
    gate_stats = {"pos": len(pos), "neg": len(neg), "tp": tp, "fn": fn, "fp": fp, "tn": tn,
                  "accuracy": round((tp + tn) / max(1, len(gated)), 3),
                  "recall_evidence": round(tp / max(1, len(pos)), 3),
                  "specificity": round(tn / max(1, len(neg)), 3)}

    # 2) 覆盖率与成本：每个 D 点，策略有没有在 ±1s / ±2s 内送过图
    rows = []
    for rid, res in summary.items():
        for name, st in res["strategies"].items():
            ts = [f["t"] for f in st["frames"]]
            d_pts = [p for p in points if p["rid"] == rid and labels[str(p["idx"])] == "D"]
            p_pts = [p for p in points if p["rid"] == rid and labels[str(p["idx"])] == "P"]

            def cov(ps, win):
                if not ps:
                    return None
                return round(sum(1 for p in ps if any(abs(t - p["t"]) <= win for t in ts)) / len(ps), 3)
            useful = sum(1 for f in st["frames"] if f.get("subject") and f.get("full_body"))
            rows.append({
                "rid": rid, "strategy": name, "images": st["images"],
                "prompt_tokens": st["prompt_tokens"],
                "cost_usd": st["cost_usd"],
                "cost_per_min": round(st["cost_usd"] / max(1e-6, res["duration"] / 60), 5),
                "latency_p50": st["latency_p50"], "latency_p95": st["latency_p95"],
                "cover_D_1s": cov(d_pts, 1.0), "cover_D_2s": cov(d_pts, 2.0),
                "cover_P_2s": cov(p_pts, 2.0),
                "d_points": len(d_pts), "p_points": len(p_pts),
                "frames_with_subject": useful,
                "subject_rate": round(useful / max(1, st["images"]), 3),
                "tokens_per_image": round(st["prompt_tokens"] / max(1, st["images"]), 1),
            })

    out = {"gate": gate_stats, "gate_rows": gated, "strategies": rows,
           "price_note": "deepseek-flash 输入 cache-miss $0.15/M、输出 $0.6/M（off-peak）；peak 翻倍"}
    with open(os.path.join(ROOT, "metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    print("gate:", gate_stats)
    print(f"{'rid':<18}{'strat':<4}{'img':>4}{'tok':>8}{'usd':>9}{'D@1s':>7}{'D@2s':>7}{'subj':>6}")
    for r in rows:
        print(f"{r['rid']:<18}{r['strategy']:<4}{r['images']:>4}{r['prompt_tokens']:>8}"
              f"{r['cost_usd']:>9.5f}{str(r['cover_D_1s']):>7}{str(r['cover_D_2s']):>7}"
              f"{r['subject_rate']:>6}")


if __name__ == "__main__":
    main()
