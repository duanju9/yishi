"""给已摄入的资源补标「通用层 / 特化场景」并重建变体关系。

用法：
    python tools/stratify_cli.py --all            # 全部已完成的资源
    python tools/stratify_cli.py --rid res_xxx    # 单个资源
    python tools/stratify_cli.py --variants       # 只重建变体关系

为什么要有这个 CLI：摄入流水线会自动跑一次（`pipeline/run.py`），
但历史数据、以及改了词表之后，需要能单独重跑。规则全在 `pipeline/stratify.py`。
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import store  # noqa: E402
from pipeline import stratify  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--rid")
    ap.add_argument("--variants", action="store_true")
    a = ap.parse_args()

    rids = [a.rid] if a.rid else []
    if a.all or not a.rid:
        rids = [r["id"] for r in store.list_resources() if r["status"] == "done"]
    if not a.variants:
        total = {"foundation": 0, "scenario": 0}
        for rid in rids:
            res = stratify.apply(rid)
            for k in total:
                total[k] += res.get(k, 0)
            print(f"{rid}  {res.get('updated', 0):>3} 条  "
                  f"foundation {res.get('foundation', 0)}  scenario {res.get('scenario', 0)}")
        print(f"合计 foundation {total['foundation']} · scenario {total['scenario']}")
    v = stratify.link_variants()
    print(f"变体关系：{v['pairs']} 对（{v['claims']} 条 claim）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
