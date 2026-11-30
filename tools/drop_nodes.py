"""把一个视频在树上的痕迹清掉（重跑用）。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine  # noqa: E402

BVID = sys.argv[1] if len(sys.argv) > 1 else "BV1r6WH6ZEh7"

st = engine.load_state()
keep, drop = [], []
for n in st["nodes"]:
    urls = " ".join((s.get("url") or "") for s in n.get("sources") or [])
    (drop if BVID in urls else keep).append(n)
ids = {n["id"] for n in drop}
st["nodes"] = keep
st["links"] = [l for l in st.get("links") or [] if l.get("a") not in ids and l.get("b") not in ids]
engine.save_state(st)
print(f"dropped {len(drop)} nodes for {BVID}")
