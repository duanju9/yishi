"""真实库上的意图召回评测（12 条 query × 期望关键词）。

指标口径：
  recall@1 / recall@3 —— 期望关键词是否出现在第 1 / 前 3 步的 claim 原文里；
  这是**关键词级**校验，不是人工判分，报告里必须标明。
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import engine  # noqa: E402
import intent  # noqa: E402

QUERIES = [
    ("明天下午去咖啡店，想给朋友拍几张松弛自然的人像", ["咖啡", "生活感", "窗边"]),
    ("周末去雪山玩，想拍出有氛围的照片", ["雪山", "后退", "三分线"]),
    ("一个人吃饭，想拍出好看的一人食", ["吃", "餐", "食"]),
    ("在地铁站等车，想随手拍几张", ["地铁", "柱子", "栏杆"]),
    ("蹲着拍照怎么显腿长", ["蹲", "腿"]),
    ("拍照的时候手不知道放哪", ["手"]),
    ("阴天人像拍出来脸发灰怎么办", ["阴天", "提亮", "曝光"]),
    ("怎么把人物拍得不那么僵硬", ["僵硬", "自然", "松弛"]),
    ("花树下怎么拍才好看", ["花", "树"]),
    ("照片里腿总显得很短", ["腿", "机位", "低"]),
    ("想拍出干净治愈的日系感", ["干净", "治愈", "日系"]),
    ("朋友合影的时候怎么站", ["合影", "合照", "站"]),
]


def main() -> None:
    state = engine.load_state()
    rows = intent.recall_intent.__doc__ and None
    import store
    all_rows = store.knowledge_all()
    res = []
    for q, keys in QUERIES:
        out = intent.recall_intent(state, q, all_rows)
        def text_of(s):
            return s["statement"] + " " + " ".join(s.get("scene_tags") or [])
        stmts = [text_of(s) for s in out["steps"]]
        hit1 = any(k in stmts[0] for k in keys) if stmts else False
        hit3 = any(any(k in s for k in keys) for s in stmts[:3])
        has_source = any(
            any(k in (r["statement"] + " " + " ".join(r.get("scene_tags") or [])) for k in keys)
            for r in all_rows if r.get("level") != "noise")
        res.append({"query": q, "keys": keys, "hit1": hit1, "hit3": hit3,
                    "has_source": has_source,
                    "top": [{"kind": s["kind"], "statement": s["statement"],
                             "t": s["evidence"]["t"], "rid": s["evidence"]["rid"],
                             "frame": s["evidence"]["frame"]} for s in out["steps"][:4]],
                    "gaps": out["gaps"]})
        mark = "✓" if hit3 else ("—" if not has_source else "✗")
        print(f"{mark} @1={'✓' if hit1 else '✗'} {'(库里无对应)' if not has_source else ''} {q}")
        for s in out["steps"][:3]:
            print(f"     [{s['kind']}] {s['statement'][:46]}")
    n = len(res)
    r1 = sum(r["hit1"] for r in res) / n
    r3 = sum(r["hit3"] for r in res) / n
    cov = [r for r in res if r["has_source"]]
    c1 = sum(r["hit1"] for r in cov) / max(1, len(cov))
    c3 = sum(r["hit3"] for r in cov) / max(1, len(cov))
    print(f"\n全部 {n} 条：recall@1={r1:.2f} recall@3={r3:.2f}")
    print(f"库里有对应内容的 {len(cov)} 条：recall@1={c1:.2f} recall@3={c3:.2f}")
    json.dump({"recall_at_1": r1, "recall_at_3": r3, "n": n,
               "covered": len(cov), "covered_recall_at_1": c1, "covered_recall_at_3": c3,
               "items": res},
              open(os.path.join(ROOT, "exp", "intent_eval.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
