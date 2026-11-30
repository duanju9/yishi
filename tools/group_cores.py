"""M0：把抽取出的四元组聚成「可迁移核」候选组，并标出参数网格。

分组规则（可复现、可测）：
  1) action 归一后相同（去掉场景词/量词/标点）；
  2) effect 相似度 ≥0.5 或在同一 effect 家族（显近/显大、显瘦/显腿长 等词表）；
  3) ≥2 条 claim 才算一组；
  4) 同组内 params 取值不同 → 标 grid（说明这是同一知识点的参数网格）。

输出 data/core_candidates.json；不改库、不改 schema。
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import stratify  # noqa: E402

SRC = os.path.join(ROOT, "data", "core_extract.jsonl")
OUT = os.path.join(ROOT, "data", "core_candidates.json")

EFFECT_FAMILY = {
    "显近": ["显近", "更近", "巨大", "压迫", "拉近"],
    "显瘦": ["显瘦", "瘦", "藏肉", "收"],
    "显高": ["显高", "腿长", "拉长", "显长"],
    "自然": ["自然", "放松", "不做作", "生活感", "松弛"],
    "层次": ["层次", "景深", "立体", "前景"],
    "干净": ["干净", "简洁", "不杂"],
}
SCENE_WORDS = sorted({w for ws in stratify.SCENES.values() for w in ws}, key=len, reverse=True)


def norm_action(s: str) -> str:
    s = (s or "").strip()
    for w in SCENE_WORDS:
        s = s.replace(w, "")
    s = re.sub(r"[\s，。、；：,.!?;:（）()0-9]+", "", s)
    return s[:16]


def family(effect: str) -> str:
    for fam, words in EFFECT_FAMILY.items():
        if any(w in (effect or "") for w in words):
            return fam
    return (effect or "")[:8]


def main() -> None:
    rows = []
    for line in open(SRC, encoding="utf-8"):
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    rows = [r for r in rows if r.get("action")]

    buckets: dict[str, list[dict]] = {}
    for r in rows:
        buckets.setdefault(norm_action(r["action"]), []).append(r)

    groups = []
    for act, items in buckets.items():
        fams: dict[str, list[dict]] = {}
        for r in items:
            fams.setdefault(family(r.get("effect") or ""), []).append(r)
        for fam, sub in fams.items():
            if len(sub) < 2:
                continue
            params = [p for r in sub for p in (r.get("params") or {}).items()]
            grid = len({(p[0], p[1]) for p in params}) > len({p[0] for p in params})
            groups.append({
                "core_id": f"core_{len(groups) + 1:02d}",
                "action": max(sub, key=lambda r: len(r["action"]))["action"],
                "effect": sub[0].get("effect") or "",
                "effect_family": fam,
                "grid": grid,
                "scenes": sorted({s for r in sub for s in (r.get("scenes") or [])}),
                "params": [{"lever": k, "value": v} for k, v in params],
                "claims": [{"id": r["id"], "rid": r["rid"], "t": r["t"],
                            "statement": r["statement"], "action": r.get("action"),
                            "effect": r.get("effect"), "params": r.get("params") or {},
                            "conditions": r.get("conditions") or [],
                            "transferable": r.get("transferable")} for r in sub],
                "status": "candidate",
            })

    groups.sort(key=lambda g: (-len(g["claims"]), g["core_id"]))
    covered = sum(len(g["claims"]) for g in groups)
    cross = [g for g in groups if len(g["scenes"]) >= 2]
    grids = [g for g in groups if g["grid"]]
    out = {"generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
           "source": "data/core_extract.jsonl", "claims": len(rows),
           "groups": len(groups), "covered_claims": covered,
           "cross_scene_groups": len(cross), "grid_groups": len(grids),
           "items": groups}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"claim {len(rows)} → 组 {len(groups)}；覆盖 {covered} 条；"
          f"跨场景组 {len(cross)}；参数网格组 {len(grids)} → {OUT}")
    for g in groups[:12]:
        print(f"  {g['core_id']} [{g['effect_family']}] {g['action'][:20]} × {len(g['claims'])}"
              f" 场景={g['scenes']} grid={g['grid']}")
        for c in g["claims"][:3]:
            print(f"     - {c['statement'][:52]}")


if __name__ == "__main__":
    main()
