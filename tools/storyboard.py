"""生成一张分镜图：一格一个镜头，格宽跟时长成正比。

    python tools/storyboard.py <resource_id> [--chapter 4] [--frames 9]
"""

import os
import sys

sys.path.insert(0, "app")
import store  # noqa: E402
from pipeline import vision  # noqa: E402

rid = sys.argv[1] if len(sys.argv) > 1 else "res_e99105d1d5"
chapter = 0
frames = 9
if "--chapter" in sys.argv:
    chapter = int(sys.argv[sys.argv.index("--chapter") + 1])
if "--frames" in sys.argv:
    frames = int(sys.argv[sys.argv.index("--frames") + 1])

res = store.get_resource(rid)
clip = os.path.join(store.RES_DIR, rid, "clip.mp4")
segs = store.segments_of(rid)
seg = segs[min(chapter, len(segs) - 1)]

print(f"资源：{res['title'][:30]}")
print(f"章节：{seg['title'][:24]}  {seg['start']:.1f}–{seg['end']:.1f}s")

pb = vision.probe(clip)
sh = vision.shots(pb, seg["start"], seg["end"])
print(f"镜头 {len(sh)} 个：", " ".join(f"{s['dur']:.1f}s" for s in sh[:14]))

dest = os.path.join("docs", "storyboard-demo.jpg")
r = vision.storyboard(clip, pb, seg["start"], seg["end"], max_frames=frames, dest=dest)
if not r.get("ok"):
    print("失败:", r)
    sys.exit(1)
print(f"\n分镜图：{r['path']}  {r['width']}x{r['height']}  展示 {r['shown']}/{r['shots']} 个镜头")
for c in r["cells"]:
    mm, ss = divmod(int(c["t"]), 60)
    print(f"   {mm:02d}:{ss:02d}  {c['dur']:>4.1f}s  宽 {c['w']}px")
