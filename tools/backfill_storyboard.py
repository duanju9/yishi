"""给已有资源回填分镜图（每章一张，一格一镜）。

    python tools/backfill_storyboard.py [resource_id] [--frames 6]
"""

import os
import sys

sys.path.insert(0, "app")
import store  # noqa: E402
from pipeline import vision  # noqa: E402

frames = 6
args = sys.argv[1:]
if "--frames" in args:
    frames = int(args[args.index("--frames") + 1])

rids = [a for a in args if a.startswith("res_")]
if not rids:
    rids = [r["id"] for r in store.list_resources() if r.get("status") == "done"]

total = 0
for rid in rids:
    res = store.get_resource(rid)
    clip = os.path.join(store.RES_DIR, rid, "clip.mp4")
    if not res or not os.path.exists(clip):
        continue
    segs = store.segments_of(rid)
    if not segs:
        continue
    pb = None
    try:
        pb = vision.probe(clip)
    except Exception as exc:
        print("跳过", rid, exc)
        continue

    outdir = os.path.join(store.RES_DIR, rid, "frames")
    os.makedirs(outdir, exist_ok=True)
    made = 0
    with store.connect() as conn:
        for s in segs:
            if s.get("storyboard"):
                continue
            name = f"frames/sb_{s['idx']:02d}.jpg"
            dest = os.path.join(store.RES_DIR, rid, name)
            r = vision.storyboard(clip, pb, s["start"], s["end"], max_frames=frames, dest=dest)
            if r.get("ok"):
                conn.execute("UPDATE segments SET storyboard=? WHERE id=?", (name, s["id"]))
                made += 1
    total += made
    print(f"{rid}  {res['title'][:26]:28s} 章节 {len(segs)} · 生成 {made} 张")

print("共生成", total, "张分镜图")
