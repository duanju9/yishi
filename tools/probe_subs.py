"""在多个真实投稿里找公开 CC 字幕，判断「字幕可得率」。"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
from pipeline import bili

BVs = sys.argv[1:] or [
    "BV1TVctzGEQ2", "BV1n6JQz1EHm", "BV1CJagzwEvu", "BV12j5y6gEdU",
    "BV1bX4fzKEkY", "BV164411e7Ay", "BV1bcfCBmEJA",
]

for bv in BVs:
    try:
        info = bili.view(bv)
    except Exception as exc:
        print(f"{bv}  VIEW FAIL {exc}")
        continue
    hit = None
    for p in info["pages"][:3]:
        s = bili.subtitles(info["bvid"], p["cid"])
        if s["ok"]:
            hit = (p["page"], [(x["lan"], x["lan_doc"]) for x in s["items"]])
            break
    print(f"{bv}  {info['title'][:30]:<32} pages={len(info['pages']):<3} subs={hit}")
