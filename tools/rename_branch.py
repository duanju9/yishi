import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine  # noqa: E402

OLD, NEW, ICON = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "◈")
st = engine.load_state()
hit = 0
for b in st["branches"]:
    if b.get("name") == OLD:
        b["name"] = NEW
        b["icon"] = ICON
        b["desc"] = f"从视频里长出来的新枝：{NEW}"
        hit += 1
engine.save_state(st)
print("renamed", hit, "branch:", OLD, "->", NEW)
