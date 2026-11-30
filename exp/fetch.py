"""实验用：拉取真实 B 站分P 片段到 exp/clips/。

不属于产品代码（app/ tools/ 之外），只用于本次架构验证。
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipeline import bili, media  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
CLIPS = os.path.join(ROOT, "clips")
BV = "BV1TVctzGEQ2"


def fetch(page: int, seconds: float, tag: str) -> dict:
    info = bili.view(BV)
    part = next(p for p in info["pages"] if p["page"] == page)
    stream = bili.playurl(info["bvid"], part["cid"], qn=32)
    dest = os.path.join(CLIPS, f"{tag}.mp4")
    os.makedirs(CLIPS, exist_ok=True)
    out = media.grab(stream["url"], dest, seconds, headers=bili.STREAM_HEADERS)
    meta = {"tag": tag, "bvid": info["bvid"], "page": page, "cid": part["cid"],
            "part": part["part"], "up": info["up"], "title": info["title"],
            "page_duration": part["duration"], "grabbed_seconds": seconds,
            "url": f"{info['url']}?p={page}", "bytes": out["bytes"],
            "probe": media.probe(dest)}
    with open(os.path.join(CLIPS, f"{tag}.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
    print(tag, meta["part"], out["seconds"], "s", round(out["bytes"] / 1e6, 1), "MB",
          meta["probe"])
    return meta


if __name__ == "__main__":
    jobs = [(15, 212, "P15_meizi"), (16, 300, "P16_kanmian"), (18, 300, "P18_kanxian")]
    for page, secs, tag in jobs:
        try:
            fetch(page, secs, tag)
        except Exception as exc:
            print("FAIL", tag, type(exc).__name__, exc)
