"""跑一遍视频预分析，看看挑了几帧、省了多少。

    python tools/video_probe.py <resource_id 或本地 mp4> [--budget 3]
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import store  # noqa: E402
from pipeline import vision  # noqa: E402

arg = sys.argv[1] if len(sys.argv) > 1 else ""
budget = 3
if "--budget" in sys.argv:
    budget = int(sys.argv[sys.argv.index("--budget") + 1])

if arg.endswith(".mp4"):
    clip, chapters = arg, [{"title": "全程", "start": 0.0, "end": 99999}]
else:
    rid = arg
    row = None
    for r in store.list_resources():
        if r["id"] == rid or r["bvid"] == rid:
            row = r
            break
    if not row:
        print("没找到资源，用法：python tools/video_probe.py <resource_id 或 .mp4>")
        sys.exit(1)
    rid = row["id"]
    clip = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "data", "resources", rid, "clip.mp4")
    segs = store.segments_of(rid)
    chapters = [{"title": s["title"], "start": s["start"], "end": s["end"]} for s in segs]
    print(f"资源：{row['title'][:34]}  {row['duration']}s  章节 {len(chapters)}")

t0 = time.time()
plan = vision.plan(clip, chapters, budget=budget)
el = time.time() - t0

print(f"\n量测 {plan['frames_measured']} 帧，用时 {el:.1f}s（零 token）")
print(f"切点 {plan['cuts']} 个 · 传统均匀抽帧 {plan['uniform_frames']} 张")
print(f"挑出 {plan['picked_frames']} 张 → 省 {plan['saving'] * 100:.0f}%\n")

for ch in plan["chapters"]:
    print(f"· {ch['title'][:22]}")
    for f in ch["frames"]:
        mm, ss = divmod(int(f["t"]), 60)
        print(f"    {mm:02d}:{ss:02d}  score={f['score']:.2f}  {f['why']}")

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "probe-sheet.jpg")
times = [f["t"] for ch in plan["chapters"] for f in ch["frames"]][:9]
if times:
    p = vision.sheet(clip, times, out, cols=3, width=420)
    print("\n联系表:", p)

json.dump(plan, open(os.path.join(os.path.dirname(out), "probe-plan.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
