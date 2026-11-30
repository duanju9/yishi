"""M0：让模型一次性把四元组归成「可迁移核」候选组（离线一次，结果落 JSON）。

为什么不是规则：实测字面/动作精确匹配聚不出组（103 条 → 0 组），
动作措辞差异太大；语义归并必须交给模型，且只做一次、结果可人工改。
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import llm  # noqa: E402

SRC = os.path.join(ROOT, "data", "core_extract.jsonl")
OUT = os.path.join(ROOT, "data", "core_groups.json")
PHOTO = re.compile(r"(摄影|拍照|人像|姿势|摆姿|机位|构图|显瘦|美姿|出片|拍照技巧)")

SYS = """你在给「摄影技巧」做知识归并。输入是一批断言，每条已经抽成 动作/效果/参数/场景。
请把它们归成「可迁移核」：**同一个机制**的断言归一组，措辞不同、场景不同都可以同组。

硬规则：
1. 组内必须是**同一个动作机制 + 同一个效果方向**；动作相同但效果相反（显近 vs 显小）不许并，
   请放进 counterexamples 说明。
2. 纯场地技巧（只在某场景成立的参数）可以同组，但要在 conditions 写清成立条件。
3. 每组至少 2 条；每条 claim 只能出现在一个组里。
4. 不要编造 claim id，只能用输入里出现的 id。
5. 效果方向用短词（显近/显瘦/显高/自然/层次/干净/清晰/其他）。

只输出 JSON：
{"groups":[{"action":"≤14字","effect":"≤10字","claim_ids":["..."],"conditions":["..."],
            "params":[{"lever":"倍镜","values":["3x","2x"]}],"confidence":0.0}],
 "counterexamples":[{"claim_ids":["..."],"why":"≤30字"}]}
"""


def main() -> int:
    rows = []
    for line in open(SRC, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if r.get("action"):
            rows.append(r)
    lines = []
    for r in rows:
        params = ",".join(f"{k}={v}" for k, v in (r.get("params") or {}).items())
        lines.append(f"{r['id']} | {r['action']} | {r.get('effect') or ''} | "
                     f"{'/'.join(r.get('scenes') or []) or '-'} | {params or '-'} | "
                     f"{r['statement'][:46]}")
    body = "共 %d 条：\n%s" % (len(rows), "\n".join(lines))
    txt = llm.chat([{"role": "system", "content": SYS},
                    {"role": "user", "content": body}], json_mode=True,
                   max_tokens=6000, temperature=0)
    m = re.search(r"\{.*\}", txt, re.S)
    d = json.loads(m.group(0)) if m else {}
    known = {r["id"]: r for r in rows}
    groups, dropped = [], 0
    used: set[str] = set()
    for g in (d.get("groups") or []):
        ids = [i for i in (g.get("claim_ids") or []) if i in known and i not in used]
        if len(ids) < 2:
            dropped += 1
            continue
        used.update(ids)
        groups.append({
            "core_id": f"core_{len(groups) + 1:02d}",
            "action": (g.get("action") or "")[:20],
            "effect": (g.get("effect") or "")[:12],
            "conditions": g.get("conditions") or [],
            "params": g.get("params") or [],
            "confidence": g.get("confidence", 0.5),
            "status": "candidate",
            "claims": [{"id": i, "rid": known[i]["rid"], "t": known[i]["t"],
                        "statement": known[i]["statement"],
                        "scenes": known[i].get("scenes") or []} for i in ids],
            "scenes": sorted({s for i in ids for s in (known[i].get("scenes") or [])}),
        })
    out = {"source": "data/core_extract.jsonl", "claims": len(rows),
           "groups": len(groups), "dropped_groups": dropped,
           "covered_claims": len(used),
           "counterexamples": d.get("counterexamples") or [],
           "items": groups}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"输入 {len(rows)} 条 → 组 {len(groups)}，覆盖 {len(used)} 条，"
          f"丢弃 <2 条的组 {dropped}，反例 {len(out['counterexamples'])} 条 → {OUT}")
    for g in groups:
        print(f"  {g['core_id']} {g['action'][:18]} → {g['effect']} ×{len(g['claims'])} "
              f"场景={g['scenes']}")
        for c in g["claims"][:3]:
            print(f"     - {c['statement'][:50]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
