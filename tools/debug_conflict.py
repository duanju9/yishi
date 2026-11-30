import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine  # noqa: E402
from pipeline import run  # noqa: E402

st = engine.load_state()
byid = {b["id"]: b for b in st["branches"]}
fish = [b["id"] for b in st["branches"] if b["name"] == "养鱼"][0]

print("== 最近新加的节点 ==")
for n in st["nodes"][-2:]:
    print(" ", byid.get(n["branch"], {}).get("name"), "|", n["title"], "| conflicts", len(n.get("conflicts") or []))

claims = [{"statement": "底砂难清理时可全部捞出，改用石板铺满缸底。"},
          {"statement": "鹦鹉鱼密度大、吃得多时，底砂容易堆积鱼便且不易清理。"}]
pool = [(n, m) for n in st["nodes"] if n["branch"] == fish for m in (n.get("moves") or []) if m.get("t")]
print("\npool size:", len(pool))
for k in claims:
    best = max(((run._similar(k["statement"], m["t"]), n, m) for n, m in pool),
               key=lambda x: x[0])
    print(" claim:", k["statement"][:30])
    print("   best sim %.3f -> %s | %s" % (best[0], best[1]["title"][:16], best[2]["t"][:40]))

rel = run._relations(claims, pool)
print("\n_relations ->", {k: (v[0]["title"][:12], v[1]["t"][:24], v[2]) for k, v in rel.items()})

from pipeline import llm
print("\nllm available:", llm.available())
pairs = [(c["statement"], run._relations([c], pool).get(0, (None, None, {}))[1].get("t")) for c in claims]
print("judge:", llm.judge_pairs([p for p in pairs if p[1]]))
