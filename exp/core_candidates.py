"""M0 实验：在不改表的前提下，用规则生成「可迁移核」候选分组，看这条路值不值得走。

做法（全部是假设，不是结论）：
  1) 从 claim 文本里扣掉场景词与参数值，得到 core_hint；
  2) 对 core_hint 做字面相近聚类（sim ≥ 0.5），同一组 = 一个候选核；
  3) 只输出候选，附场景、参数、原 claim id；不改库、不改 schema。

输出 exp/core_candidates.json，并在终端打印：组数、跨场景组、覆盖率、参数网格示例。
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import store  # noqa: E402
from pipeline import stratify  # noqa: E402

# 只剥多字场景词：单字（手/头/脸/腿…）会把「镜头/手机」拆坏，实测过
SCENE_WORDS = sorted({w for ws in stratify.SCENES.values() for w in ws if len(w) >= 2},
                     key=len, reverse=True)
PARAMS = [
    (re.compile(r"(两倍|三倍|2倍|3倍|\d+(?:\.\d+)?x|放大|变焦|长焦|广角)"), "倍镜"),
    (re.compile(r"(低机位|高机位|平视|仰拍|俯拍|蹲下|贴地|举高)"), "机位"),
    (re.compile(r"(\d+\s*(?:米|步|厘米|cm|m))"), "距离"),
    (re.compile(r"(三分线|九宫格|居中|留白|对角线|框架|前景|上格)"), "构图"),
    (re.compile(r"(逆光|侧光|顺光|顶光|阴天|晴天|蓝调|补光|反光板)"), "光线"),
]


def strip(text: str) -> tuple[str, list[dict]]:
    s = text or ""
    params = []
    for rx, lever in PARAMS:
        for m in rx.finditer(s):
            params.append({"lever": lever, "value": m.group(1)})
        s = rx.sub("", s)
    for w in SCENE_WORDS:
        s = s.replace(w, "")
    return s, params


def main() -> None:
    rows = [r for r in store.knowledge_all() if r["level"] != "noise"]
    enriched = []
    for r in rows:
        core, params = strip(r["statement"] or "")
        enriched.append({"id": r["id"], "statement": r["statement"], "rid": r["resource_id"],
                         "t": r["t"], "scenes": r.get("scene_tags") or [],
                         "core_hint": core, "params": params})

    groups: list[dict] = []
    for e in enriched:
        best, best_sim = None, 0.0
        for g in groups:
            sim = stratify.similarity(g["core_hint"], e["core_hint"])
            if sim > best_sim:
                best, best_sim = g, sim
        if best is not None and best_sim >= 0.5:
            best["claims"].append(e)
            best["scenes"] = sorted(set(best["scenes"]) | set(e["scenes"]))
            best["params"] += e["params"]
            best["core_hint"] = max(best["claims"], key=lambda c: len(c["core_hint"]))["core_hint"]
        else:
            groups.append({"core_hint": e["core_hint"], "claims": [e],
                           "scenes": list(e["scenes"]), "params": list(e["params"]),
                           "status": "candidate"})

    multi = [g for g in groups if len(g["claims"]) >= 2]
    cross = [g for g in groups if len(g["scenes"]) >= 2]
    covered = sum(len(g["claims"]) for g in multi)
    grid = [g for g in multi if len({p["lever"] for p in g["params"]}) >= 1]

    out = {"generated_at": store.now(), "claims": len(rows), "groups": len(groups),
           "multi_claim_groups": len(multi), "cross_scene_groups": len(cross),
           "covered_claims": covered,
           "items": sorted(multi, key=lambda g: -len(g["claims"]))[:40]}
    path = os.path.join(ROOT, "exp", "core_candidates.json")
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"claim {len(rows)} → 候选核 {len(groups)} 组；多 claim 组 {len(multi)}；"
          f"跨场景组 {len(cross)}；覆盖 claim {covered} 条；带参数的组 {len(grid)}")
    for g in sorted(multi, key=lambda g: -len(g["claims"]))[:6]:
        print(f"  核「{g['core_hint'][:34]}」×{len(g['claims'])} 场景={g['scenes']}")
        for c in g["claims"][:3]:
            print(f"      - {c['statement'][:44]}")


if __name__ == "__main__":
    main()
