"""只读测量：现有 claim 在新证据闸门下会被保留还是丢弃。

新闸门（docs/specs/evidence-gate.md）要求：断言与本段字幕至少有一处二字重合。
这里用真实库 data/yishi.db 做只读统计，不改任何数据，不启动服务。

用法：python tools/measure_gate.py
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "yishi.db"


def grams(s: str) -> set[str]:
    t = "".join(c for c in s if c.isalnum())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def main() -> None:
    conn = sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "select k.id, k.statement, k.t, k.mastery, s.text as seg_text, r.analyzer "
        "from knowledge k "
        "left join segments s on s.id = k.segment_id "
        "left join resources r on r.id = k.resource_id"
    ).fetchall()
    keep = drop = no_seg = 0
    by_analyzer: dict[str, list[int]] = {}
    samples: list[str] = []
    for r in rows:
        if not r["seg_text"]:
            no_seg += 1
            continue
        ok = bool(grams(r["statement"] or "") & grams(r["seg_text"]))
        a = r["analyzer"] or "(null)"
        bucket = by_analyzer.setdefault(a, [0, 0])
        if ok:
            keep += 1
            bucket[0] += 1
        else:
            drop += 1
            bucket[1] += 1
            if len(samples) < 5:
                samples.append(f'  t={r["t"]} | {r["statement"][:40]}')
    total = len(rows)
    print(f"claims 总数: {total}")
    print(f"  保留（至少一处二字重合）: {keep}  ({keep/total:.1%})" if total else "")
    print(f"  丢弃（零重合，旧代码会给章节起点秒数）: {drop}  ({drop/total:.1%})" if total else "")
    print(f"  无 segment 关联: {no_seg}")
    print("按 analyzer 分：")
    for a, (k, d) in sorted(by_analyzer.items()):
        print(f"  {a}: 保留 {k} / 丢弃 {d}")
    if samples:
        print("被丢弃样例：")
        print("\n".join(samples))
    conn.close()


if __name__ == "__main__":
    main()
