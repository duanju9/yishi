"""对比：章节边界对齐镜头切点之前 / 之后。"""

import os
import sys

sys.path.insert(0, "app")
import store  # noqa: E402
from pipeline import chapters as chap  # noqa: E402
from pipeline import vision  # noqa: E402

rid = sys.argv[1] if len(sys.argv) > 1 else "res_e99105d1d5"
clip = os.path.join(store.RES_DIR, rid, "clip.mp4")
segs = store.segments_of(rid)
before = [{"title": s["title"], "start": s["start"], "end": s["end"]} for s in segs]

pb = vision.probe(clip)
cuts = [c["t"] for c in pb["cuts"]]
after = chap.snap(before, cuts)

print("切点 %d 个 · 章节 %d -> %d" % (len(cuts), len(before), len(after)))
moved = sum(1 for b, a in zip(before, after) if abs(a["start"] - b["start"]) > 0.05)
print("边界对齐到切点：%d 个\n" % moved)

for i in range(max(len(before), len(after))):
    b = before[i] if i < len(before) else None
    a = after[i] if i < len(after) else None
    bs = "%6.1f" % b["start"] if b else "   -- "
    as_ = "%6.1f" % a["start"] if a else "   -- "
    d = "%+5.1fs" % (a["start"] - b["start"]) if (a and b) else "      "
    t = (a or b)["title"][:24]
    print("  %s -> %s  %s  %s" % (bs, as_, d, t))

plan = vision.plan_with(pb, after, budget=2)
print("\n挑帧 %d 张 · 均匀需 %d 张 · 省 %d%%"
      % (plan["picked_frames"], plan["uniform_frames"], plan["saving"] * 100))
