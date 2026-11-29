import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine

st = engine.load_state()
for q in sys.argv[1:]:
    print("\n###", q)
    idx = engine.Index(st)
    for n, s in idx.score(q)[:8]:
        print(f"  {s:6.3f}  {n['id']:18s} {n['title']}  kw={n['keywords'][:4]}")
    r = engine.recall(st, q)
    print("  path:", r.get("path"))
