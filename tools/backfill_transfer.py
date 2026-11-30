"""给已有节点补「表层领域 / 内核能力 / 可迁移场景」。

    python tools/backfill_transfer.py [--limit 12] [--branch 职场]
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine  # noqa: E402
from pipeline import llm  # noqa: E402

LIMIT = 12
BRANCH = None
args = sys.argv[1:]
if "--limit" in args:
    LIMIT = int(args[args.index("--limit") + 1])
if "--branch" in args:
    BRANCH = args[args.index("--branch") + 1]

st = engine.load_state()
by = {b["id"]: b for b in st["branches"]}

targets = []
for n in st["nodes"]:
    if n.get("core"):
        continue
    if BRANCH and by.get(n.get("branch"), {}).get("name") != BRANCH:
        continue
    claims = [m.get("t") for m in (n.get("moves") or []) if m.get("t")]
    if not claims:
        continue
    targets.append((n, claims))

targets.sort(key=lambda x: -len(x[1]))
print(f"待补 {len(targets)} 个节点，本次处理前 {LIMIT} 个")

done = 0
for n, claims in targets[:LIMIT]:
    t = llm.transfer(n.get("title") or "", n.get("essence") or "", claims)
    if not t or not t.get("core"):
        print("  跳过", n["id"], "(模型无返回)")
        continue
    n["surface"] = t["surface"]
    n["core"] = t["core"]
    n["transfers"] = t["transfers"]
    done += 1
    tr = "/".join(t["transfers"])
    print("  %-20s 表层=%s 内核=%s → %s" % (n["title"][:18], t["surface"], t["core"], tr[:44]))
    time.sleep(0.2)

engine.save_state(st)
print(f"完成 {done} 个")
