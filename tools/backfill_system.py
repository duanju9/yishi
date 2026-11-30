"""给节点补「体系 / 主干」：把节点下的 claim 归成 2–4 根主干。

    python tools/backfill_system.py [--limit 8] [--title 关卡]
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine  # noqa: E402
from pipeline import llm  # noqa: E402

LIMIT = 8
TITLE = None
args = sys.argv[1:]
if "--limit" in args:
    LIMIT = int(args[args.index("--limit") + 1])
if "--title" in args:
    TITLE = args[args.index("--title") + 1]

st = engine.load_state()
targets = []
for n in st["nodes"]:
    if n.get("trunks"):
        continue
    if TITLE and TITLE not in (n.get("title") or ""):
        continue
    claims = [m for m in (n.get("moves") or []) if m.get("t")]
    if len(claims) < 3:
        continue
    targets.append((n, claims))

targets.sort(key=lambda x: -len(x[1]))
print(f"待分组 {len(targets)} 个节点，本次处理前 {LIMIT} 个")

done = 0
for n, claims in targets[:LIMIT]:
    texts = [m["t"] for m in claims]
    r = llm.systemize(n.get("title") or "", texts)
    if not r:
        print("  跳过", n["id"])
        continue
    groups = []
    for t in r["trunks"]:
        groups.append({
            "name": t["name"],
            "claims": [claims[i].get("cid") or str(i) for i in t["claims"] if i < len(claims)],
        })
    n["system"] = r["system"]
    n["trunks"] = groups
    done += 1
    print("  %-18s 体系=%s → %s" % (n["title"][:16], r["system"],
                                     " / ".join(t["name"] for t in r["trunks"])))
    time.sleep(0.2)

engine.save_state(st)
print(f"完成 {done} 个")
