"""M0：逐条把 claim 抽成「动作 / 效果 / 参数 / 条件」四元组（一次性，结果缓存）。

只用于生成 core 候选组，不进运行时；结果落 data/core_extract.jsonl，可人工改。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import store  # noqa: E402
from pipeline import llm  # noqa: E402

OUT = os.path.join(ROOT, "data", "core_extract.jsonl")
PHOTO = re.compile(r"(摄影|拍照|人像|姿势|摆姿|机位|构图|显瘦|美姿|出片|拍照技巧)")

SYS = (
    "你在把一条「摄影技巧」的断言拆成可迁移的结构。只输出 JSON。\n"
    "字段：\n"
    "  action: 具体动作，动词开头，≤14字，不要带场景名\n"
    "  effect: 这个动作带来的画面效果，≤14字\n"
    "  params: 对象，键只能是这些之一：倍镜/机位/距离/构图/前景/光线/动作；值是原文里的说法\n"
    "  conditions: 数组，成立条件（如「主体占画面小时」「需要人景比例时」），没有就空数组\n"
    "  transferable: 0–1，这条是否可能换到别的场景也成立（纯场地技巧给低分）\n"
    "规则：原文没写的参数不要补；不确定的字段给 null；不要解释。"
)
FIELDS = '{"action":"","effect":"","params":{},"conditions":[],"transferable":0.5}'


def cache() -> dict[str, dict]:
    out = {}
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                out[row["key"]] = row
            except Exception:
                continue
    return out


def key_of(rid: str, statement: str) -> str:
    return hashlib.md5(f"{rid}:{statement}".encode()).hexdigest()[:16]


def extract(row: dict) -> dict:
    body = (f"断言：{row['statement']}\n"
            f"所属场景标签：{'、'.join(row.get('scene_tags') or []) or '无'}\n"
            f"严格输出：{FIELDS}")
    try:
        txt = llm.chat([{"role": "system", "content": SYS},
                        {"role": "user", "content": body}], json_mode=True,
                       max_tokens=300, temperature=0)
        m = re.search(r"\{.*\}", txt, re.S)
        d = json.loads(m.group(0)) if m else {}
    except Exception as exc:  # noqa: BLE001
        d = {"error": f"{type(exc).__name__}: {exc}"[:120]}
    return d


def main() -> int:
    rows = [r for r in store.knowledge_all()
            if r["level"] != "noise" and PHOTO.search(r.get("res_title") or "")]
    seen, todo = cache(), []
    for r in rows:
        k = key_of(r["resource_id"], r["statement"])
        if k in seen and not seen[k].get("error"):
            continue
        todo.append((k, r))
    print(f"候选 claim {len(rows)} 条，待抽 {len(todo)} 条（已缓存 {len(rows) - len(todo)}）")

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(lambda kr: (kr[0], kr[1], extract(kr[1])), todo))

    with open(OUT, "a", encoding="utf-8") as fh:
        for k, r, d in results:
            rec = {"key": k, "id": r["id"], "rid": r["resource_id"], "t": r["t"],
                   "statement": r["statement"], "scenes": r.get("scene_tags") or [],
                   "title": r.get("res_title"), **d}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            seen[k] = rec
    ok = sum(1 for v in seen.values() if not v.get("error"))
    print(f"完成：有效 {ok} 条，失败 {len(seen) - ok} 条 → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
