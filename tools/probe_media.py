"""探测：真实 B 站视频 → 截取 → 抽帧 → 场景切点。用于验证媒体管线。"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

from pipeline import bili, media

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "_probe")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "BV1TVctzGEQ2"
    page = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    secs = float(sys.argv[3]) if len(sys.argv) > 3 else 120

    t0 = time.time()
    info = bili.view(target)
    print("TITLE", info["title"][:48])
    print("UP   ", info["up"], "| pages", len(info["pages"]), "| dur", info["duration"], "s")
    for p in info["pages"][:12]:
        print(f"  P{p['page']:<3} cid={p['cid']} {p['duration']:>5}s  {p['part'][:26]}")
    part = next((p for p in info["pages"] if p["page"] == page), info["pages"][0])
    print("PICK  P%d %s (%ss)" % (part["page"], part["part"], part["duration"]))

    subs = bili.subtitles(info["bvid"], part["cid"])
    print("SUBS ", "yes" if subs["ok"] else "none", [s["lan"] for s in subs.get("items", [])])

    stream = bili.playurl(info["bvid"], part["cid"], qn=32)
    print("STREAM q=%s fmt=%s size=%.1fMB" % (stream["quality"], stream["format"],
                                              (stream["size"] or 0) / 1048576))

    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, f"{info['bvid']}_p{part['page']}_{int(secs)}s.mp4")
    if not os.path.exists(dest):
        t1 = time.time()
        media.grab(stream["url"], dest, secs, headers=bili.STREAM_HEADERS)
        print("GRAB  %.1fMB in %.1fs -> %s" % (os.path.getsize(dest) / 1048576,
                                               time.time() - t1, os.path.basename(dest)))
    else:
        print("GRAB  cached", os.path.basename(dest))

    meta = media.probe(dest)
    print("PROBE", meta)

    t2 = time.time()
    cuts = media.scene_cuts(dest, threshold=0.3)
    print("SCENE %d cuts in %.1fs -> %s" % (len(cuts), time.time() - t2, [c["t"] for c in cuts[:12]]))

    frames = []
    for i, t in enumerate([cuts[0]["t"] if cuts else 2, secs * 0.4, secs * 0.75]):
        r = media.frame_at(dest, t, os.path.join(OUT, "frames", f"f{i}_{int(t)}.jpg"))
        frames.append(r)
    print("FRAMES", [(f.get("ok"), f.get("t"), f.get("bytes")) for f in frames])
    print("TOTAL %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
