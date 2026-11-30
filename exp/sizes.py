import os
import sqlite3

c = sqlite3.connect("data/yishi.db")
c.row_factory = sqlite3.Row
for rid in ["res_817859d40e", "res_dd92c1ea01", "res_00df447592", "res_e99105d1d5"]:
    r = dict(c.execute("select id,title,duration,chapters,knowledge,transcript_source from resources where id=?", (rid,)).fetchone())
    d = f"data/resources/{rid}"
    clip = os.path.join(d, "clip.mp4")
    wav = os.path.join(d, "audio16k.wav")
    cs = os.path.getsize(clip) if os.path.exists(clip) else 0
    ws = os.path.getsize(wav) if os.path.exists(wav) else 0
    fd = os.path.join(d, "frames")
    nf = len(os.listdir(fd)) if os.path.isdir(fd) else 0
    dur = r["duration"] or 1
    kbs = cs / dur / 1024
    print(f"{rid} dur={dur}s ch={r['chapters']} kn={r['knowledge']} "
          f"clip={cs/1e6:.1f}MB {kbs:.0f}KBps wav={ws/1e6:.1f}MB frames={nf} src={r['transcript_source']}")

tot = 0
for rid in os.listdir("data/resources"):
    p = f"data/resources/{rid}/clip.mp4"
    if os.path.exists(p):
        tot += os.path.getsize(p)
print("total clips MB", round(tot / 1e6, 1), "resources", len(os.listdir("data/resources")))
