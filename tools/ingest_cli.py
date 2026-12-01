"""命令行摄入：把一条 B 站视频跑完整条流水线，便于脱离 Web 调试。

    python tools/ingest_cli.py https://www.bilibili.com/video/BVxxxx --page 3 --seconds 300
"""

import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import store  # noqa: E402
from pipeline import bili, run  # noqa: E402


def should_skip(exist: dict | None, force: bool) -> bool:
    """已经跑完的资源默认不再重跑。

    2026-12-01 QA 实测（T06 #4）：旧实现打印 `[skip] already ingested` 之后
    仍然调用 run.process()，同一支视频被再次拆解，knowledge 3 → 6、
    segments 1 → 2、moves 3 → 4 —— 数据被重复写入，与 docs/specs/ingest.md 矛盾。
    """
    if force or not exist:
        return False
    return (exist.get("status") or "") == "done"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--page", type=int, default=0)
    ap.add_argument("--seconds", type=float, default=420)
    ap.add_argument("--force", action="store_true",
                    help="已完成也重跑（会产生重复知识，慎用）")
    args = ap.parse_args()

    t0 = time.time()
    info = bili.view(args.url)
    page = args.page or info.get("default_page") or 1
    part = next((p for p in info["pages"] if p["page"] == page), info["pages"][0])
    print(f"[info] {info['title'][:40]} | P{part['page']} {part['part']} ({part['duration']}s)")

    exist = store.find_resource(info["bvid"], part["page"])
    if should_skip(exist, args.force):
        print(f"[skip] already ingested: {exist['id']} status={exist['status']}"
              f"（要重跑加 --force，会产生重复知识）")
        return
    if exist:
        rid = exist["id"]
        print("[resume] 上次未完成:", rid, exist["status"])
    else:
        meta = dict(info)
        meta.update({"cid": part["cid"], "page": part["page"], "part": part["part"],
                     "duration": part["duration"]})
        rid = store.create_resource(meta, part["page"])
        print("[new]", rid)

    run.process(rid, max_seconds=args.seconds)
    res = store.get_resource(rid)
    print(f"[done] status={res['status']} stage={res['stage']} err={res['error']}")
    print(f"[done] chapters={res['chapters']} knowledge={res['knowledge']} "
          f"subs={res['transcript_source']}")
    for s in store.segments_of(rid)[:6]:
        print(f"  #{s['idx']:02d} {s['start']:>7.1f}-{s['end']:>7.1f}  {s['title']}")
        ks = [k for k in store.knowledge_of(rid) if k["segment_id"] == s["id"]]
        for k in ks:
            print(f"       · {k['statement'][:56]}")
    print("[elapsed] %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
